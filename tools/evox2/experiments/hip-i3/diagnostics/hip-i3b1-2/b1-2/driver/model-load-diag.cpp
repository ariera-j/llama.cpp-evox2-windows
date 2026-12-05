#include "llama-evox2-diag.h"

#include <windows.h>
#include <dxgi1_4.h>
#include <psapi.h>
#include <wrl/client.h>
#include <hip/hip_runtime_api.h>
#include <nlohmann/json.hpp>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string_view>
#include <unordered_map>
#include <unordered_set>

using nlohmann::json;
using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;

static void require(bool ok, const char * message) {
    if (!ok) {
        throw std::runtime_error(message);
    }
}

static json nullable(const char * value) {
    return value ? json(value) : json(nullptr);
}

static std::string normalized_type(const char * type) {
    std::string result = type ? type : "";
    for (char & c : result) {
        if ('A' <= c && c <= 'Z') {
            c += 'a' - 'A';
        }
    }
    return result;
}

static uint64_t filetime_number(FILETIME value) {
    return (uint64_t(value.dwHighDateTime) << 32) | value.dwLowDateTime;
}

static uint64_t utc_filetime() {
    FILETIME now;
    GetSystemTimePreciseAsFileTime(&now);
    return filetime_number(now);
}

static uint64_t process_start(HANDLE process) {
    FILETIME created, exited, kernel, user;
    require(GetProcessTimes(process, &created, &exited, &kernel, &user) != 0, "GetProcessTimes");
    return filetime_number(created);
}

struct unique_handle {
    HANDLE value = nullptr;
    unique_handle() = default;
    unique_handle(const unique_handle &) = delete;
    unique_handle & operator=(const unique_handle &) = delete;
    ~unique_handle() {
        if (value && value != INVALID_HANDLE_VALUE) {
            CloseHandle(value);
        }
    }
};

static json read_json(const fs::path & path) {
    std::ifstream in(path, std::ios::binary);
    require(bool(in), "cannot open JSON input");
    return json::parse(in);
}

static uint64_t u64(const json & obj, const char * key, bool zero = false) {
    const auto & value = obj.at(key);
    require(value.is_number_unsigned(), key);
    const uint64_t result = value.get<uint64_t>();
    require(result || zero, key);
    return result;
}

static std::wstring module_path(HMODULE module) {
    std::wstring path(32768, L'\0');
    const DWORD count = GetModuleFileNameW(module, path.data(), static_cast<DWORD>(path.size()));
    require(count > 0 && count < path.size(), "GetModuleFileNameW");
    path.resize(count);
    return path;
}

static HMODULE check_module(const fs::path & expected) {
    const auto handle = GetModuleHandleW(expected.filename().c_str());
    require(handle && fs::equivalent(expected, module_path(handle)), "unexpected loaded module");
    return handle;
}

template <typename T>
static T hip_symbol(HMODULE module, const char * name) {
    const auto symbol = GetProcAddress(module, name);
    require(symbol != nullptr, name);
    return reinterpret_cast<T>(symbol);
}

#define EVOX2_STRING_IMPL(x) #x
#define EVOX2_STRING(x) EVOX2_STRING_IMPL(x)
#define EVOX2_HIP_GET(field, name) field = hip_symbol<decltype(field)>(module, EVOX2_STRING(name))

struct hip_api {
    decltype(&hipGetDeviceCount) get_count = nullptr;
    decltype(&hipGetDevice) get_device = nullptr;
    decltype(&hipGetDeviceProperties) get_properties = nullptr;
    decltype(&hipRuntimeGetVersion) get_runtime = nullptr;
    decltype(&hipDeviceGetPCIBusId) get_pci_bus_id = nullptr;
    decltype(&hipMemGetInfo) mem_info = nullptr;
    decltype(&hipPointerGetAttributes) pointer_info = nullptr;

    void resolve(HMODULE module) {
        EVOX2_HIP_GET(get_count, hipGetDeviceCount);
        EVOX2_HIP_GET(get_device, hipGetDevice);
        EVOX2_HIP_GET(get_properties, hipGetDeviceProperties);
        EVOX2_HIP_GET(get_runtime, hipRuntimeGetVersion);
        EVOX2_HIP_GET(get_pci_bus_id, hipDeviceGetPCIBusId);
        EVOX2_HIP_GET(mem_info, hipMemGetInfo);
        EVOX2_HIP_GET(pointer_info, hipPointerGetAttributes);
    }
};

