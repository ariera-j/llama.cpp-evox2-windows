// HIP-I3-B1-2C Limited GPU allocation probe (r2).
// Hard constraints:
// - ROCm0 only, max 1 explicit hipMalloc <= 64 MiB (67,108,864 B), NO GPU compute kernels.
// - Explicit APPLICATION_DIR | SYSTEM32 DLL search, SetDefaultDllDirectories verified.
// - Strict numeric arg parsing, PID/creation FILETIME verified, JSON-escaped paths.
// - Real pre-allocation full-charge budget guard (RAM, commit, DXGI local, HIP free).
// - Active stop, heartbeat consumption/timeout, and wall deadline monitoring + mandatory hipFree.
// - Distinct exit codes: 0=normal_complete, 30=stop_requested, 31=heartbeat_timeout, 32=wall_timeout, other=reject/error.
#include <windows.h>
#include <dxgi1_4.h>
#include <d3d12.h>
#include <psapi.h>
#include <wrl/client.h>
#include <hip/hip_runtime_api.h>

#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

using Microsoft::WRL::ComPtr;

static constexpr uint64_t MAX_EXPLICIT_ALLOC_BYTES = 64ULL * 1024ULL * 1024ULL;

static uint64_t ft_u64(FILETIME ft) {
    return (static_cast<uint64_t>(ft.dwHighDateTime) << 32) | ft.dwLowDateTime;
}

static uint64_t utc_ft() {
    FILETIME ft{};
    GetSystemTimePreciseAsFileTime(&ft);
    return ft_u64(ft);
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

static bool parse_u64_strict(const char * s, uint64_t & out) {
    if (!s || !*s || s[0] == '-' || s[0] == '+') return false;
    errno = 0;
    char * end = nullptr;
    unsigned long long v = std::strtoull(s, &end, 10);
    if (errno == ERANGE || !end || *end != '\0') return false;
    out = static_cast<uint64_t>(v);
    return true;
}

static bool parse_i64_strict(const char * s, int64_t & out) {
    if (!s || !*s) return false;
    errno = 0;
    char * end = nullptr;
    long long v = std::strtoll(s, &end, 0);
    if (errno == ERANGE || !end || *end != '\0') return false;
    out = static_cast<int64_t>(v);
    return true;
}

struct Snapshot {
    BOOL mem_ok = FALSE;
    uint64_t avail_phys = 0;
    uint64_t total_phys = 0;
    uint64_t avail_commit = 0;
    uint64_t total_commit = 0;
    HRESULT hr_local = E_FAIL;
    DXGI_QUERY_VIDEO_MEMORY_INFO local{};
    HRESULT hr_nonlocal = E_FAIL;
    DXGI_QUERY_VIDEO_MEMORY_INFO nonlocal{};
    int hip_mem_rc = -1;
    size_t hip_free = 0;
    size_t hip_total = 0;
};

static Snapshot take_snapshot(IDXGIAdapter3 * adapter, decltype(&hipMemGetInfo) fn_mem) {
    Snapshot s{};
    MEMORYSTATUSEX ms{};
    ms.dwLength = sizeof(ms);
    s.mem_ok = GlobalMemoryStatusEx(&ms);
    if (s.mem_ok) {
        s.avail_phys = ms.ullAvailPhys;
        s.total_phys = ms.ullTotalPhys;
        s.avail_commit = ms.ullAvailPageFile;
        s.total_commit = ms.ullTotalPageFile;
    }
    if (adapter) {
        s.hr_local = adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &s.local);
        s.hr_nonlocal = adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_NON_LOCAL, &s.nonlocal);
    }
    if (fn_mem) {
        s.hip_mem_rc = static_cast<int>(fn_mem(&s.hip_free, &s.hip_total));
    }
    return s;
}

static uint64_t g_seq = 0;

