#include "ggml-backend-impl.h"
#include "rocmfp4.h"

#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <memory>
#include <random>
#include <string>
#include <vector>

#define __device__
#define __forceinline__ inline
#define __global__

struct float2 { float x, y; };
struct { unsigned x, y; } blockIdx, threadIdx;
static float lane_sums[32];

template<int width>
static float warp_reduce_sum(float val) {
    static_assert(width == 32);
    lane_sums[threadIdx.x] = val;
    if (threadIdx.x == 0) {
        for (int offset = width / 2; offset > 0; offset /= 2) {
            for (int lane = 0; lane < offset; ++lane) {
                lane_sums[lane] += lane_sums[lane + offset];
            }
        }
        return lane_sums[0];
    }
    return 0;
}

static float __uint_as_float(uint32_t bits) {
    float value;
    std::memcpy(&value, &bits, sizeof(value));
    return value;
}

static uint32_t float_bits(float value) {
    uint32_t bits;
    std::memcpy(&bits, &value, sizeof(bits));
    return bits;
}

static constexpr int GGML_CUDA_CC_OFFSET_AMD = 0x1000000;
static constexpr int CUDA_GET_ROWS_BLOCK_SIZE = 256;
static struct {
    int device_count = 1;
    int physical_device_count = 1;
    struct { int cc; int warp_size; bool integrated; } devices[1] = {{GGML_CUDA_CC_OFFSET_AMD + 0x1151, 32, true}};
} device_info;
static bool unified_memory;
static ggml_backend_buffer_type cuda_buft, host_buft, split_buft;
struct ggml_backend_cuda_buffer_context { int device; void * base; };

static auto & ggml_cuda_info() { return device_info; }
static bool ggml_cuda_unified_memory_enabled() { return unified_memory; }
static ggml_backend_buffer_type_t ggml_backend_cuda_buffer_type(int) { return &cuda_buft; }
static bool ggml_backend_buft_is_cuda_host(ggml_backend_buffer_type_t buft) { return buft == &host_buft; }

static void * ggml_backend_cuda_buffer_get_base(ggml_backend_buffer_t buf) {
    return static_cast<ggml_backend_cuda_buffer_context *>(buf->context)->base;
}

void * ggml_backend_buffer_get_base(ggml_backend_buffer_t buf) { return buf->iface.get_base(buf); }
bool ggml_backend_buffer_is_host(ggml_backend_buffer_t buf) { return buf->buft == &host_buft; }

int64_t ggml_blck_size(ggml_type type) {
    return type == GGML_TYPE_Q4_0_ROCMFP4_FAST || type == GGML_TYPE_Q4_0 ? 32 : 1;
}
size_t ggml_type_size(ggml_type type) {
    if (type == GGML_TYPE_Q4_0_ROCMFP4_FAST) { return 17; }
    if (type == GGML_TYPE_Q4_0) { return 18; }
    return 4;
}
static ggml_prec src_prec = GGML_PREC_UNDEFINED;
static ggml_prec acc_prec = GGML_PREC_UNDEFINED;
ggml_prec ggml_prec_get_src(const ggml_tensor *, int) { return src_prec; }
ggml_prec ggml_prec_get_acc(const ggml_tensor *) { return acc_prec; }

#include "snippets.inc"

static void test_decoder() {
    for (int scale = 0; scale < 256; ++scale) {
        block_rocmfp4_fast packed{};
        packed.e = uint8_t(scale);
        for (int j = 0; j < 16; ++j) {
            packed.qs[j] = uint8_t(j | (15 - j) << 4);
        }
        float cpu[32];
        rocmfp4_dequantize_row_q4_0_fast(&packed, cpu, 32);
        for (int j = 0; j < 16; ++j) {
            float2 gpu;
            dequantize_rocmfp4_fast(&packed, 0, j, gpu);
            const uint32_t low_sign = cpu[j] == 0 && j > 8 ? 0x80000000u : 0;
            const uint32_t high_sign = cpu[j + 16] == 0 && 15 - j > 8 ? 0x80000000u : 0;
            assert(float_bits(gpu.x) == (float_bits(cpu[j]) | low_sign));
            assert(float_bits(gpu.y) == (float_bits(cpu[j + 16]) | high_sign));
        }
    }
    std::puts("PASS decoder 256 scales x 16 codes x 2 nibble positions (8192 bits checked)");
}

