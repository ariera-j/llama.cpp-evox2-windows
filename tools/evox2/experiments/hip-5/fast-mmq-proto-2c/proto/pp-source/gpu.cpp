#include "gpu.h"
#include "report.h"
#if PP_A0_FAST_MMQ_PROTO
#include "fast_mmq_proto.h"
#endif

#if !defined(_WIN32) || !defined(PP_A0_WINDOWS_GPU)
#error PP-A0 GPU worker requires the Windows build
#endif

#include "ggml-alloc.h"
#include "ggml-backend.h"

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define PSAPI_VERSION 2
#include <windows.h>
#include <bcrypt.h>
#include <psapi.h>

#include <algorithm>
#include <cstdlib>
#include <cwchar>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <string_view>

namespace pp {
namespace fs = std::filesystem;

struct digest {
    BCRYPT_ALG_HANDLE algorithm = nullptr;
    BCRYPT_HASH_HANDLE hash = nullptr;
    ~digest() {
        if (hash) {
            BCryptDestroyHash(hash);
        }
        if (algorithm) {
            BCryptCloseAlgorithmProvider(algorithm, 0);
        }
    }
};

static std::string sha256(const fs::path & path) {
    std::ifstream input(path, std::ios::binary);
    require(bool(input), "cannot read pinned DLL");
    digest d;
    require(BCryptOpenAlgorithmProvider(&d.algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0 &&
            BCryptCreateHash(d.algorithm, &d.hash, nullptr, 0, nullptr, 0, 0) == 0, "SHA-256 init failed");
    std::array<UCHAR, 65536> chunk{};
    while (input.read(reinterpret_cast<char *>(chunk.data()), chunk.size()) || input.gcount() > 0) {
        require(BCryptHashData(d.hash, chunk.data(), ULONG(input.gcount()), 0) == 0, "SHA-256 update failed");
    }
    require(input.eof() && !input.bad(), "read DLL failed");
    std::array<UCHAR, 32> bytes{};
    require(BCryptFinishHash(d.hash, bytes.data(), bytes.size(), 0) == 0, "SHA-256 finalize failed");
    std::ostringstream out;
    out << std::hex << std::setfill('0');
    for (const auto byte : bytes) {
        out << std::setw(2) << unsigned(byte);
    }
    return out.str();
}

static fs::path module_path(HMODULE handle) {
    std::array<wchar_t, 32768> path{};
    const auto count = GetModuleFileNameW(handle, path.data(), DWORD(path.size()));
    require(count > 0 && count < path.size(), "module path unavailable");
    return fs::canonical(fs::path(path.data()));
}

static fs::path verify_backend(const fs::path & absolute) {
    require(absolute.is_absolute() && absolute.filename() == "ggml-hip.dll" &&
            fs::is_regular_file(absolute), "expected absolute ggml-hip.dll path");
    const auto path = fs::canonical(absolute);
    require(path.parent_path() == module_path(nullptr).parent_path() && path.filename() == "ggml-hip.dll",
            "pinned backend must be staged beside the worker");
    const auto already_loaded = GetModuleHandleW(L"ggml-hip.dll");
    require((!already_loaded || module_path(already_loaded) == path) && sha256(path) == hip_sha,
            "h3n HIP DLL pin or module path mismatch");
    const struct { const wchar_t * name; const char * hash; } pins[] = {
        {L"ggml-base.dll", "d653c5552eaaeb4682f157cc8fe3e8f1450bdf0121bd8977339bd1ddbe65df5c"},
        {L"ggml.dll", "8d5e4c78cf62f9a5cb12bbf7f4384aa89a711cd7cf2618086ead4bfcca713c92"},
    };
    for (const auto & pin : pins) {
        const auto staged = path.parent_path() / pin.name;
        const auto loaded = GetModuleHandleW(pin.name);
        require(fs::is_regular_file(staged) && sha256(staged) == pin.hash && (!loaded || module_path(loaded) == staged),
                "h3n GGML DLL pin or module path mismatch");
    }
    const auto * graph = std::getenv("GGML_CUDA_DISABLE_GRAPHS");
    const auto * compute = std::getenv("GGML_CUDA_CUBLAS_COMPUTE_TYPE");
    require(graph && std::string_view(graph) == "1" && (!compute || std::string_view(compute) == "f32") &&
            !std::getenv("GGML_CUDA_ENABLE_UNIFIED_MEMORY") && !std::getenv("GGML_CUDA_ENABLE_MANAGED_MEMORY") &&
            !std::getenv("GGML_HIP_FAST_TG_DIRECT_DOT"), "baseline environment mismatch");
    return path;
}

static uint64_t creation_filetime() {
    FILETIME create{}, exit{}, kernel{}, user{};
    require(GetProcessTimes(GetCurrentProcess(), &create, &exit, &kernel, &user) != 0, "worker identity unavailable");
    return (uint64_t(create.dwHighDateTime) << 32) | create.dwLowDateTime;
}

static uint64_t qpc_frequency() {
    LARGE_INTEGER freq{};
    require(QueryPerformanceFrequency(&freq) != 0 && freq.QuadPart > 0, "QPC frequency unavailable");
    return uint64_t(freq.QuadPart);
}

static uint64_t qpc_now() {
    LARGE_INTEGER counter{};
    require(QueryPerformanceCounter(&counter) != 0 && counter.QuadPart > 0, "QPC counter unavailable");
    return uint64_t(counter.QuadPart);
}

static std::string wide_to_utf8(const wchar_t * data, DWORD length) {
    require(length > 0 && length < census_max_utf16_units, "module UTF-16 path length out of bounds");
    require(std::wmemchr(data, L'\0', size_t(length)) == nullptr, "embedded NUL in module path");
    const int needed = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, data, int(length), nullptr, 0, nullptr, nullptr);
    require(needed > 0, "invalid UTF-16 in module path");
    std::string utf8(size_t(needed), '\0');
    const int written = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, data, int(length), utf8.data(), needed, nullptr, nullptr);
    require(written == needed, "UTF-8 conversion length mismatch");
    return utf8;
}