static void emit_snapshot(const char * phase, const Snapshot & s, const char * extra_fields = nullptr) {
    std::printf(
        "{\"schema\":1,\"seq\":%llu,\"utc_filetime_100ns\":%llu,\"ticks_ms\":%llu,\"phase\":\"%s\","
        "\"mem_ok\":%s,\"avail_phys\":%llu,\"total_phys\":%llu,\"avail_commit\":%llu,\"total_commit\":%llu,"
        "\"dxgi_local_hr\":\"0x%08lx\",\"dxgi_local_budget\":%llu,\"dxgi_local_usage\":%llu,"
        "\"dxgi_nonlocal_hr\":\"0x%08lx\",\"dxgi_nonlocal_budget\":%llu,\"dxgi_nonlocal_usage\":%llu,"
        "\"hip_mem_rc\":%d,\"hip_free\":%s,\"hip_total\":%s%s%s}\n",
        static_cast<unsigned long long>(++g_seq),
        static_cast<unsigned long long>(utc_ft()),
        static_cast<unsigned long long>(GetTickCount64()),
        phase,
        s.mem_ok ? "true" : "false",
        static_cast<unsigned long long>(s.avail_phys),
        static_cast<unsigned long long>(s.total_phys),
        static_cast<unsigned long long>(s.avail_commit),
        static_cast<unsigned long long>(s.total_commit),
        static_cast<unsigned long>(s.hr_local),
        static_cast<unsigned long long>(s.local.Budget),
        static_cast<unsigned long long>(s.local.CurrentUsage),
        static_cast<unsigned long>(s.hr_nonlocal),
        static_cast<unsigned long long>(s.nonlocal.Budget),
        static_cast<unsigned long long>(s.nonlocal.CurrentUsage),
        s.hip_mem_rc,
        (s.hip_mem_rc == 0) ? std::to_string(static_cast<unsigned long long>(s.hip_free)).c_str() : "null",
        (s.hip_mem_rc == 0) ? std::to_string(static_cast<unsigned long long>(s.hip_total)).c_str() : "null",
        extra_fields ? "," : "",
        extra_fields ? extra_fields : "");
    std::fflush(stdout);
}