static ggml_tensor tensor(ggml_type type, std::array<int64_t, 4> shape, std::array<size_t, 4> strides,
                          ggml_backend_buffer_t buffer, ggml_tensor * root = nullptr, size_t off = 0) {
    ggml_tensor t{};
    t.type = type;
    std::copy(shape.begin(), shape.end(), t.ne);
    std::copy(strides.begin(), strides.end(), t.nb);
    t.buffer = buffer;
    t.view_src = root;
    t.view_offs = off;
    t.data = root ? static_cast<char *>(root->data) + off : ggml_backend_buffer_get_base(buffer);
    return t;
}

static void test_dispatch(block_rocmfp4_fast * weights, float * x, int32_t * ids, float * out) {
    ggml_backend_cuda_buffer_context contexts[] = {{0, weights}, {0, x}, {0, ids}, {0, out}};
    ggml_backend_buffer buffers[4]{};
    const size_t sizes[] = {expert_bytes * experts, sizeof(activation), experts * 4, m * slots * 4};
    for (size_t j = 0; j < 4; ++j) {
        buffers[j].iface.get_base = ggml_backend_cuda_buffer_get_base;
        buffers[j].context = &contexts[j];
        buffers[j].buft = &cuda_buft;
        buffers[j].size = sizes[j];
    }
    auto w = tensor(GGML_TYPE_Q4_0_ROCMFP4_FAST, {k, m, experts, 1}, {17, row_bytes, expert_bytes, sizes[0]}, buffers);
    auto a = tensor(GGML_TYPE_F32, {k, slots, 1, 1}, {4, 2560, 25600, 25600}, buffers + 1);
    auto id_root = tensor(GGML_TYPE_I32, {experts, 1, 1, 1}, {4, 2048, 2048, 2048}, buffers + 2);
    auto id = tensor(GGML_TYPE_I32, {slots, 1, 1, 1}, {4, 2048, 2048, 2048}, buffers + 2, &id_root, 28);
    auto dst = tensor(GGML_TYPE_F32, {m, slots, 1, 1}, {4, 10240, 102400, 102400}, buffers + 3);
    dst.op = GGML_OP_MUL_MAT_ID;
    dst.src[0] = &w;
    dst.src[1] = &a;
    dst.src[2] = &id;
    auto check = [&](const char * name, bool expect, bool legacy) {
        assert(rocmfp4_fast_tg_direct_dot_supported(&dst, 0) == expect);
        assert(rocmfp4_fast_supported(&dst, 0, true) == legacy);
        std::printf("PASS guard %-24s direct=%d legacy=%d\n", name, expect, legacy);
    };

    check("ID view offset 28", true, true);
    assert(ggml_nbytes(&id) == 40);
    id.view_offs = 0;
    id.data = id_root.data;
    check("TG-A0 offset zero", true, true);

    const auto saved_id = id;
    id.nb[1] = id.nb[2] = id.nb[3] = 40;
    check("compact ID pitch", false, true);
    id = saved_id;
    w.nb[3] += sizeof(block_rocmfp4_fast);
    check("weight singleton stride", false, true);
    w.nb[3] -= sizeof(block_rocmfp4_fast);
    a.nb[1] += sizeof(float);
    check("padded activation", false, false);
    a.nb[1] -= sizeof(float);
    id.view_offs = 2020;
    id.data = ids + 505;
    check("ID span exceeds root", false, false);
    id.view_offs = 1;
    id.data = reinterpret_cast<char *>(ids) + 1;
    check("unaligned ID offset", false, false);
    id = saved_id;
    --buffers[2].size;
    check("root exceeds buffer", false, false);
    ++buffers[2].size;
    buffers[2].buft = &host_buft;
    check("host ID", false, true);
    buffers[2].buft = &cuda_buft;
    buffers[1].buft = &host_buft;
    check("host activation", false, true);
    buffers[1].buft = &cuda_buft;
    buffers[3].buft = &host_buft;
    check("pinned host output", false, true);
    buffers[3].buft = &cuda_buft;
    buffers[0].buft = &split_buft;
    check("split weight", false, false);
    buffers[0].buft = &cuda_buft;
    unified_memory = true;
    check("managed mode", false, true);
    unified_memory = false;
    contexts[2].device = 1;
    check("different buffer device", false, true);
    contexts[2].device = 0;
    device_info.physical_device_count = 2;
    check("two physical devices", false, true);
    device_info.physical_device_count = 1;
    device_info.devices[0].warp_size = 64;
    check("wave64", false, true);
    device_info.devices[0].warp_size = 32;
    device_info.devices[0].cc -= 1;
    check("different architecture", false, false);
    device_info.devices[0].cc += 1;
    src_prec = GGML_PREC_F32;
    check("explicit src precision", false, false);
    src_prec = GGML_PREC_UNDEFINED;
    acc_prec = GGML_PREC_F32;
    check("explicit F32 acc", true, true);
    acc_prec = GGML_PREC_UNDEFINED;

    dst.data = contexts[3].base = weights;
    check("output aliases weights", false, true);
    dst.data = contexts[3].base = out;
    const auto saved_a = a;
    const auto saved_dst = dst;
    a.ne[1] = 1;
    a.nb[2] = a.nb[3] = a.nb[1];
    check("broadcast activation", false, true);
    a = saved_a;

    a.ne[2] = dst.ne[2] = id.ne[1] = id_root.ne[1] = 2;
    a.nb[3] *= 2;
    dst.nb[3] *= 2;
    id_root.nb[2] *= 2;
    id_root.nb[3] *= 2;
    id.nb[2] *= 2;
    id.nb[3] *= 2;
    for (int i = 1; i <= 3; ++i) { buffers[i].size *= 2; }
    check("T=2 (PP)", false, true);
    a = saved_a;
    dst = saved_dst;
    id = saved_id;

    // The compute-forward branch is additionally gated by the op and weight dtype.
    assert(dst.op == GGML_OP_MUL_MAT_ID && w.type == GGML_TYPE_Q4_0_ROCMFP4_FAST);
    assert(!rocmfp4_fast_tg_env_enabled("HIP4C1_TEST_SWITCH"));
    setenv("HIP4C1_TEST_SWITCH", "0", 1);
    assert(!rocmfp4_fast_tg_env_enabled("HIP4C1_TEST_SWITCH"));
    setenv("HIP4C1_TEST_SWITCH", "01", 1);
    assert(!rocmfp4_fast_tg_env_enabled("HIP4C1_TEST_SWITCH"));
    setenv("HIP4C1_TEST_SWITCH", "1", 1);
    assert(rocmfp4_fast_tg_env_enabled("HIP4C1_TEST_SWITCH"));
    std::puts("PASS opt-in value contract");
}

