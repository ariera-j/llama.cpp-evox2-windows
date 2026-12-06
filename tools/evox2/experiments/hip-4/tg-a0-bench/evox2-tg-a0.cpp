#include "ggml-alloc.h"
#include "ggml-backend.h"
#include "rocmfp4.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <string_view>
#include <thread>
#include <vector>

namespace {
constexpr int k = 640;
constexpr int m = 2560;
constexpr int experts = 512;
constexpr int slots = 10;
constexpr int blocks_per_row = k / QK_ROCMFP4;
constexpr size_t row_bytes = blocks_per_row * sizeof(block_rocmfp4_fast);
constexpr size_t expert_bytes = m * row_bytes;
constexpr size_t context_bytes = 64 * 1024;
constexpr int warmup_ops = 5; // Includes the separately reported first op.
constexpr int samples = 32;
constexpr int last_step = warmup_ops + samples - 1;
static_assert((last_step + 1) * slots <= experts);

using indices = std::array<int32_t, slots>;
using activation = std::array<float, k * slots>;
using row = std::array<block_rocmfp4_fast, blocks_per_row>;
using clock_type = std::chrono::steady_clock;

long long unix_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

void require(bool condition, const char * reason) {
    if (!condition) {
        throw std::runtime_error(reason);
    }
}

indices select_experts(int step) {
    indices result;
    for (int slot = 0; slot < slots; ++slot) {
        result[slot] = (511 + 73 * (step * slots + slot)) % experts;
    }
    return result;
}

void pack_row(int expert, int r, block_rocmfp4_fast * packed) {
    for (int b = 0; b < blocks_per_row; ++b) {
        uint32_t hash = (uint32_t(expert * m + r) * blocks_per_row + b + 1u) * 0x9e3779b9u;
        hash ^= hash >> 16;
        hash *= 0x85ebca6bu;
        hash ^= hash >> 13;
        const unsigned phase = hash & 15u;
        for (unsigned j = 0; j < 16; ++j) {
            const unsigned low = (j + phase) & 15u;
            packed[b].qs[j] = uint8_t(low | ((15u - low) << 4));
        }
        packed[b].e = uint8_t(48u + (hash >> 4) % 24u);
    }
}

activation make_activation() {
    activation x;
    for (int s = 0; s < slots; ++s) {
        for (int j = 0; j < k; ++j) {
            const int v = 1 + (j * 7 + s * 11) % 29;
            x[s * k + j] = float(j % 2 ? -v : v) / 13.0f;
        }
    }
    return x;
}

bool layout(const ggml_tensor * t, ggml_type type, const std::array<int64_t, 4> & shape,
            const std::array<size_t, 4> & strides) {
    return t->type == type && std::equal(shape.begin(), shape.end(), t->ne) &&
           std::equal(strides.begin(), strides.end(), t->nb);
}

struct fixture {
    std::unique_ptr<ggml_context, decltype(&ggml_free)> ctx{ggml_init({context_bytes, nullptr, true}), ggml_free};
    ggml_tensor * w;
    ggml_tensor * x;
    ggml_tensor * id_root;
    ggml_tensor * id;
    ggml_tensor * dst;
    ggml_cgraph * graph;