struct driver {
    json config;
    json reference;
    unique_handle log;
    unique_handle supervisor;
    unique_handle ready;
    unique_handle stop;
    unique_handle beat;
    hip_api hip;
    ComPtr<IDXGIAdapter3> adapter;
    UINT node = 0;
    uint64_t origin = GetTickCount64();
    uint64_t last_beat = 0;
    uint64_t sequence = 0;
    uint64_t max_wall_ms = 0;
    uint64_t max_beat_ms = 0;
    uint64_t max_sample_ms = 0;
    uint64_t start_ram = 0;
    uint64_t end_ram = 0;
    uint64_t ram_floor = 0;
    uint64_t commit_floor = 0;
    uint64_t budget_floor = 0;
    uint64_t gpu_physical_bound = 0;
    uint64_t gpu_nonlocal_bound = 0;
    uint64_t pinned_nonlocal_bound = 0;
    std::atomic<bool> native_error{false};
    std::atomic<bool> log_error{false};
    std::string mode;
    std::string effective;
    std::unordered_set<std::string> gguf_names;
    std::unordered_set<std::string> planned_names;
    std::unordered_set<std::string> model_names;
    std::unordered_map<uint64_t, json> attributes;
    bool placement_ok = true;

    void emit(json row) {
        row["schema"] = 1;
        row["seq"] = ++sequence;
        row["utc_filetime_100ns"] = utc_filetime();
        row["ticks_ms"] = GetTickCount64();
        std::string line = row.dump();
        line += '\n';
        DWORD written = 0;
        require(line.size() < MAXDWORD && WriteFile(log.value, line.data(), static_cast<DWORD>(line.size()), &written, nullptr)
                && written == line.size(), "diagnostic log write failed");
    }

    void note_error(const char * error) noexcept {
        try {
            emit({{"kind", "error"}, {"message", error}});
        } catch (...) {
            log_error = true;
        }
    }

    void settings() {
        start_ram = u64(config, "start_ram_bytes");
        end_ram = u64(config, "end_ram_bytes");
        ram_floor = u64(config, "ram_floor_bytes");
        commit_floor = u64(config, "commit_floor_bytes");
        budget_floor = u64(config, "budget_floor_bytes");
        gpu_physical_bound = u64(config, "gpu_physical_bound_bytes", true);
        gpu_nonlocal_bound = u64(config, "gpu_nonlocal_bound_bytes", true);
        pinned_nonlocal_bound = u64(config, "pinned_nonlocal_bound_bytes", true);
        max_wall_ms = u64(config, "wall_ms");
        max_beat_ms = u64(config, "heartbeat_ms");
        max_sample_ms = u64(config, "max_sample_ms");
        require(start_ram >= ram_floor && end_ram >= ram_floor &&
                max_sample_ms < max_beat_ms && max_beat_ms < max_wall_ms, "inconsistent limits");
    }