static module_census capture_module_census(uint64_t validate_qpc) {
    const auto cap_begin = clock::now();
    const uint64_t freq = qpc_frequency();
    const uint64_t begin_qpc = qpc_now();
    const HANDLE self = GetCurrentProcess();

    std::array<HMODULE, census_max_modules> handles1{};
    DWORD needed1 = 0;
    require(K32EnumProcessModules(self, handles1.data(), DWORD(handles1.size() * sizeof(HMODULE)), &needed1) != 0,
            "K32EnumProcessModules pass 1 failed");
    require(needed1 > 0 && (needed1 % sizeof(HMODULE)) == 0, "invalid module enumeration byte size");
    const size_t count1 = needed1 / sizeof(HMODULE);
    require(count1 > 0 && count1 <= census_max_modules, "module count exceeds 512 limit");

    module_census census;
    census.modules.reserve(count1);
    std::vector<wchar_t> wide(census_max_utf16_units);
    for (size_t i = 0; i < count1; ++i) {
        require(handles1[i] != nullptr, "null module handle");
        const DWORD len = GetModuleFileNameW(handles1[i], wide.data(), DWORD(wide.size()));
        require(len > 0 && len < wide.size(), "GetModuleFileNameW failed or truncated");
        census.modules.push_back(wide_to_utf8(wide.data(), len));
    }

    // Second pass verifies the loaded handle set did not change during path resolution. Never merge sets.
    std::array<HMODULE, census_max_modules> handles2{};
    DWORD needed2 = 0;
    require(K32EnumProcessModules(self, handles2.data(), DWORD(handles2.size() * sizeof(HMODULE)), &needed2) != 0,
            "K32EnumProcessModules pass 2 failed");
    require(needed2 == needed1, "module handle set size changed during census");
    std::vector<HMODULE> sorted1(handles1.begin(), handles1.begin() + count1);
    std::vector<HMODULE> sorted2(handles2.begin(), handles2.begin() + count1);
    std::sort(sorted1.begin(), sorted1.end());
    std::sort(sorted2.begin(), sorted2.end());
    require(std::adjacent_find(sorted1.begin(), sorted1.end()) == sorted1.end(), "duplicate module handle");
    require(sorted1 == sorted2, "module handle set changed during census");

    census.captured = true;
    census.qpc_freq = freq;
    census.validate_qpc = validate_qpc;
    census.capture_begin_qpc = begin_qpc;
    census.capture_end_qpc = qpc_now();
    census.capture_ms = ms(cap_begin);
    census.enumeration_passes = census_enumeration_passes;
    return census;
}

static void marker(const char * phase_name) {
    std::cout << "PP-A0 phase=" << phase_name << " utc_ms=" << utc_ms() << std::endl;
}