static void emulate(const block_rocmfp4_fast * w, const float * x, const int32_t * ids, float * y) {
    for (blockIdx.y = 0; blockIdx.y < slots; ++blockIdx.y) {
        for (blockIdx.x = 0; blockIdx.x < m / rocmfp4_fast_tg_rows_per_block; ++blockIdx.x) {
            for (threadIdx.y = 0; threadIdx.y < rocmfp4_fast_tg_rows_per_block; ++threadIdx.y) {
                for (int lane = 31; lane >= 0; --lane) {
                    threadIdx.x = unsigned(lane);
                    rocmfp4_fast_tg_direct_dot(w, x, ids, y);
                }
            }
        }
    }
}

static void check_dot(const char * name, block_rocmfp4_fast * w, const activation & x, const indices & ids, bool edge) {
    constexpr size_t offset = 7;
    std::array<int32_t, experts> id_parent;
    id_parent.fill(-99);
    std::copy(ids.begin(), ids.end(), id_parent.begin() + offset);

    for (int32_t expert : ids) {
        if (expert < 0 || expert >= experts) { continue; }
        for (int r = 0; r < m; ++r) {
            auto * packed = w + (expert * m + r) * blocks_per_row;
            pack_row(expert, r, packed);
            if (edge) {
                for (int block = 0; block < blocks_per_row; ++block) {
                    packed[block].e = uint8_t(r + block + expert);
                }
                if (expert == 511 && r == 0) {
                    packed[0].e = 56;
                    packed[0].qs[0] = 0x11;
                }
            }
        }
    }
    constexpr float sentinel = 90422.0f;
    std::vector<float> out(m * slots + 2, sentinel);
    emulate(w, x.data(), id_parent.data() + offset, out.data() + 1);
    assert(out.front() == sentinel && out.back() == sentinel);
    for (size_t j = 0; j < id_parent.size(); ++j) {
        assert(id_parent[j] == (j >= offset && j < offset + slots ? ids[j - offset] : -99));
    }

    double max_fraction = 0, max_abs = 0, error_sq = 0, reference_sq = 0;
    constexpr double ku = k * 0x1p-24;
    for (int s = 0; s < slots; ++s) {
        for (int r = 0; r < m; ++r) {
            const float actual = out[1 + s * m + r];
            const int expert = ids[s];
            if (expert < 0 || expert >= experts) {
                assert(float_bits(actual) == (expert == -1 ? 0u : 0x7fc00000u));
                continue;
            }

            float decoded[k];
            rocmfp4_dequantize_row_q4_0_fast(w + (expert * m + r) * blocks_per_row, decoded, k);
            double expected = 0, sum_abs = 0;
            for (int j = 0; j < k; ++j) {
                const double product = double(decoded[j]) * x[s * k + j];
                expected += product;
                sum_abs += std::abs(product);
            }
            const double bound = 2 * ku / (1 - ku) * sum_abs + 1e-7;
            const double error = std::abs(actual - expected);
            assert(std::isfinite(actual) && error <= bound);
            if (edge && s == 0) { assert(error == 0); }
            max_fraction = std::max(max_fraction, error / bound);
            max_abs = std::max(max_abs, error);
            error_sq += error * error;
            reference_sq += expected * expected;
        }
    }
    std::printf("PASS %s n=%d max_abs=%.9g nmse=%.9g max_bound_fraction=%.9g\n", name,
                m * slots, max_abs, reference_sq > 0 ? error_sq / reference_sq : 0, max_fraction);
}