    void connect(const std::wstring & prefix) {
        const auto pid = u64(config, "supervisor_pid");
        require(pid <= MAXDWORD && pid != GetCurrentProcessId(), "supervisor_pid");
        supervisor.value = OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, static_cast<DWORD>(pid));
        require(supervisor.value && process_start(supervisor.value) == u64(config, "supervisor_start_100ns"),
                "supervisor identity");
        ready.value = OpenEventW(SYNCHRONIZE, FALSE, (prefix + L"-start").c_str());
        stop.value = OpenEventW(SYNCHRONIZE, FALSE, (prefix + L"-stop").c_str());
        beat.value = OpenEventW(SYNCHRONIZE, FALSE, (prefix + L"-heartbeat").c_str());
        require(ready.value && stop.value && beat.value, "supervisor events");
        emit({{"kind", "driver_ready"}, {"pid", GetCurrentProcessId()},
              {"process_start_100ns", process_start(GetCurrentProcess())}});
        // Stop has priority over start. A timeout or abandoned supervisor fails closed.
        HANDLE wait_for[] = {stop.value, supervisor.value, ready.value};
        const DWORD wait_limit = static_cast<DWORD>((std::min)(max_beat_ms, uint64_t(MAXDWORD - 1)));
        require(WaitForMultipleObjects(3, wait_for, FALSE, wait_limit) == WAIT_OBJECT_0 + 2, "start lease denied");
        require(WaitForSingleObject(beat.value, 0) == WAIT_OBJECT_0, "initial heartbeat missing");
        last_beat = GetTickCount64();
    }

    bool lease() {
        const uint64_t now = GetTickCount64();
        if (now - last_beat >= max_beat_ms || now - origin >= max_wall_ms || native_error || log_error ||
                WaitForSingleObject(stop.value, 0) != WAIT_TIMEOUT ||
                WaitForSingleObject(supervisor.value, 0) != WAIT_TIMEOUT) {
            return false;
        }
        const auto signal = WaitForSingleObject(beat.value, 0);
        if (signal == WAIT_OBJECT_0) {
            last_beat = now;
        }
        return signal == WAIT_OBJECT_0 || signal == WAIT_TIMEOUT;
    }

    void identify(HMODULE module, const fs::path & plugin, ggml_backend_dev_t rocm) {
        hip.resolve(module);
        int count = -1, active = -1, version = 0;
        require(hip.get_count(&count) == hipSuccess && count == 1 &&
                hip.get_device(&active) == hipSuccess && active == 0, "HIP physical device count or ordinal");
        require(hip.get_runtime(&version) == hipSuccess && version > 0 &&
                uint64_t(version) == u64(config, "hip_runtime_version"), "HIP runtime version");
        hipDeviceProp_t prop{};
        require(hip.get_properties(&prop, 0) == hipSuccess, "HIP device properties");
        const std::string arch(prop.gcnArchName);
        require(arch.substr(0, arch.find(':')) == "gfx1151", "unexpected HIP architecture");

        char bdf_buf[64]{};
        require(hip.get_pci_bus_id(bdf_buf, static_cast<int>(sizeof(bdf_buf)), 0) == hipSuccess, "HIP PCI bus ID");
        std::string observed_bdf = normalized_type(bdf_buf);
        auto is_hex = [](char c) { return ('0' <= c && c <= '9') || ('a' <= c && c <= 'f'); };
        require(observed_bdf.size() == 12 &&
                is_hex(observed_bdf[0]) && is_hex(observed_bdf[1]) && is_hex(observed_bdf[2]) && is_hex(observed_bdf[3]) &&
                observed_bdf[4] == ':' && is_hex(observed_bdf[5]) && is_hex(observed_bdf[6]) &&
                observed_bdf[7] == ':' && is_hex(observed_bdf[8]) && is_hex(observed_bdf[9]) &&
                observed_bdf[10] == '.' && ('0' <= observed_bdf[11] && observed_bdf[11] <= '7'),
                "invalid HIP PCI bus ID format");

        const auto & gb = config.at("gpu_binding");
        require(gb.is_object(), "gpu_binding object required");
        const std::string approved_bdf = gb.at("hip_bdf").get<std::string>();
        require(observed_bdf == approved_bdf, "HIP PCI bus ID differs from approved binding");

        const auto & high_j = gb.at("adapter_luid_high");
        require(high_j.is_number_integer() && !high_j.is_boolean(), "invalid adapter_luid_high");
        const int64_t high_v = high_j.get<int64_t>();
        require(high_v >= -(int64_t(1) << 31) && high_v < (int64_t(1) << 31), "adapter_luid_high range");
        const uint64_t low_v = u64(gb, "adapter_luid_low", true);
        require(low_v <= 0xffffffffULL, "adapter_luid_low range");
        const uint64_t node_v = u64(gb, "node_index", true);
        const uint64_t mask_v = u64(gb, "node_mask");
        const uint64_t vendor_v = u64(gb, "vendor_id");
        const uint64_t boot_ft = u64(gb, "boot_filetime");
        const std::string binding_sha = gb.at("binding_sha256").get<std::string>();
        require(node_v < 32 && mask_v == (uint64_t(1) << node_v) && vendor_v == 0x1002 && boot_ft > 0 &&
                binding_sha.size() == 64 &&
                std::all_of(binding_sha.begin(), binding_sha.end(), is_hex),
                "invalid approved gpu_binding fields");

        LUID luid{};
        luid.HighPart = static_cast<LONG>(high_v);
        luid.LowPart = static_cast<DWORD>(low_v);
        const unsigned mask = static_cast<unsigned>(mask_v);
        node = static_cast<UINT>(node_v);
        static_assert(sizeof(luid) == 8, "DXGI LUID ABI");
        require((luid.LowPart || luid.HighPart) && mask && !(mask & (mask - 1)), "approved LUID or node mask");

        ComPtr<IDXGIFactory4> factory;
        require(SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(factory.GetAddressOf()))), "DXGI factory");
        require(SUCCEEDED(factory->EnumAdapterByLuid(luid, IID_PPV_ARGS(adapter.GetAddressOf()))), "DXGI LUID match");
        DXGI_ADAPTER_DESC2 desc{};
        require(SUCCEEDED(adapter->GetDesc2(&desc)) && desc.AdapterLuid.HighPart == luid.HighPart &&
                desc.AdapterLuid.LowPart == luid.LowPart && desc.VendorId == vendor_v &&
                !(desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE), "unexpected DXGI adapter");
        DXGI_QUERY_VIDEO_MEMORY_INFO probe_local{}, probe_nonlocal{};
        require(SUCCEEDED(adapter->QueryVideoMemoryInfo(node, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &probe_local)) &&
                SUCCEEDED(adapter->QueryVideoMemoryInfo(node, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL, &probe_nonlocal)),
                "DXGI node memory query failed");
        ggml_backend_dev_props info{};
        ggml_backend_dev_get_props(rocm, &info);
        emit({{"kind", "runtime"}, {"backend_path", fs::path(module_path(check_module(plugin))).u8string()},
              {"hip_path", fs::path(module_path(module)).u8string()}, {"runtime_version", version}, {"device", info.name},
              {"arch", arch}, {"hip_integrated", prop.integrated}, {"mmap_capability", info.caps.mmap_support},
              {"hip_ordinal", active}, {"hip_pci_bus_id", observed_bdf},
              {"identity_source", "hip_pci_bus_id+approved_binding"}, {"vendor_id", desc.VendorId},
              {"boot_filetime", boot_ft}, {"binding_sha256", binding_sha},
              {"adapter_luid_high", luid.HighPart}, {"adapter_luid_low", luid.LowPart},
              {"node_index", node}, {"node_mask", mask}});
    }

    static bool remaining(uint64_t capacity, uint64_t used, uint64_t request, uint64_t floor) {
        return used <= capacity && request <= capacity - used && floor <= capacity - used - request;
    }

    bool sample(const char * phase, uint64_t bytes = 0, const char * buft = nullptr, const char * detail = nullptr) {
        const bool live_before = lease();
        if (!live_before) {
            emit({{"kind", "stopped"}, {"phase", phase}, {"reason", "lease/native_error/log_error"},
                  {"request_bytes", bytes}});
            return false;
        }
        const uint64_t started = GetTickCount64();
        const uint64_t started_utc = utc_filetime();
        MEMORYSTATUSEX ram{};
        ram.dwLength = sizeof(ram);
        PERFORMANCE_INFORMATION commit{};
        commit.cb = sizeof(commit);
        DXGI_QUERY_VIDEO_MEMORY_INFO local{}, nonlocal{};
        size_t hip_free = 0, hip_total = 0;
        int active = -1;

        const bool ram_ok = GlobalMemoryStatusEx(&ram) && ram.ullTotalPhys && ram.ullAvailPhys <= ram.ullTotalPhys;
        const bool commit_ok = GetPerformanceInfo(&commit, sizeof(commit)) && commit.PageSize && commit.CommitLimit &&
            commit.CommitTotal <= commit.CommitLimit && commit.CommitLimit <= UINT64_MAX / commit.PageSize;
        const HRESULT local_hr = adapter->QueryVideoMemoryInfo(node, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &local);
        const HRESULT nonlocal_hr = adapter->QueryVideoMemoryInfo(node, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL, &nonlocal);
        const hipError_t dev_status = hip.get_device(&active);
        const hipError_t hip_status = dev_status == hipSuccess && active == 0 ? hip.mem_info(&hip_free, &hip_total) : hipErrorInvalidDevice;
        const bool hip_ok = hip_status == hipSuccess && hip_total && hip_free <= hip_total;
        const bool live_after = lease();
        const uint64_t sample_elapsed_ms = GetTickCount64() - started;
        const bool timely = sample_elapsed_ms <= max_sample_ms;

        const std::string_view stage(phase);
        const std::string_view kind = buft ? buft : "";
        const bool arena = stage == "pre_arena";
        const bool staging = stage == "pre_staging";
        const bool mapping = stage == "pre_mmap";
        const bool transfer = stage == "pre_tensor_io";
        const bool start = stage == "before_load";
        const bool end = stage == "after_backend_free";
        const bool gpu = (arena && kind == "ROCm0") || start;
        const bool pinned = staging && kind == "ROCm_Host";
        const bool two_host_spans = transfer && (kind == "sync" || kind == "host_read");
        const bool charge_fits = !two_host_spans || bytes <= UINT64_MAX / 2;
        const bool valid_request = (!arena || kind == "CPU" || kind == "ROCm0") &&
            (!staging || kind == "CPU" || kind == "ROCm_Host") &&
            (stage != "pre_mapping_buffer" || kind == "CPU") &&
            (!transfer || kind == "sync" || kind == "async" || kind == "host_read" || kind == "mapped") &&
            (!(arena || staging || mapping || transfer || start) || bytes != 0) && charge_fits;
        const uint64_t phys_request = arena && gpu ? (std::min)(bytes, gpu_physical_bound) :
            two_host_spans ? (charge_fits ? bytes * 2 : UINT64_MAX) :
            arena || staging || mapping || transfer ? bytes : 0;
        const uint64_t local_request = gpu ? bytes : 0;
        const uint64_t nonlocal_request = gpu ? (std::min)(bytes, gpu_nonlocal_bound) :
            pinned ? (std::min)(bytes, pinned_nonlocal_bound) : 0;
        const uint64_t commit_request = arena || staging || transfer || start ? bytes : 0;
        const uint64_t ram_minimum = start ? start_ram : end ? end_ram : ram_floor;
        const uint64_t used_commit = commit_ok ? uint64_t(commit.CommitTotal) * commit.PageSize : 0;
        const uint64_t limit_commit = commit_ok ? uint64_t(commit.CommitLimit) * commit.PageSize : 0;
        const bool ram_pass = ram_ok && remaining(ram.ullAvailPhys, 0, phys_request, ram_minimum) &&
            (start || end || ram.ullAvailPhys - phys_request > ram_minimum);
        const bool commit_pass = commit_ok && remaining(limit_commit, used_commit, commit_request, commit_floor) &&
            limit_commit - used_commit - commit_request > commit_floor;
        const bool hip_pass = hip_ok && remaining(hip_free, 0, local_request, budget_floor);
        const bool local_pass = local_hr == S_OK && remaining(local.Budget, local.CurrentUsage, local_request, budget_floor);
        const bool nonlocal_pass = nonlocal_hr == S_OK &&
            ((!nonlocal.Budget && !nonlocal.CurrentUsage && !nonlocal_request) ||
             remaining(nonlocal.Budget, nonlocal.CurrentUsage, nonlocal_request, budget_floor));
        const bool ok = live_before && live_after && timely && valid_request && ram_pass && commit_pass &&
            hip_pass && local_pass && nonlocal_pass;

        emit({{"kind", "sample"}, {"phase", phase}, {"request_bytes", bytes}, {"label", std::string(kind)}, {"detail", nullable(detail)},
              {"sample_start_ticks_ms", started}, {"sample_start_utc_100ns", started_utc}, {"sample_elapsed_ms", sample_elapsed_ms},
              {"scope", "driver_process"}, {"physical_ok", ram_ok}, {"physical_free", ram_ok ? json(ram.ullAvailPhys) : json(nullptr)},
              {"commit_ok", commit_ok}, {"commit", commit_ok ? json(used_commit) : json(nullptr)},
              {"commit_limit", commit_ok ? json(limit_commit) : json(nullptr)},
              {"local_hresult", local_hr}, {"local_budget", local_hr == S_OK ? json(local.Budget) : json(nullptr)},
              {"local_usage", local_hr == S_OK ? json(local.CurrentUsage) : json(nullptr)},
              {"nonlocal_hresult", nonlocal_hr}, {"nonlocal_budget", nonlocal_hr == S_OK ? json(nonlocal.Budget) : json(nullptr)},
              {"nonlocal_usage", nonlocal_hr == S_OK ? json(nonlocal.CurrentUsage) : json(nullptr)},
              {"hip_status", hip_status}, {"hip_device_status", dev_status}, {"hip_device", active},
              {"hip_free", hip_ok ? json(hip_free) : json(nullptr)}, {"hip_total", hip_ok ? json(hip_total) : json(nullptr)},
              {"charge_phys", phys_request}, {"charge_commit", commit_request},
              {"charge_local", local_request}, {"charge_nonlocal", nonlocal_request},
              {"checks", {{"lease", live_before && live_after}, {"timely", timely}, {"request", valid_request},
                          {"physical", ram_pass}, {"commit", commit_pass}, {"hip", hip_pass},
                          {"local", local_pass}, {"nonlocal", nonlocal_pass}}}, {"allow", ok}});
        if (ok && (GetTickCount64() - started > max_sample_ms || !lease())) {
            emit({{"kind", "stopped"}, {"phase", phase}, {"reason", "gate approval expired before return"}});
            return false;
        }
        return ok;
    }
};

