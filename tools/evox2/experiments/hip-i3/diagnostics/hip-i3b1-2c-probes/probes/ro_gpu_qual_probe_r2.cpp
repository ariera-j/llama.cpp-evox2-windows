// HIP-I3-B1-2C read-only GPU identity, D3D12 node count, and HIP/DXGI budget qualification probe (r2).
// Performs NO explicit GPU buffer allocations and NO GPU compute kernels.
// Always emits full raw JSON to stdout, and exits non-zero if any mandatory qualification criterion fails.
#include <windows.h>
#include <dxgi1_4.h>
#include <d3d12.h>
#include <psapi.h>
#include <wrl/client.h>
#include <hip/hip_runtime_api.h>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

using Microsoft::WRL::ComPtr;

static uint64_t ft_u64(FILETIME ft) {
    return (static_cast<uint64_t>(ft.dwHighDateTime) << 32) | ft.dwLowDateTime;
}

static std::string json_escape(const std::string & s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '\\') out += "\\\\";
        else if (c == '"') out += "\\\"";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) { char buf[8]; std::snprintf(buf, sizeof(buf), "\\u%04x", c); out += buf; }
        else out.push_back(static_cast<char>(c));
    }
    return out;
}

static std::string w2utf8(const std::wstring & ws) {
    if (ws.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, ws.c_str(), static_cast<int>(ws.size()), nullptr, 0, nullptr, nullptr);
    std::string out(n > 0 ? n : 0, '\0');
    if (n > 0) WideCharToMultiByte(CP_UTF8, 0, ws.c_str(), static_cast<int>(ws.size()), out.data(), n, nullptr, nullptr);
    return out;
}

static std::string mod_path_utf8(HMODULE m) {
    std::wstring buf(32768, L'\0');
    DWORD n = GetModuleFileNameW(m, buf.data(), static_cast<DWORD>(buf.size()));
    buf.resize(n);
    return w2utf8(buf);
}

struct MemSnap {
    BOOL ok = FALSE;
    uint64_t avail_phys = 0;
    uint64_t total_phys = 0;
    uint64_t avail_commit = 0;
    uint64_t total_commit = 0;
};

static MemSnap snap_mem() {
    MEMORYSTATUSEX ms{};
    ms.dwLength = sizeof(ms);
    MemSnap s{};
    s.ok = GlobalMemoryStatusEx(&ms);
    if (s.ok) {
        s.avail_phys = ms.ullAvailPhys;
        s.total_phys = ms.ullTotalPhys;
        s.avail_commit = ms.ullAvailPageFile;
        s.total_commit = ms.ullTotalPageFile;
    }
    return s;
}

int main(int argc, char ** argv) {
    LONG target_luid_high = 0;
    DWORD target_luid_low = 0x0000D868;
    std::string expected_bdf = "0000:c5:00.0";
    if (argc >= 3) {
        target_luid_high = static_cast<LONG>(std::strtoll(argv[1], nullptr, 0));
        target_luid_low = static_cast<DWORD>(std::strtoull(argv[2], nullptr, 0));
    }
    if (argc >= 4) {
        expected_bdf = argv[3];
    }

    const DWORD search_flags = LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32;
    const BOOL set_dirs_ok = SetDefaultDllDirectories(search_flags);

    DWORD pid = GetCurrentProcessId();
    FILETIME ft_create{}, ft_exit{}, ft_kernel{}, ft_user{};
    BOOL pt_ok = GetProcessTimes(GetCurrentProcess(), &ft_create, &ft_exit, &ft_kernel, &ft_user);

    MemSnap mem_before = snap_mem();

    // 1. DXGI + D3D12 independent node count (read-only, no buffers/queues)
    ComPtr<IDXGIFactory4> factory;
    HRESULT hr_factory = CreateDXGIFactory1(IID_PPV_ARGS(factory.GetAddressOf()));
    ComPtr<IDXGIAdapter3> adapter;
    LUID luid{};
    luid.HighPart = target_luid_high;
    luid.LowPart = target_luid_low;
    HRESULT hr_enum = FAILED(hr_factory) ? hr_factory : factory->EnumAdapterByLuid(luid, IID_PPV_ARGS(adapter.GetAddressOf()));

    DXGI_ADAPTER_DESC2 desc{};
    HRESULT hr_desc = FAILED(hr_enum) ? hr_enum : adapter->GetDesc2(&desc);

    DXGI_QUERY_VIDEO_MEMORY_INFO local_before{}, nonlocal_before{};
    HRESULT hr_local_before = FAILED(hr_enum) ? hr_enum : adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &local_before);
    HRESULT hr_nonlocal_before = FAILED(hr_enum) ? hr_enum : adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL, &nonlocal_before);

    HRESULT hr_d3d12_create = E_FAIL;
    UINT d3d12_node_count = 0;
    std::string d3d12_path;
    HMODULE h_d3d12 = LoadLibraryExW(L"d3d12.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (h_d3d12 && SUCCEEDED(hr_enum)) {
        d3d12_path = mod_path_utf8(h_d3d12);
        auto fn_create = reinterpret_cast<PFN_D3D12_CREATE_DEVICE>(GetProcAddress(h_d3d12, "D3D12CreateDevice"));
        if (fn_create) {
            ComPtr<ID3D12Device> dev;
            hr_d3d12_create = fn_create(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(dev.GetAddressOf()));
            if (SUCCEEDED(hr_d3d12_create) && dev) {
                d3d12_node_count = dev->GetNodeCount();
            }
        }
    }

    MemSnap mem_after_d3d12 = snap_mem();

    // 2. HIP read-only identity and memory info via explicit APPLICATION_DIR | SYSTEM32
    HMODULE h_hip = LoadLibraryExW(L"amdhip64_7.dll", nullptr, search_flags);
    DWORD hip_load_err = h_hip ? 0 : GetLastError();
    std::string hip_path = h_hip ? mod_path_utf8(h_hip) : "";

    int hip_rc_rt = -1, hip_rt_ver = 0;
    int hip_rc_cnt = -1, hip_dev_cnt = 0;
    int hip_rc_dev = -1, hip_cur_dev = -1;
    int hip_rc_prop = -1;
    hipDeviceProp_t prop{};
    int hip_rc_bdf = -1;
    char bdf_buf[64]{};
    int hip_rc_mem = -1;
    size_t hip_free = 0, hip_total = 0;