int main(int argc, char ** argv) {
    // Args: <alloc_bytes> <hold_ms> <wall_ms> <heartbeat_ms> <ram_floor> <commit_floor> <budget_floor> <expected_bdf> <luid_high> <luid_low> <lease_prefix>
    if (argc != 12) {
        std::fprintf(stderr, "usage: evox2-limited-gpu-probe <alloc_bytes> <hold_ms> <wall_ms> <heartbeat_ms> <ram_floor> <commit_floor> <budget_floor> <expected_bdf> <luid_high> <luid_low> <lease_prefix>\n");
        return 2;
    }

    uint64_t alloc_bytes = 0, hold_ms = 0, wall_ms = 0, heartbeat_ms = 0;
    uint64_t ram_floor = 0, commit_floor = 0, budget_floor = 0;
    int64_t luid_high_i = 0;
    uint64_t luid_low_u = 0;
    if (!parse_u64_strict(argv[1], alloc_bytes) || !parse_u64_strict(argv[2], hold_ms) ||
        !parse_u64_strict(argv[3], wall_ms) || !parse_u64_strict(argv[4], heartbeat_ms) ||
        !parse_u64_strict(argv[5], ram_floor) || !parse_u64_strict(argv[6], commit_floor) ||
        !parse_u64_strict(argv[7], budget_floor) || !parse_i64_strict(argv[9], luid_high_i) ||
        !parse_u64_strict(argv[10], luid_low_u) ||
        luid_high_i < -(int64_t(1) << 31) || luid_high_i >= (int64_t(1) << 31) || luid_low_u > 0xffffffffULL) {
        std::fprintf(stderr, "REJECT: invalid numeric arguments\n");
        return 3;
    }
    if (alloc_bytes == 0 || alloc_bytes > MAX_EXPLICIT_ALLOC_BYTES ||
        hold_ms == 0 || hold_ms > 10000 || wall_ms <= hold_ms || wall_ms > 30000 ||
        heartbeat_ms < 500 || heartbeat_ms >= wall_ms) {
        std::fprintf(stderr, "REJECT: allocation or deadline exceeds hard limits (max 64 MiB, wall <= 30s)\n");
        return 3;
    }
    const std::string expected_bdf(argv[8]);
    const std::string prefix_a(argv[11]);
    const std::wstring prefix(prefix_a.begin(), prefix_a.end());

    const DWORD search_flags = LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32;
    if (!SetDefaultDllDirectories(search_flags)) {
        std::fprintf(stderr, "REJECT: SetDefaultDllDirectories failed (%lu)\n", static_cast<unsigned long>(GetLastError()));
        return 4;
    }

    const uint64_t t0 = GetTickCount64();
    FILETIME ft_c{}, ft_e{}, ft_k{}, ft_u{};
    if (!GetProcessTimes(GetCurrentProcess(), &ft_c, &ft_e, &ft_k, &ft_u)) {
        std::fprintf(stderr, "REJECT: GetProcessTimes failed\n");
        return 5;
    }
    const DWORD pid = GetCurrentProcessId();
    const uint64_t creation_ft = ft_u64(ft_c);
    if (pid == 0 || creation_ft == 0) {
        std::fprintf(stderr, "REJECT: invalid process identity\n");
        return 5;
    }

    HANDLE h_start = OpenEventW(SYNCHRONIZE, FALSE, (prefix + L"-start").c_str());
    HANDLE h_stop = OpenEventW(SYNCHRONIZE, FALSE, (prefix + L"-stop").c_str());
    HANDLE h_beat = OpenEventW(SYNCHRONIZE, FALSE, (prefix + L"-heartbeat").c_str());
    if (!h_start || !h_stop || !h_beat) {
        std::fprintf(stderr, "REJECT: supervisor lease events unavailable\n");
        return 6;
    }

    // 1. Emit probe_ready BEFORE any GPU/HIP initialization
    std::printf(
        "{\"schema\":1,\"seq\":%llu,\"utc_filetime_100ns\":%llu,\"ticks_ms\":%llu,"
        "\"phase\":\"probe_ready\",\"pid\":%lu,\"creation_filetime\":%llu,\"alloc_bytes\":%llu}\n",
        static_cast<unsigned long long>(++g_seq),
        static_cast<unsigned long long>(utc_ft()),
        static_cast<unsigned long long>(GetTickCount64()),
        static_cast<unsigned long>(pid),
        static_cast<unsigned long long>(creation_ft),
        static_cast<unsigned long long>(alloc_bytes));
    std::fflush(stdout);

    // Wait for supervisor start (respecting stop and heartbeat_ms deadline)
    HANDLE wait_start[2] = {h_stop, h_start};
    DWORD w_start = WaitForMultipleObjects(2, wait_start, FALSE, static_cast<DWORD>(heartbeat_ms));
    if (w_start == WAIT_OBJECT_0) {
        std::fprintf(stderr, "STOP: stop signaled before start\n");
        return 30;
    }
    if (w_start != WAIT_OBJECT_0 + 1) {
        std::fprintf(stderr, "STOP: start wait timed out\n");
        return 31;
    }

    // Consume initial heartbeat if signaled
    uint64_t last_beat = GetTickCount64();
    uint64_t heartbeat_consumed = 0;
    if (WaitForSingleObject(h_beat, 0) == WAIT_OBJECT_0) {
        ++heartbeat_consumed;
        last_beat = GetTickCount64();
    }

    // Pre-HIP host snapshot
    Snapshot pre_hip = take_snapshot(nullptr, nullptr);
    emit_snapshot("pre_hip_init", pre_hip);

    // 2. Verify DXGI adapter + D3D12 node_count == 1
    ComPtr<IDXGIFactory4> factory;
    ComPtr<IDXGIAdapter3> adapter;
    LUID luid{};
    luid.HighPart = static_cast<LONG>(luid_high_i);
    luid.LowPart = static_cast<DWORD>(luid_low_u);
    DXGI_ADAPTER_DESC2 desc{};
    if (FAILED(CreateDXGIFactory1(IID_PPV_ARGS(factory.GetAddressOf()))) ||
        FAILED(factory->EnumAdapterByLuid(luid, IID_PPV_ARGS(adapter.GetAddressOf()))) ||
        FAILED(adapter->GetDesc2(&desc)) ||
        desc.AdapterLuid.HighPart != luid.HighPart || desc.AdapterLuid.LowPart != luid.LowPart ||
        desc.VendorId != 0x1002 || (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE)) {
        std::fprintf(stderr, "REJECT: DXGI adapter verification failed\n");
        return 7;
    }

    UINT node_count = 0;
    HMODULE h_d3d12 = LoadLibraryExW(L"d3d12.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (h_d3d12) {
        auto fn_create = reinterpret_cast<PFN_D3D12_CREATE_DEVICE>(GetProcAddress(h_d3d12, "D3D12CreateDevice"));
        ComPtr<ID3D12Device> d3d12_dev;
        if (fn_create && SUCCEEDED(fn_create(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(d3d12_dev.GetAddressOf()))) && d3d12_dev) {
            node_count = d3d12_dev->GetNodeCount();
        }
    }
    if (node_count != 1) {
        std::fprintf(stderr, "REJECT: D3D12 node_count=%u != 1\n", node_count);
        return 8;
    }

    // 3. Load amdhip64_7.dll via explicit APPLICATION_DIR | SYSTEM32
    HMODULE h_hip = LoadLibraryExW(L"amdhip64_7.dll", nullptr, search_flags);
    if (!h_hip) {
        std::fprintf(stderr, "REJECT: cannot load amdhip64_7.dll (%lu)\n", static_cast<unsigned long>(GetLastError()));
        return 9;
    }
#define EVOX2_STR_IMPL(x) #x
#define EVOX2_STR(x) EVOX2_STR_IMPL(x)
    using hipMalloc_fn = hipError_t (*)(void **, size_t);
    using hipFree_fn = hipError_t (*)(void *);
    auto fn_cnt = reinterpret_cast<decltype(&hipGetDeviceCount)>(GetProcAddress(h_hip, EVOX2_STR(hipGetDeviceCount)));
    auto fn_dev = reinterpret_cast<decltype(&hipGetDevice)>(GetProcAddress(h_hip, EVOX2_STR(hipGetDevice)));
    auto fn_prop = reinterpret_cast<decltype(&hipGetDeviceProperties)>(GetProcAddress(h_hip, EVOX2_STR(hipGetDeviceProperties)));
    auto fn_bdf = reinterpret_cast<decltype(&hipDeviceGetPCIBusId)>(GetProcAddress(h_hip, EVOX2_STR(hipDeviceGetPCIBusId)));
    auto fn_mem = reinterpret_cast<decltype(&hipMemGetInfo)>(GetProcAddress(h_hip, EVOX2_STR(hipMemGetInfo)));
    auto fn_malloc = reinterpret_cast<hipMalloc_fn>(GetProcAddress(h_hip, "hipMalloc"));
    auto fn_free = reinterpret_cast<hipFree_fn>(GetProcAddress(h_hip, "hipFree"));
    if (!fn_cnt || !fn_dev || !fn_prop || !fn_bdf || !fn_mem || !fn_malloc || !fn_free) {
        std::fprintf(stderr, "REJECT: missing required HIP symbols\n");
        return 10;
    }

    int dev_cnt = 0, active_dev = -1;
    hipDeviceProp_t prop{};
    char bdf[64]{};
    if (fn_cnt(&dev_cnt) != hipSuccess || dev_cnt != 1 ||
        fn_dev(&active_dev) != hipSuccess || active_dev != 0 ||
        fn_prop(&prop, 0) != hipSuccess ||
        fn_bdf(bdf, static_cast<int>(sizeof(bdf)), 0) != hipSuccess) {
        std::fprintf(stderr, "REJECT: HIP device identification failed\n");
        return 11;
    }
    std::string bdf_norm(bdf);
    for (char & c : bdf_norm) if ('A' <= c && c <= 'Z') c = static_cast<char>(c + ('a' - 'A'));
    std::string arch(prop.gcnArchName);
    if (arch.substr(0, arch.find(':')) != "gfx1151" || bdf_norm != expected_bdf) {
        std::fprintf(stderr, "REJECT: arch or BDF mismatch (%s / %s)\n", arch.c_str(), bdf_norm.c_str());
        return 12;
    }

    std::printf(
        "{\"schema\":1,\"seq\":%llu,\"utc_filetime_100ns\":%llu,\"ticks_ms\":%llu,"
        "\"phase\":\"identified\",\"hip_path\":\"%s\",\"bdf\":\"%s\",\"arch\":\"%s\",\"node_count\":%u}\n",
        static_cast<unsigned long long>(++g_seq),
        static_cast<unsigned long long>(utc_ft()),
        static_cast<unsigned long long>(GetTickCount64()),
        json_escape(mod_path_utf8(h_hip)).c_str(),
        json_escape(bdf_norm).c_str(),
        json_escape(arch).c_str(),
        node_count);
    std::fflush(stdout);

    // 4. Pre-allocation snapshot + REAL full-charge budget guard + stop/deadline re-check
    Snapshot pre = take_snapshot(adapter.Get(), fn_mem);
    emit_snapshot("pre_alloc", pre);

    const bool ram_ok = pre.mem_ok && pre.avail_phys >= ram_floor && (pre.avail_phys - ram_floor) >= alloc_bytes;
    const bool commit_ok = pre.mem_ok && pre.avail_commit >= commit_floor && (pre.avail_commit - commit_floor) >= alloc_bytes;
    const bool dxgi_ok = SUCCEEDED(pre.hr_local) && SUCCEEDED(pre.hr_nonlocal) &&
                         pre.local.Budget >= pre.local.CurrentUsage &&
                         (pre.local.Budget - pre.local.CurrentUsage) >= budget_floor &&
                         (pre.local.Budget - pre.local.CurrentUsage - budget_floor) >= alloc_bytes;
    const bool hip_ok = (pre.hip_mem_rc == 0) && (pre.hip_total > 0) && (pre.hip_free <= pre.hip_total) && (pre.hip_free >= alloc_bytes);
    if (!ram_ok || !commit_ok || !dxgi_ok || !hip_ok) {
        std::fprintf(stderr, "BUDGET_REJECT: ram=%d commit=%d dxgi=%d hip=%d\n", ram_ok, commit_ok, dxgi_ok, hip_ok);
        return 20;
    }

    // Re-check stop, wall, and heartbeat immediately before hipMalloc
    if (WaitForSingleObject(h_stop, 0) == WAIT_OBJECT_0) {
        std::fprintf(stderr, "STOP: stop signaled before hipMalloc\n");
        return 30;
    }
    if ((GetTickCount64() - t0) >= wall_ms) {
        std::fprintf(stderr, "STOP: wall deadline exceeded before hipMalloc\n");
        return 32;
    }
    if (WaitForSingleObject(h_beat, 0) == WAIT_OBJECT_0) {
        ++heartbeat_consumed;
        last_beat = GetTickCount64();
    }
    if ((GetTickCount64() - last_beat) > heartbeat_ms) {
        std::fprintf(stderr, "STOP: heartbeat expired before hipMalloc\n");
        return 31;
    }

    // 5. Exactly ONE explicit hipMalloc (<= 64 MiB), no compute kernels
    void * ptr = nullptr;
    hipError_t alloc_rc = fn_malloc(&ptr, static_cast<size_t>(alloc_bytes));
    Snapshot post_alloc = take_snapshot(adapter.Get(), fn_mem);
    char extra_alloc[128];
    std::snprintf(extra_alloc, sizeof(extra_alloc), "\"alloc_bytes\":%llu,\"hip_malloc_rc\":%d",
                  static_cast<unsigned long long>(alloc_bytes), static_cast<int>(alloc_rc));
    emit_snapshot("post_alloc", post_alloc, extra_alloc);
    if (alloc_rc != hipSuccess || !ptr) {
        std::fprintf(stderr, "FAIL: hipMalloc rc=%d\n", static_cast<int>(alloc_rc));
        return 21;
    }

    // 6. Active hold loop monitoring stop, heartbeat consumption/timeout, and wall deadline
    const uint64_t hold_end = GetTickCount64() + hold_ms;
    const char * end_reason = "normal_complete";
    int final_rc = 0;
    HANDLE wait_hold[2] = {h_stop, h_beat};

    while (true) {
        const uint64_t now = GetTickCount64();
        if ((now - t0) >= wall_ms) {
            end_reason = "wall_timeout";
            final_rc = 32;
            break;
        }
        if ((now - last_beat) > heartbeat_ms) {
            end_reason = "heartbeat_timeout";
            final_rc = 31;
            break;
        }
        if (now >= hold_end) {
            end_reason = "normal_complete";
            final_rc = 0;
            break;
        }
        DWORD slice = static_cast<DWORD>((hold_end - now) < 200 ? (hold_end - now) : 200);
        DWORD w = WaitForMultipleObjects(2, wait_hold, FALSE, slice);
        if (w == WAIT_OBJECT_0) {
            end_reason = "stop_requested";
            final_rc = 30;
            break;
        } else if (w == WAIT_OBJECT_0 + 1) {
            ++heartbeat_consumed;
            last_beat = GetTickCount64();
        }
    }

    // 7. Mandatory hipFree and result verification
    hipError_t free_rc = fn_free(ptr);
    ptr = nullptr;
    Snapshot post_free = take_snapshot(adapter.Get(), fn_mem);
    char extra_free[64];
    std::snprintf(extra_free, sizeof(extra_free), "\"hip_free_rc\":%d", static_cast<int>(free_rc));
    emit_snapshot("post_free", post_free, extra_free);

    if (free_rc != hipSuccess) {
        end_reason = "hip_free_failed";
        final_rc = 22;
    }

    std::printf(
        "{\"schema\":1,\"seq\":%llu,\"utc_filetime_100ns\":%llu,\"ticks_ms\":%llu,"
        "\"phase\":\"probe_end\",\"reason\":\"%s\",\"heartbeat_consumed\":%llu,\"exit_code\":%d}\n",
        static_cast<unsigned long long>(++g_seq),
        static_cast<unsigned long long>(utc_ft()),
        static_cast<unsigned long long>(GetTickCount64()),
        end_reason,
        static_cast<unsigned long long>(heartbeat_consumed),
        final_rc);
    std::fflush(stdout);

    CloseHandle(h_start);
    CloseHandle(h_stop);
    CloseHandle(h_beat);
    return final_rc;
}