static void native_log(ggml_log_level level, const char * line, void * user) noexcept {
    auto & state = *static_cast<driver *>(user);
    if (level == GGML_LOG_LEVEL_ERROR) {
        state.native_error = true;
    }
    if (std::fputs(line, stderr) < 0 || std::fflush(stderr) != 0) {
        state.log_error = true;
    }
}

static int32_t gate(void * user, const char * phase, uint64_t bytes, const char * buft, const char * detail) noexcept {
    auto & state = *static_cast<driver *>(user);
    try {
        const std::string_view stage(phase);
        if (stage == "gguf_count") {
            state.emit({{"kind", std::string(stage)}, {"count", bytes}});
            return state.lease() && bytes == state.reference.at("tensors").size();
        }
        if (stage == "gguf_tensor") {
            const auto & tensors = state.reference.at("tensors");
            const auto expected = tensors.find(detail);
            const bool ok = expected != tensors.end() && expected->at("bytes") == bytes &&
                expected->at("type") == normalized_type(buft) && state.gguf_names.emplace(detail).second;
            state.emit({{"kind", std::string(stage)}, {"name", detail}, {"type", buft}, {"bytes", bytes}, {"match", ok}});
            return ok && state.lease();
        }
        if (stage == "planned_tensor") {
            const auto & tensors = state.reference.at("tensors");
            const auto expected = tensors.find(detail);
            const char * required = std::strcmp(detail, "token_embd.weight") == 0 ? "CPU" : "ROCm0";
            const bool ok = expected != tensors.end() && expected->at("bytes") == bytes &&
                std::strcmp(required, buft) == 0 && state.planned_names.emplace(detail).second;
            state.emit({{"kind", "planned_tensor"}, {"name", detail}, {"buft", buft}, {"bytes", bytes}, {"match", ok}});
            return ok && state.lease();
        }
        if (stage == "planned_complete" && state.planned_names.size() != state.reference.at("tensors").size()) {
            state.note_error("model tensor plan count mismatch");
            return 0;
        }
        if (stage == "before_mappings") {
            state.effective = detail;
            if (state.gguf_names.size() != state.reference.at("tensors").size() ||
                    state.effective != state.config.at("expected_effective_mode")) {
                state.note_error("GGUF count or effective mode mismatch");
                return 0;
            }
        }
        return state.sample(phase, bytes, buft, detail);
    } catch (const std::exception & error) {
        state.note_error(error.what());
        return 0;
    } catch (...) {
        state.note_error("unknown gate error");
        return 0;
    }
}