static void marker_qpc(const char * phase_name, uint64_t qpc) {
    std::cout << "PP-A0 phase=" << phase_name << " utc_ms=" << utc_ms() << " qpc=" << qpc << std::endl;
}

static void check_tensor(const ggml_tensor * actual, const tensor & expected, const ggml_tensor * root) {
    require(actual && int(actual->type) == expected.type &&
            size_t(ggml_blck_size(actual->type)) == expected.block &&
            std::equal(expected.ne.begin(), expected.ne.end(), actual->ne,
                       [](uint64_t a, int64_t b) { return b > 0 && a == uint64_t(b); }) &&
            std::equal(expected.nb.begin(), expected.nb.end(), actual->nb) &&
            ggml_nbytes(actual) == expected.span() && actual->view_src == root &&
            actual->view_offs == expected.offset, "GGML tensor layout differs from plan");
}

struct graph {
    std::unique_ptr<ggml_context, decltype(&ggml_free)> context{ggml_init({context_bytes, nullptr, true}), ggml_free};
    ggml_tensor * w, * x, * y, * root, * ids;
    ggml_cgraph * compute;

    explicit graph(const plan & p) {
        require(bool(context), "ggml_init failed");
        auto * c = context.get();
        w = ggml_new_tensor_3d(c, GGML_TYPE_Q4_0_ROCMFP4_FAST, k, m, p.cfg.experts());
        x = ggml_new_tensor_3d(c, GGML_TYPE_F32, k, slots, p.cfg.tokens);
        root = ggml_new_tensor_2d(c, GGML_TYPE_I32, p.id_root.ne[0], p.id_root.ne[1]);
        ids = ggml_view_4d(c, root, slots, p.cfg.tokens, 1, 1, root->nb[1], root->nb[2], root->nb[3], p.cfg.offset);
        y = ggml_mul_mat_id(c, w, x, ids);
        check_tensor(w, p.w, nullptr);
        check_tensor(x, p.x, nullptr);
        check_tensor(y, p.y, nullptr);
        check_tensor(root, p.id_root, nullptr);
        check_tensor(ids, p.ids, root);
        require(ggml_is_contiguous(w) && ggml_is_contiguous(x) && ggml_is_contiguous(y) &&
                ggml_is_contiguous(root), "expected contiguous tensor roots");
        compute = ggml_new_graph_custom(c, 8, false);
        require(compute, "graph allocation failed");
        ggml_build_forward_expand(compute, y);
        require(ggml_graph_n_nodes(compute) == 2 && ggml_graph_node(compute, 0) == ids &&
                ids->op == GGML_OP_VIEW && ggml_graph_node(compute, 1) == y &&
                y->op == GGML_OP_MUL_MAT_ID && y->src[0] == w && y->src[1] == x && y->src[2] == ids,
                "graph must contain only the ID view and one compute op");
    }
};

static placement check_storage(const graph & g, const plan & p, const ggml_backend_buffer_t buffer,
                               ggml_backend_buffer_type_t buft) {
    placement layout{ggml_backend_buft_get_alignment(buft), ggml_backend_buffer_get_size(buffer), {}};
    const auto base = uintptr_t(ggml_backend_buffer_get_base(buffer));
    require(layout.alignment == 128 && layout.arena == p.arena && base && base % layout.alignment == 0 &&
            ggml_backend_buffer_get_type(buffer) == buft, "device arena differs from plan");
    ggml_tensor * roots[] = {g.w, g.x, g.y, g.root};
    std::array<size_t, 4> ends{};
    for (size_t i = 0; i < std::size(roots); ++i) {
        auto * t = roots[i];
        const auto address = uintptr_t(t->data);
        const size_t allocation = ggml_backend_buft_get_alloc_size(buft, t);
        require(t->buffer == buffer && address >= base && (address - base) % layout.alignment == 0 &&
                address - base <= layout.arena && allocation <= layout.arena - (address - base) &&
                allocation >= ggml_nbytes(t), "tensor allocation outside device arena");
        layout.offsets[i] = address - base;
        ends[i] = layout.offsets[i] + allocation;
        for (size_t previous = 0; previous < i; ++previous) {
            require(ends[previous] <= layout.offsets[i] || ends[i] <= layout.offsets[previous], "overlapping roots");
        }
    }
    require(g.ids->buffer == buffer && uintptr_t(g.ids->data) == uintptr_t(g.root->data) + p.ids.offset,
            "ID view device pointer mismatch");
    return layout;
}