    fixture() {
        require(bool(ctx), "ggml_init");
        auto * c = ctx.get();
        w = ggml_new_tensor_3d(c, GGML_TYPE_Q4_0_ROCMFP4_FAST, k, m, experts);
        x = ggml_new_tensor_3d(c, GGML_TYPE_F32, k, slots, 1);
        id_root = ggml_new_tensor_2d(c, GGML_TYPE_I32, experts, 1);
        id = ggml_view_4d(c, id_root, slots, 1, 1, 1, id_root->nb[1], id_root->nb[2], id_root->nb[3], 0);
        dst = ggml_mul_mat_id(c, w, x, id);
        graph = ggml_new_graph_custom(c, 8, false);
        ggml_build_forward_expand(graph, dst);
        require(layout(w, GGML_TYPE_Q4_0_ROCMFP4_FAST, {k, m, experts, 1},
                    {17, row_bytes, expert_bytes, expert_bytes * experts}) && ggml_is_contiguous(w) &&
                ggml_nbytes(w) == 445644800 && !w->view_src, "weight layout");
        require(layout(x, GGML_TYPE_F32, {k, slots, 1, 1}, {4, 2560, 25600, 25600}) &&
                layout(dst, GGML_TYPE_F32, {m, slots, 1, 1}, {4, 10240, 102400, 102400}), "F32 layout");
        require(layout(id_root, GGML_TYPE_I32, {experts, 1, 1, 1}, {4, 2048, 2048, 2048}) &&
                layout(id, GGML_TYPE_I32, {slots, 1, 1, 1}, {4, 2048, 2048, 2048}) &&
                id->view_src == id_root && id->view_offs == 0 &&
                ggml_nbytes(id_root) == 2048 && ggml_nbytes(id) == 40, "ID view layout");
        require(ggml_graph_n_nodes(graph) == 2 && ggml_graph_node(graph, 0) == id &&
                id->op == GGML_OP_VIEW && ggml_graph_node(graph, 1) == dst &&
                dst->op == GGML_OP_MUL_MAT_ID && dst->src[0] == w && dst->src[1] == x &&
                dst->src[2] == id, "expected exactly one compute node");
    }
};

void compare(const activation & x, const indices & selected, const float * actual, int step) {
    row packed;
    std::array<float, k> decoded;
    constexpr double ku = k * 0x1p-24;
    double max_abs = 0, max_rel = 0, max_bound_fraction = 0, error_sq = 0, reference_sq = 0;
    for (int s = 0; s < slots; ++s) {
        for (int r = 0; r < m; ++r) {
            pack_row(selected[s], r, packed.data());
            rocmfp4_dequantize_row_q4_0_fast(packed.data(), decoded.data(), k);
            double expected = 0, sum_abs = 0;
            for (int j = 0; j < k; ++j) {
                const double product = double(decoded[j]) * x[s * k + j];
                expected += product;
                sum_abs += std::abs(product);
            }
            const double bound = 2 * ku / (1 - ku) * sum_abs + 1e-7;
            if (!actual) {
                std::printf("reference,%d,%d,%d,%a,%a\n", step, s, r, expected, bound);
                continue;
            }
            const double value = actual[s * m + r];
            const double error = std::abs(value - expected);
            if (!std::isfinite(value) || error > bound) {
                std::fprintf(stderr, "mismatch slot=%d expert=%d row=%d actual=%.9g expected=%.17g bound=%.9g\n",
                             s, selected[s], r, value, expected, bound);
                throw std::runtime_error("FAST F32 reference mismatch");
            }
            max_abs = std::max(max_abs, error);
            if (std::abs(expected) > 1e-6) {
                max_rel = std::max(max_rel, error / std::abs(expected));
            }
            max_bound_fraction = std::max(max_bound_fraction, error / bound);
            error_sq += error * error;
            reference_sq += expected * expected;
        }
    }
    if (actual) {
        require(reference_sq > 0, "degenerate reference");
        std::printf("numeric,step=%d,n=%d,max_abs=%.9g,max_rel_gt_1e-6=%.9g,nmse=%.9g,max_bound_fraction=%.9g\n",
                    step, slots * m, max_abs, max_rel, error_sq / reference_sq, max_bound_fraction);
    }
}

void run_gpu(std::string_view mode, const std::filesystem::path & library, fixture & f, const activation & x) {
#if !defined(_WIN32)
    throw std::runtime_error("GPU modes require Windows");
#endif
    require(library.is_absolute() && library.filename() == "ggml-hip.dll" &&
            std::filesystem::is_regular_file(library), "specify the verified absolute ggml-hip.dll path");
    const auto canonical = std::filesystem::canonical(library);
    std::printf("load,%s\n", canonical.string().c_str());
    const auto reg = ggml_backend_load(canonical.string().c_str());
    require(reg && ggml_backend_reg_dev_count(reg) == 1, "expected one HIP device");
    const auto dev = ggml_backend_reg_dev_get(reg, 0);
    require(std::strcmp(ggml_backend_dev_name(dev), "ROCm0") == 0 &&
            ggml_backend_dev_supports_op(dev, f.dst), "expected eligible FAST on ROCm0");
    std::unique_ptr<ggml_backend, decltype(&ggml_backend_free)> backend{ggml_backend_dev_init(dev, nullptr), ggml_backend_free};
    require(bool(backend), "backend init failed");
    const auto buft = ggml_backend_get_default_buffer_type(backend.get());
    require(buft && ggml_backend_buft_get_device(buft) == dev && !ggml_backend_buft_is_host(buft) &&
            std::strcmp(ggml_backend_buft_name(buft), "ROCm0") == 0, "expected ROCm0 device buffer type");
    std::unique_ptr<ggml_backend_buffer, decltype(&ggml_backend_buffer_free)> buffer{
        ggml_backend_alloc_ctx_tensors(f.ctx.get(), backend.get()), ggml_backend_buffer_free};
    require(bool(buffer), "device allocation failed");
    ggml_backend_buffer_set_usage(buffer.get(), GGML_BACKEND_BUFFER_USAGE_WEIGHTS);
    for (auto * t : {f.w, f.x, f.id_root, f.id, f.dst}) {
        require(t->buffer == buffer.get() && t->data, "tensor lacks expected device storage");
    }
    require(ggml_backend_buffer_get_type(buffer.get()) == buft && f.id->data == f.id_root->data &&
            ggml_backend_dev_supports_op(dev, f.dst), "allocated FAST graph rejected");
    std::printf("placement,name=%s,description=%s,buffer=%s,alignment=%zu,buffer_bytes=%zu,weight_alloc_bytes=%zu,context_capacity=%zu,context_used=%zu\n",
                ggml_backend_dev_name(dev), ggml_backend_dev_description(dev), ggml_backend_buft_name(buft),
                ggml_backend_buft_get_alignment(buft), ggml_backend_buffer_get_size(buffer.get()),
                ggml_backend_buft_get_alloc_size(buft, f.w), context_bytes, ggml_used_mem(f.ctx.get()));
    {
        std::vector<block_rocmfp4_fast> packed(m * blocks_per_row);
        for (int e = 0; e < experts; ++e) {
            for (int r = 0; r < m; ++r) {
                pack_row(e, r, packed.data() + r * blocks_per_row);
            }
            ggml_backend_tensor_set(f.w, packed.data(), e * expert_bytes, expert_bytes);
        }
    }
    std::array<int32_t, experts> padded_ids;
    padded_ids.fill(-99);
    ggml_backend_tensor_set(f.id_root, padded_ids.data(), 0, ggml_nbytes(f.id_root));
    ggml_backend_tensor_set(f.x, x.data(), 0, ggml_nbytes(f.x));
    ggml_backend_tensor_memset(f.dst, 0xff, 0, ggml_nbytes(f.dst));
    ggml_backend_synchronize(backend.get());
    std::printf("ready,mode=%.*s,id_pitch=%zu,id_span=%zu,id_offset=%zu,derived_U=10,derived_N_per_expert=1,"
                "derived_f32_expansions=10,derived_sgemm_apis=10,derived_id_d2h_bytes=40,derived_map_h2d_bytes=80\n",
                int(mode.size()), mode.data(), f.id->nb[1], ggml_nbytes(f.id), f.id->view_offs);

    const bool verify = mode == "verify";
    const bool rotate = mode == "rotate";
    const int total = verify ? 1 : warmup_ops + samples;
    std::array<double, warmup_ops + samples> elapsed{};
    indices selected{};
    const auto compute_window_start = unix_ms();
    for (int step = 0; step < total; ++step) {
        selected = select_experts(rotate ? step : 0);
        ggml_backend_tensor_set(f.id, selected.data(), 0, ggml_nbytes(f.id));
        const auto begin = clock_type::now();
        const auto status = ggml_backend_graph_compute(backend.get(), f.graph);
        const auto end = clock_type::now();
        require(status == GGML_STATUS_SUCCESS, "MUL_MAT_ID compute failed");
        elapsed[step] = std::chrono::duration<double, std::milli>(end - begin).count();
    }
    std::printf("compute_window,utc_start_ms=%lld,utc_end_ms=%lld\n", compute_window_start, unix_ms());
    if (!verify) {
        for (int step = 0; step < total; ++step) {
            const char * phase = step == 0 ? "first" : step < warmup_ops ? "warmup" : "warm";
            std::printf("op,%s,%d,%.9f", phase, step, elapsed[step]);
            for (int expert : select_experts(rotate ? step : 0)) {
                std::printf(",%d", expert);
            }
            std::printf("\n");
        }
    }
    std::vector<float> result(slots * m);
    ggml_backend_tensor_get(f.dst, result.data(), 0, ggml_nbytes(f.dst));
    compare(x, selected, result.data(), rotate ? last_step : 0);
    if (!verify) {
        const auto warm = elapsed.begin() + warmup_ops;
        std::sort(warm, elapsed.end());
        const double median = (warm[samples / 2 - 1] + warm[samples / 2]) / 2;
        std::printf("summary,n=%d,warmup=%d,median_ms=%.9f,min_ms=%.9f,max_ms=%.9f\n",
                    samples, warmup_ops, median, *warm, elapsed.back());
    }
    // Let the existing 2 s monitors sample the retained device arena and pool.
    std::printf("resident_observation,utc_start_ms=%lld,ms=4000\n", unix_ms());
    std::this_thread::sleep_for(std::chrono::seconds(4));
}
} // namespace

int main(int argc, char ** argv) {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    const std::string_view mode = argc > 1 ? argv[1] : "";
    if (mode == "--help" && argc == 2) {
        std::puts("evox2-tg-a0 reference | {verify|fixed|rotate} <absolute path to verified ggml-hip.dll>");
        return 0;
    }
    const bool reference = mode == "reference" && argc == 2;
    const bool gpu = (mode == "verify" || mode == "fixed" || mode == "rotate") && argc == 3;
    if (!reference && !gpu) {
        std::fputs("Invalid arguments. See --help.\n", stderr);
        return 2;
    }
    try {
        fixture f;
        const auto x = make_activation();
        if (reference) {
            compare(x, select_experts(0), nullptr, 0);
            compare(x, select_experts(last_step), nullptr, last_step);
            std::printf("PASS reference layout=1 rows=%d\n", 2 * slots * m);
        } else {
            run_gpu(mode, argv[2], f, x);
            std::printf("PASS %s\n", argv[1]);
        }
    } catch (const std::exception & error) {
        std::fprintf(stderr, "FAIL %s\n", error.what());
        return 1;
    }
}