static bool progress(float fraction, void * user) noexcept {
    auto & state = *static_cast<driver *>(user);
    try {
        if (!std::isfinite(fraction) || fraction < 0 || fraction > 1) {
            return false;
        }
        char decimal[32];
        std::snprintf(decimal, sizeof(decimal), "%.9g", double(fraction));
        return state.sample("progress", 0, nullptr, decimal);
    } catch (...) {
        state.note_error("progress sampling failed");
        return false;
    }
}

static int32_t visit(void * user, const llama_evox2_tensor_v1 * row, const void * base) noexcept {
    auto & state = *static_cast<driver *>(user);
    try {
        if (!state.lease()) {
            return 0;
        }
        json hip = nullptr;
        bool storage_ok;
        if (row->host) {
            storage_ok = std::strcmp(row->name, "token_embd.weight") == 0 && row->device && row->registry &&
                std::strcmp(row->device, "CPU") == 0 && std::strcmp(row->registry, "CPU") == 0 &&
                ((row->cpu_default && state.effective == "none") || (row->cpu_mapped && state.effective == "mmap"));
        } else {
            if (base && row->roc_default) {
                auto it = state.attributes.find(row->buffer_id);
                if (it == state.attributes.end()) {
                    hipPointerAttribute_t attr{};
                    const auto status = state.hip.pointer_info(&attr, base);
                    json result = {{"status", status}};
                    if (status == hipSuccess) {
                        result.update(json{{"type", attr.type}, {"device_memory", attr.type == hipMemoryTypeDevice},
                                           {"managed", attr.isManaged != 0}, {"physical_device", attr.device}});
                    }
                    it = state.attributes.emplace(row->buffer_id, std::move(result)).first;
                }
                hip = it->second;
            }
            storage_ok = row->roc_default && row->device && row->registry &&
                std::strcmp(row->device, "ROCm0") == 0 && std::strcmp(row->registry, "ROCm") == 0 &&
                !hip.is_null() && hip.value("device_memory", false) && !hip.value("managed", true) &&
                hip.value("physical_device", -1) == 0 && std::strcmp(row->name, "token_embd.weight") != 0;
        }
        const auto & tensors = state.reference.at("tensors");
        const auto expected = tensors.find(row->name);
        const json ne = {row->ne[0], row->ne[1], row->ne[2], row->ne[3]};
        const json nb = {row->nb[0], row->nb[1], row->nb[2], row->nb[3]};
        const bool registered = state.model_names.emplace(row->name).second && expected != tensors.end();
        const bool matches = registered && expected->at("type_id") == row->type_id &&
            expected->at("type") == normalized_type(row->type) && expected->at("ne") == ne &&
            expected->at("bytes") == row->span &&
            (!expected->contains("nb") || (expected->at("nb") == nb && expected->at("allocation") == row->allocation &&
                                          row->alignment == 128 && row->root_offset % 128 == 0));
        const bool ok = matches && storage_ok && row->range_ok && !row->is_view &&
            std::strcmp(row->name, row->root) == 0 && row->usage == GGML_BACKEND_BUFFER_USAGE_WEIGHTS;
        state.placement_ok = state.placement_ok && ok;
        state.emit({{"kind", "tensor"}, {"name", row->name}, {"root", row->root}, {"type", nullable(row->type)},
            {"type_id", row->type_id}, {"ne", ne}, {"nb", nb}, {"span", row->span},
            {"root_span", row->root_span}, {"root_offset", row->root_offset}, {"view_offset", row->view_offset},
            {"allocation", row->allocation}, {"alignment", row->alignment}, {"buffer_id", row->buffer_id},
            {"buffer_size", row->buffer_size}, {"buffer_name", nullable(row->buffer_name)}, {"buft", nullable(row->buft)},
            {"device", nullable(row->device)}, {"registry", nullable(row->registry)}, {"usage_weights", row->usage == GGML_BACKEND_BUFFER_USAGE_WEIGHTS},
            {"host", bool(row->host)}, {"roc_default", bool(row->roc_default)}, {"cpu_default", bool(row->cpu_default)},
            {"usage_id", row->usage}, {"cpu_mapped", bool(row->cpu_mapped)}, {"is_view", bool(row->is_view)}, {"range_ok", bool(row->range_ok)}, {"data_present", bool(row->data_present)}, {"root_data_present", bool(row->root_data_present)},
            {"base_present", bool(row->base_present)}, {"hip", hip}, {"native_ok", ok}});
        return 1;
    } catch (...) {
        state.note_error("tensor visitor failed");
        return 0;
    }
}