#define EVOX2_STR_IMPL(x) #x
#define EVOX2_STR(x) EVOX2_STR_IMPL(x)

    if (h_hip) {
        auto fn_rt = reinterpret_cast<decltype(&hipRuntimeGetVersion)>(GetProcAddress(h_hip, EVOX2_STR(hipRuntimeGetVersion)));
        auto fn_cnt = reinterpret_cast<decltype(&hipGetDeviceCount)>(GetProcAddress(h_hip, EVOX2_STR(hipGetDeviceCount)));
        auto fn_dev = reinterpret_cast<decltype(&hipGetDevice)>(GetProcAddress(h_hip, EVOX2_STR(hipGetDevice)));
        auto fn_prop = reinterpret_cast<decltype(&hipGetDeviceProperties)>(GetProcAddress(h_hip, EVOX2_STR(hipGetDeviceProperties)));
        auto fn_bdf = reinterpret_cast<decltype(&hipDeviceGetPCIBusId)>(GetProcAddress(h_hip, EVOX2_STR(hipDeviceGetPCIBusId)));
        auto fn_mem = reinterpret_cast<decltype(&hipMemGetInfo)>(GetProcAddress(h_hip, EVOX2_STR(hipMemGetInfo)));
        if (fn_rt) hip_rc_rt = static_cast<int>(fn_rt(&hip_rt_ver));
        if (fn_cnt) hip_rc_cnt = static_cast<int>(fn_cnt(&hip_dev_cnt));
        if (fn_dev) hip_rc_dev = static_cast<int>(fn_dev(&hip_cur_dev));
        if (fn_prop) hip_rc_prop = static_cast<int>(fn_prop(&prop, 0));
        if (fn_bdf) hip_rc_bdf = static_cast<int>(fn_bdf(bdf_buf, static_cast<int>(sizeof(bdf_buf)), 0));
        if (fn_mem) hip_rc_mem = static_cast<int>(fn_mem(&hip_free, &hip_total));
    }

    DXGI_QUERY_VIDEO_MEMORY_INFO local_after{}, nonlocal_after{};
    HRESULT hr_local_after = FAILED(hr_enum) ? hr_enum : adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &local_after);
    HRESULT hr_nonlocal_after = FAILED(hr_enum) ? hr_enum : adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL, &nonlocal_after);

    MemSnap mem_after = snap_mem();

    std::string bdf_norm(bdf_buf);
    for (char & c : bdf_norm) {
        if ('A' <= c && c <= 'Z') c = static_cast<char>(c + ('a' - 'A'));
    }

    std::string arch_str(prop.gcnArchName);
    std::string arch_prefix = arch_str.substr(0, arch_str.find(':'));

    // Collect loaded modules matching hip/dxgi/d3d12/amd/rocm
    std::vector<std::string> loaded_mods;
    HMODULE mods[512];
    DWORD cb_needed = 0;
    if (EnumProcessModules(GetCurrentProcess(), mods, sizeof(mods), &cb_needed)) {
        size_t count = cb_needed / sizeof(HMODULE);
        if (count > 512) count = 512;
        for (size_t i = 0; i < count; ++i) {
            std::string p = mod_path_utf8(mods[i]);
            std::string pl = p;
            for (char & c : pl) if ('A' <= c && c <= 'Z') c = static_cast<char>(c + ('a' - 'A'));
            if (pl.find("hip") != std::string::npos || pl.find("dxgi") != std::string::npos ||
                pl.find("d3d12") != std::string::npos || pl.find("amd") != std::string::npos ||
                pl.find("rocm") != std::string::npos || pl.find("ro_gpu_qual_probe") != std::string::npos) {
                loaded_mods.push_back(p);
            }
        }
    }

    const bool all_ok =
        (set_dirs_ok != 0) &&
        (pid > 0) && (pt_ok != 0) && (ft_u64(ft_create) > 0) &&
        (mem_before.ok != 0) && (mem_after.ok != 0) &&
        SUCCEEDED(hr_factory) && SUCCEEDED(hr_enum) && SUCCEEDED(hr_desc) &&
        SUCCEEDED(hr_local_before) && SUCCEEDED(hr_nonlocal_before) &&
        SUCCEEDED(hr_local_after) && SUCCEEDED(hr_nonlocal_after) &&
        (desc.AdapterLuid.HighPart == target_luid_high) &&
        (desc.AdapterLuid.LowPart == target_luid_low) &&
        (desc.VendorId == 0x1002) && (desc.DeviceId == 0x1586) &&
        ((desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) == 0) &&
        SUCCEEDED(hr_d3d12_create) && (d3d12_node_count == 1) &&
        (h_hip != nullptr) && (hip_load_err == 0) &&
        (hip_rc_rt == 0) && (hip_rt_ver > 0) &&
        (hip_rc_cnt == 0) && (hip_dev_cnt == 1) &&
        (hip_rc_dev == 0) && (hip_cur_dev == 0) &&
        (hip_rc_prop == 0) && (arch_prefix == "gfx1151") &&
        (hip_rc_bdf == 0) && (bdf_norm == expected_bdf) &&
        (hip_rc_mem == 0) && (hip_total > 0) && (hip_free <= hip_total);

    std::printf("{\n");
    std::printf("  \"pid\": %lu,\n", static_cast<unsigned long>(pid));
    std::printf("  \"creation_filetime\": %llu,\n", static_cast<unsigned long long>(pt_ok ? ft_u64(ft_create) : 0ULL));
    std::printf("  \"set_default_dll_dirs_ok\": %s,\n", set_dirs_ok ? "true" : "false");
    std::printf("  \"qualification_ok\": %s,\n", all_ok ? "true" : "false");
    std::printf("  \"host_memory_before\": {\"ok\": %s, \"avail_phys\": %llu, \"total_phys\": %llu, \"avail_commit\": %llu, \"total_commit\": %llu},\n",
        mem_before.ok ? "true" : "false",
        static_cast<unsigned long long>(mem_before.avail_phys), static_cast<unsigned long long>(mem_before.total_phys),
        static_cast<unsigned long long>(mem_before.avail_commit), static_cast<unsigned long long>(mem_before.total_commit));
    std::printf("  \"host_memory_after_d3d12\": {\"ok\": %s, \"avail_phys\": %llu, \"total_phys\": %llu, \"avail_commit\": %llu, \"total_commit\": %llu},\n",
        mem_after_d3d12.ok ? "true" : "false",
        static_cast<unsigned long long>(mem_after_d3d12.avail_phys), static_cast<unsigned long long>(mem_after_d3d12.total_phys),
        static_cast<unsigned long long>(mem_after_d3d12.avail_commit), static_cast<unsigned long long>(mem_after_d3d12.total_commit));
    std::printf("  \"host_memory_after\": {\"ok\": %s, \"avail_phys\": %llu, \"total_phys\": %llu, \"avail_commit\": %llu, \"total_commit\": %llu},\n",
        mem_after.ok ? "true" : "false",
        static_cast<unsigned long long>(mem_after.avail_phys), static_cast<unsigned long long>(mem_after.total_phys),
        static_cast<unsigned long long>(mem_after.avail_commit), static_cast<unsigned long long>(mem_after.total_commit));
    std::printf("  \"dxgi\": {\n");
    std::printf("    \"hr_factory\": \"0x%08lx\", \"hr_enum\": \"0x%08lx\", \"hr_desc\": \"0x%08lx\",\n",
        static_cast<unsigned long>(hr_factory), static_cast<unsigned long>(hr_enum), static_cast<unsigned long>(hr_desc));
    std::printf("    \"adapter_luid_high\": %ld, \"adapter_luid_low\": %lu,\n",
        static_cast<long>(desc.AdapterLuid.HighPart), static_cast<unsigned long>(desc.AdapterLuid.LowPart));
    std::printf("    \"vendor_id\": %u, \"device_id\": %u, \"flags\": %u, \"description\": \"%s\",\n",
        desc.VendorId, desc.DeviceId, desc.Flags, json_escape(w2utf8(desc.Description)).c_str());
    std::printf("    \"dedicated_video_memory\": %llu, \"shared_system_memory\": %llu,\n",
        static_cast<unsigned long long>(desc.DedicatedVideoMemory), static_cast<unsigned long long>(desc.SharedSystemMemory));
    std::printf("    \"local_before\": {\"hr\": \"0x%08lx\", \"budget\": %llu, \"current_usage\": %llu},\n",
        static_cast<unsigned long>(hr_local_before),
        static_cast<unsigned long long>(local_before.Budget), static_cast<unsigned long long>(local_before.CurrentUsage));
    std::printf("    \"nonlocal_before\": {\"hr\": \"0x%08lx\", \"budget\": %llu, \"current_usage\": %llu},\n",
        static_cast<unsigned long>(hr_nonlocal_before),
        static_cast<unsigned long long>(nonlocal_before.Budget), static_cast<unsigned long long>(nonlocal_before.CurrentUsage));
    std::printf("    \"local_after\": {\"hr\": \"0x%08lx\", \"budget\": %llu, \"current_usage\": %llu},\n",
        static_cast<unsigned long>(hr_local_after),
        static_cast<unsigned long long>(local_after.Budget), static_cast<unsigned long long>(local_after.CurrentUsage));
    std::printf("    \"nonlocal_after\": {\"hr\": \"0x%08lx\", \"budget\": %llu, \"current_usage\": %llu}\n",
        static_cast<unsigned long>(hr_nonlocal_after),
        static_cast<unsigned long long>(nonlocal_after.Budget), static_cast<unsigned long long>(nonlocal_after.CurrentUsage));
    std::printf("  },\n");
    std::printf("  \"d3d12\": {\"hr_create\": \"0x%08lx\", \"node_count\": %u, \"dll_path\": \"%s\"},\n",
        static_cast<unsigned long>(hr_d3d12_create), d3d12_node_count, json_escape(d3d12_path).c_str());
    std::printf("  \"hip\": {\n");
    std::printf("    \"dll_loaded\": %s, \"load_error\": %lu, \"dll_path\": \"%s\",\n",
        h_hip ? "true" : "false", static_cast<unsigned long>(hip_load_err), json_escape(hip_path).c_str());
    std::printf("    \"rc_runtime_version\": %d, \"runtime_version\": %s,\n",
        hip_rc_rt, (hip_rc_rt == 0) ? std::to_string(hip_rt_ver).c_str() : "null");
    std::printf("    \"rc_device_count\": %d, \"device_count\": %s,\n",
        hip_rc_cnt, (hip_rc_cnt == 0) ? std::to_string(hip_dev_cnt).c_str() : "null");
    std::printf("    \"rc_get_device\": %d, \"active_device\": %s,\n",
        hip_rc_dev, (hip_rc_dev == 0) ? std::to_string(hip_cur_dev).c_str() : "null");
    std::printf("    \"rc_properties\": %d, \"name\": \"%s\", \"gcn_arch_name\": \"%s\", \"integrated\": %s,\n",
        hip_rc_prop, json_escape(prop.name).c_str(), json_escape(prop.gcnArchName).c_str(),
        (hip_rc_prop == 0) ? std::to_string(prop.integrated).c_str() : "null");
    std::printf("    \"pci_domain\": %d, \"pci_bus\": %d, \"pci_device\": %d, \"total_global_mem\": %llu,\n",
        prop.pciDomainID, prop.pciBusID, prop.pciDeviceID, static_cast<unsigned long long>(prop.totalGlobalMem));
    std::printf("    \"rc_pci_bus_id\": %d, \"pci_bus_id_raw\": \"%s\", \"pci_bus_id_norm\": \"%s\",\n",
        hip_rc_bdf, json_escape(bdf_buf).c_str(), json_escape(bdf_norm).c_str());
    std::printf("    \"rc_mem_info\": %d, \"mem_free\": %s, \"mem_total\": %s\n",
        hip_rc_mem,
        (hip_rc_mem == 0) ? std::to_string(static_cast<unsigned long long>(hip_free)).c_str() : "null",
        (hip_rc_mem == 0) ? std::to_string(static_cast<unsigned long long>(hip_total)).c_str() : "null");
    std::printf("  },\n");
    std::printf("  \"loaded_modules\": [");
    for (size_t i = 0; i < loaded_mods.size(); ++i) {
        std::printf("%s\"%s\"", i ? ", " : "", json_escape(loaded_mods[i]).c_str());
    }
    std::printf("]\n}\n");
    std::fflush(stdout);
    return all_ok ? 0 : 1;
}