#if PP_A0_FAST_MMQ_PROTO
static op_time compute(fast_mmq_workspace & ws, const graph & g, unsigned maximum, bool sentinels) {
    const auto start = utc_ms();
    const auto begin = clock::now();
    fast_mmq_run(ws,g.w->data,g.x->data,g.ids->data,g.y->data,int(g.ids->nb[1]/4),maximum,sentinels);
    const auto wall = ms(begin);
    return {start,utc_ms(),wall};
}
#else
static op_time compute(ggml_backend_t backend, const graph & g) {
    const auto start_utc = utc_ms();
    const auto begin = clock::now();
    const auto status = ggml_backend_graph_compute(backend, g.compute);
    const auto wall = ms(begin);
    const auto end_utc = utc_ms();
    require(status == GGML_STATUS_SUCCESS, "MUL_MAT_ID graph compute failed");
    return {start_utc, end_utc, wall};
}

#endif

static measurement measure(const plan & p, const fs::path & library) {
    measurement out;
    const auto prepare = clock::now();
    for (unsigned i = 0; i < p.cfg.ops(); ++i) {
        out.routes.push_back(make_schedule(p, p.cfg.first_step + i));
    }
#if PP_A0_FAST_MMQ_PROTO
    std::vector<unsigned> maxima;
    for (const auto & route : out.routes)
        maxima.push_back(*std::max_element(route.counts.begin(),route.counts.end()));
#endif
    const auto x = make_activation(p.cfg);
    for (const float value : x) {
        out.activation.word(float_bits(value));
    }
    std::vector<uint8_t> chunk(expert_bytes);
    out.generation_ms = ms(prepare);

    marker("backend_setup");
    const auto setup = clock::now();
    graph g(p);
    const auto registry = ggml_backend_load(library.string().c_str());
    const auto loaded = GetModuleHandleW(L"ggml-hip.dll");
    require(loaded && module_path(loaded) == library && registry && ggml_backend_reg_dev_count(registry) == 1,
            "expected pinned HIP module and one visible device");
    const auto device = ggml_backend_reg_dev_get(registry, 0);
    require(std::string_view(ggml_backend_dev_name(device)) == "ROCm0" &&
            ggml_backend_dev_supports_op(device, g.y), "preallocation support rejected");
    const auto buft = ggml_backend_dev_buffer_type(device);
    require(buft && ggml_backend_buft_get_device(buft) == device && !ggml_backend_buft_is_host(buft) &&
            std::string_view(ggml_backend_buft_name(buft)) == "ROCm0" && ggml_backend_buft_get_alignment(buft) == 128,
            "expected ROCm0 device buffer");
    require(ggml_backend_buft_get_alloc_size(buft, g.w) == p.weight_alloc &&
            ggml_backend_buft_get_alloc_size(buft, g.x) == p.x.span() &&
            ggml_backend_buft_get_alloc_size(buft, g.y) == p.y.span() &&
            ggml_backend_buft_get_alloc_size(buft, g.root) == p.id_root.span(), "device root allocation differs");
    const size_t arena_bytes = ggml_backend_alloc_ctx_tensors_from_buft_size(g.context.get(), buft);
    require(arena_bytes == p.arena && p.device_with_arena(arena_bytes) <= p.cfg.device_budget,
            "preallocation arena or budget mismatch");

    std::unique_ptr<ggml_backend, decltype(&ggml_backend_free)> backend{ggml_backend_dev_init(device, nullptr), ggml_backend_free};
    require(bool(backend) && ggml_backend_get_default_buffer_type(backend.get()) == buft, "backend init or device buffer mismatch");
    marker("device_alloc");
    std::unique_ptr<ggml_backend_buffer, decltype(&ggml_backend_buffer_free)> buffer{
        ggml_backend_alloc_ctx_tensors(g.context.get(), backend.get()), ggml_backend_buffer_free};
#if PP_A0_FAST_MMQ_PROTO
    fast_mmq_workspace ws;
#endif
    require(bool(buffer), "device allocation failed");
    ggml_backend_buffer_set_usage(buffer.get(), GGML_BACKEND_BUFFER_USAGE_WEIGHTS);
    out.storage = check_storage(g, p, buffer.get(), buft);
    require(ggml_backend_dev_supports_op(device, g.y), "allocated support rejected");
#if PP_A0_FAST_MMQ_PROTO
    fast_mmq_init(ws,p.cfg.experts(),p.cfg.tokens,slots,k,m,p.cfg.tokens*slots,p.scratch());
#endif
    out.setup_ms = ms(setup);

    marker("fixture_upload");
    for (unsigned e = 0; e < p.cfg.experts(); ++e) {
        const auto generation = clock::now();
        fill_expert(p.cfg, e, chunk);
        out.weights.bytes(chunk.data(), chunk.size());
        out.generation_ms += ms(generation);
        const auto upload = clock::now();
        ggml_backend_tensor_set(g.w, chunk.data(), e * expert_bytes, chunk.size());
        out.upload_ms += ms(upload);
    }
    const auto initial_upload = clock::now();
    ggml_backend_tensor_set(g.x, x.data(), 0, p.x.span());
    ggml_backend_tensor_memset(g.y, 0xff, 0, p.y.span());
    ggml_backend_synchronize(backend.get());
    out.upload_ms += ms(initial_upload);

    out.ops.reserve(out.routes.size());
    marker("measure");
    for (const auto & route : out.routes) {
        const auto upload = clock::now();
        ggml_backend_tensor_set(g.root, route.storage.data(), 0, p.id_root.span());
        ggml_backend_synchronize(backend.get());
        out.upload_ms += ms(upload);
#if PP_A0_FAST_MMQ_PROTO
        out.ops.push_back(compute(ws,g,maxima[out.ops.size()],route.valid<route.ordered.size()));
#else
        out.ops.push_back(compute(backend.get(), g));
#endif
    }

    const uint64_t validate_qpc = qpc_now();
    marker_qpc("validate", validate_qpc);
    if (!p.cfg.verify) {
        const auto prep = clock::now();
        ggml_backend_tensor_memset(g.y, 0xff, 0, p.y.span());
        ggml_backend_synchronize(backend.get());
        out.validation_prep_ms = ms(prep);
#if PP_A0_FAST_MMQ_PROTO
        out.validation = compute(ws,g,maxima.back(),out.routes.back().valid<out.routes.back().ordered.size());
#else
        out.validation = compute(backend.get(), g);
#endif
    }
    const auto readback = clock::now();
#if PP_A0_FAST_MMQ_PROTO
    fast_mmq_check_invalid(ws,out.routes.back(),x.data());
#endif
    std::vector<float> actual(p.y.span() / sizeof(float));
    ggml_backend_tensor_get(g.y, actual.data(), 0, p.y.span());
    out.readback_ms = ms(readback);
    const auto ref = clock::now();
#if PP_A0_FAST_MMQ_PROTO
    out.check = compare_q8_1(p.cfg,out.routes.back(),x,actual,out.stats);
#else
    out.check = compare(p.cfg, out.routes.back(), x, actual);
#endif
    out.reference_ms = ms(ref);
    out.census = capture_module_census(validate_qpc);
    const uint64_t teardown_qpc = qpc_now();
    out.census.teardown_qpc = teardown_qpc;
    validate_module_census(out.census);
    marker_qpc("backend_teardown", teardown_qpc);
#if PP_A0_FAST_MMQ_PROTO
    fast_mmq_free(ws);
#endif
    return out;
}

bool run_gpu(const plan & p, const fs::path & dll, const fs::path & output,
             const std::string & run_id, unsigned process_index, clock::time_point main_begin) {
    const auto filetime = creation_filetime();
    const auto pid = GetCurrentProcessId();
    std::cout << "PP-A0 start run_id=" << run_id << " process_index=" << process_index << " pid=" << pid
              << " creation_filetime=" << filetime << " utc_ms=" << utc_ms() << std::endl;
    require(output.is_absolute() && output.filename() == run_id && fs::create_directory(output),
            "output must be an absolute fresh run-ID directory");
    const auto library = verify_backend(dll);
    const auto run = measure(p, library);

    marker("file_output");
    write_module_census(run.census, output, run_id, process_index, pid, filetime);
#if PP_A0_FAST_MMQ_PROTO
    write_mmq_numeric_sidecar(p,run,output,run_id,process_index,pid,filetime,sha256(module_path(nullptr)));
#endif
    write_report(p, run, output, run_id, process_index, pid, filetime, main_begin);
    marker(run.check.passed() ? "complete" : "numeric_fail");
    return run.check.passed();
}
} // namespace pp