struct backend_session {
    bool initialized = false;
    void close() {
        if (initialized) {
            llama_backend_free();
            initialized = false;
        }
    }
    ~backend_session() {
        close();
    }
};

static void load_once(driver & state, ggml_backend_dev_t rocm, const fs::path & model_path) {
    llama_model_params params{};
    ggml_backend_dev_t devices[] = {rocm, nullptr};
    params.devices = devices;
    params.tensor_buft_overrides = nullptr;
    params.n_gpu_layers = 999;
    params.split_mode = LLAMA_SPLIT_MODE_NONE;
    params.load_mode = state.mode == "none" ? LLAMA_LOAD_MODE_NONE :
        state.mode == "mmap" ? LLAMA_LOAD_MODE_MMAP : LLAMA_LOAD_MODE_AUTO;
    params.lazy_mode = LLAMA_LAZY_MODE_OFF;
    params.main_gpu = 0;
    params.tensor_split = nullptr;
    params.progress_callback = progress;
    params.progress_callback_user_data = &state;
    params.kv_overrides = nullptr;
    params.vocab_only = false;
    params.check_tensors = false;
    params.use_extra_bufts = true;
    params.no_host = true;
    params.no_alloc = false;
    params.load_mtp = false;

    state.emit({{"kind", "model_params"}, {"model", model_path.u8string()}, {"devices", {"ROCm0"}},
        {"load_mode", state.mode}, {"expected_effective_mode", state.config.at("expected_effective_mode")},
        {"n_gpu_layers", params.n_gpu_layers}, {"main_gpu", params.main_gpu}, {"split_mode", "none"},
        {"tensor_split", nullptr}, {"tensor_buft_overrides", nullptr}, {"kv_overrides", nullptr}, {"fit", false},
        {"lazy_mode", "off"}, {"load_mtp", params.load_mtp}, {"vocab_only", params.vocab_only},
        {"check_tensors", params.check_tensors}, {"use_extra_bufts", params.use_extra_bufts},
        {"no_host", params.no_host}, {"no_alloc", params.no_alloc}, {"progress_callback", true}});

    require(state.sample("before_load", u64(state.reference, "device_static_bytes")), "pre-load gate");
    std::unique_ptr<llama_model, decltype(&llama_model_free)> model(nullptr, llama_model_free);
    {
        struct gate_scope {
            ~gate_scope() { llama_evox2_set_gate_v1(nullptr, nullptr); }
        } reset_gate;
        llama_evox2_set_gate_v1(gate, &state);
        model.reset(llama_model_load_from_file(model_path.u8string().c_str(), params));
    }
    require(bool(model), "model load failed or stopped");
    require(state.sample("after_load_before_visit"), "post-load gate");
    require(llama_evox2_visit_v1(model.get(), rocm, visit, &state) == 1, "placement enumeration failed");
    model.reset();
    state.emit({{"kind", "model_freed"}});
    require(state.placement_ok && state.model_names.size() == state.reference.at("tensors").size(),
            "placement rejected by native checks");
}