int main() {
    test_decoder();
    auto weights = std::unique_ptr<block_rocmfp4_fast[]>(new block_rocmfp4_fast[experts * m * blocks_per_row + 1]);
    auto x = make_activation();
    std::array<int32_t, experts> ids{};
    std::vector<float> out(m * slots);
    test_dispatch(weights.get(), x.data(), ids.data(), out.data());

    check_dot("TG-A0 verify/fixed (step 0)", weights.get(), x, select_experts(0), false);
    check_dot("TG-A0 rotate (step 36)", weights.get(), x, select_experts(last_step), false);
    std::fill_n(x.begin(), k, 0.0f);
    x[k - 1] = 1.0f;
    std::mt19937 rng(20261205);
    for (size_t j = 2 * k; j < x.size(); ++j) {
        x[j] = float(int(rng() % 65537) - 32768) * 0x1p-14f;
    }
    std::fill_n(x.begin() + k, k, 0.0f);
    x[k] = 1.0f;
    x[k + 16] = -(1.0f - 0x1p-20f);
    const indices edge_ids = {0, 511, 511, -1, 0, 512, -2, INT32_MIN, INT32_MAX, 37};
    check_dot("edge/offset/duplicate/invalid/one-hot/cancellation", weights.get() + 1, x, edge_ids, true);
    indices skipped;
    skipped.fill(-1);
    check_dot("all skipped", nullptr, x, skipped, false);
}