int wmain(int argc, wchar_t ** argv) {
    if (argc != 7) {
        std::fputs("usage: evox2-model-load-diag <model> <new-jsonl> <config-json> <reference-json> <none|mmap|auto> <lease-prefix>\n", stderr);
        return 2;
    }
    driver state;
    int result = 1;
    try {
        require(fs::path(argv[1]).is_absolute() && fs::path(argv[2]).is_absolute() &&
                fs::path(argv[3]).is_absolute() && fs::path(argv[4]).is_absolute(), "absolute paths required");
        const std::wstring prefix(argv[6]);
        const std::wstring base = L"Local\\Evox2I3Load-";
        require(prefix.size() == base.size() + 32 && prefix.compare(0, base.size(), base) == 0 &&
                prefix.find_first_not_of(L"0123456789abcdef", base.size()) == std::wstring::npos, "invalid lease prefix");
        state.mode = fs::path(argv[5]).u8string();
        require(state.mode == "auto" || state.mode == "none" || state.mode == "mmap", "invalid load mode");
        state.log.value = CreateFileW(argv[2], GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
        require(state.log.value != INVALID_HANDLE_VALUE, "cannot create exclusive diagnostic log");
        state.config = read_json(argv[3]);
        state.reference = read_json(argv[4]);
        require(state.config.at("schema") == 2 && state.reference.at("schema") == 1 &&
                state.reference.at("tensors").size() == 1239 &&
                u64(state.reference, "device_static_bytes") == 92951820544ULL, "diagnostic input schema or reference");
        const auto expected = state.config.at("expected_effective_mode").get<std::string>();
        require((expected == "none" || expected == "mmap") && (state.mode == "auto" || state.mode == expected),
                "effective mode approval missing or invalid");
        state.settings();
        state.emit({{"kind", "limits"}, {"process", GetCurrentProcessId()}, {"config", state.config}});
        state.connect(prefix);
        require(state.lease(), "lease lost before backend registration");

        const char * blocked_env[] = {
            "GGML_CUDA_ENABLE_UNIFIED_MEMORY", "GGML_CUDA_REGISTER_HOST", "GGML_CUDA_DEVICES", "GGML_CUDA_NO_PINNED",
            "GGML_BACKEND_PATH", "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL",
            "HIP_LAUNCH_BLOCKING", "GGML_CUDA_CUBLAS_COMPUTE_TYPE", "GGML_CUDA_DISABLE_FUSION", "AMD_SERIALIZE_COPY",
        };
        for (const char * key : blocked_env) {
            SetLastError(ERROR_SUCCESS);
            require(GetEnvironmentVariableA(key, nullptr, 0) == 0 && GetLastError() == ERROR_ENVVAR_NOT_FOUND, key);
        }
        require(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32),
                "restricted process DLL search");
        const auto directory = fs::path(module_path(nullptr)).parent_path();
        const auto cpu_plugin = directory / L"ggml-cpu.dll";
        const auto hip_plugin = directory / L"ggml-hip.dll";
        const auto hip_runtime = directory / L"amdhip64_7.dll";

        llama_log_set(native_log, &state);
        backend_session session;
        auto * cpu_reg = ggml_backend_load(cpu_plugin.u8string().c_str());
        require(cpu_reg && ggml_backend_reg_dev_count(cpu_reg) == 1, "CPU backend registration");
        check_module(cpu_plugin);
        auto * hip_reg = ggml_backend_load(hip_plugin.u8string().c_str());
        require(hip_reg && ggml_backend_reg_dev_count(hip_reg) == 1 && ggml_backend_dev_count() == 2 &&
                ggml_backend_reg_count() == 2, "single ROCm backend registration");
        auto * rocm = ggml_backend_reg_dev_get(hip_reg, 0);
        require(std::strcmp(ggml_backend_dev_name(rocm), "ROCm0") == 0 &&
                std::strcmp(ggml_backend_reg_name(hip_reg), "ROCm") == 0, "unexpected ROCm backend");
        llama_backend_init();
        session.initialized = true;
        state.identify(check_module(hip_runtime), hip_plugin, rocm);
        for (const auto * name : {L"llama.dll", L"ggml.dll", L"ggml-base.dll", L"ggml-cpu.dll", L"ggml-hip.dll",
                                  L"amdhip64_7.dll", L"rocblas.dll", L"hipblas.dll"}) {
            const auto module = check_module(directory / name);
            state.emit({{"kind", "module"}, {"path", fs::path(module_path(module)).u8string()}});
        }
        try {
            load_once(state, rocm, argv[1]);
            result = 0;
        } catch (const std::exception & error) {
            state.note_error(error.what());
        } catch (...) {
            state.note_error("unknown load error");
        }
        session.close();
        state.emit({{"kind", "backend_free"}});
        if (!state.sample("after_backend_free")) {
            result = 1;
        }
        state.emit({{"kind", "driver_end"}, {"exit_code", result}});
        require(FlushFileBuffers(state.log.value), "final log flush");
    } catch (const std::exception & error) {
        std::fprintf(stderr, "%s\n", error.what());
        if (state.log.value != INVALID_HANDLE_VALUE && state.log.value) {
            state.note_error(error.what());
        }
        result = 1;
    } catch (...) {
        std::fputs("unknown diagnostic error\n", stderr);
        result = 1;
    }
    llama_log_set(nullptr, nullptr);
    return result;
}
