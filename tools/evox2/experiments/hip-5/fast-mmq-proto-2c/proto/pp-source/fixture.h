#pragma once
#ifndef PP_A0_FAST_MMQ_PROTO
#define PP_A0_FAST_MMQ_PROTO 0
#endif

#include <array>
#include <chrono>
#include <cstdint>
#include <iosfwd>
#include <string>
#include <vector>

namespace pp {
constexpr int k = 640, m = 2560, slots = 10;
constexpr size_t block_bytes = 17, row_bytes = k / 32 * block_bytes, expert_bytes = m * row_bytes;
constexpr uint64_t mib = 1ull << 20, gib = 1ull << 30;
constexpr size_t context_bytes = 64 * 1024;
constexpr const char * source_sha = "ce6ce3646d7da98b028447b8f42697c78f26f897";
constexpr const char * hip_sha = "0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37";
constexpr const char * boundary = "input_ready_to_backend_stream_sync_return";
using clock = std::chrono::steady_clock;
using dims = std::array<uint64_t, 4>;
using packed_row = std::array<uint8_t, row_bytes>;

void require(bool condition, const char * message);
uint64_t add(uint64_t a, uint64_t b);
uint64_t mul(uint64_t a, uint64_t b);
double ms(clock::time_point begin);
int64_t utc_ms();
uint32_t float_bits(float value);

struct hash64 {
    uint64_t value = 14695981039346656037ull;
    void bytes(const void * data, size_t size);
    void word(uint32_t word);
    std::string hex() const;
};

struct tensor {
    int type;
    dims ne, nb;
    uint64_t block, offset;
    uint64_t span() const;
};

tensor contiguous(int type, dims shape);
void check_view(const tensor & view, const tensor & root);

struct config {
    std::string distribution = "balanced-fixed";
    unsigned tokens = 1024, active = 512, pitch = 2048, offset = 0;
    uint32_t seed = 1;
    unsigned warmup = 5, samples = 20, first_step = 0;
    uint64_t device_budget = 2 * gib, host_budget = 2 * gib;
    bool verify = false;

    bool small() const;
    unsigned experts() const;
    unsigned ops() const;
    void validate() const;
};

struct plan {
    config cfg;
    tensor w, x, y, id_root, ids;
    uint64_t weight_alloc, payload, arena, maps, gather, scatter, expansion;
    uint64_t pool_reserve, blas_reserve, device_runtime_reserve, device_required;
    uint64_t schedules, activation, weight_chunk, readback, reference_work, grouping, host_runtime_reserve, host_required;
    explicit plan(config cfg);
    uint64_t scratch() const;
    uint64_t device_with_arena(uint64_t actual) const;
};

struct schedule {
    unsigned step, valid = 0, used = 0;
    std::vector<int32_t> ordered;
    std::vector<unsigned> counts;
    std::vector<int32_t> storage;
    hash64 ids_hash, storage_hash;
};

void check_ids(const std::vector<int32_t> & ids, unsigned experts, size_t expected);
schedule make_schedule(const plan & p, unsigned step);
float decode_value(uint8_t scale, unsigned code);
void pack_row(const config & cfg, unsigned expert, unsigned row, uint8_t * packed);
void fill_expert(const config & cfg, unsigned expert, std::vector<uint8_t> & bytes);
std::vector<float> make_activation(const config & cfg);

struct reference {
    double value, bound;
};
reference dot(const config & cfg, const float * x, int32_t expert, unsigned row);
std::vector<size_t> comparison_indices(const config & cfg, const schedule & route);

struct numeric {
    size_t finite_checked = 0, nonfinite = 0, sentinel_checked = 0, sentinel_mismatch = 0;
    size_t compared = 0, mismatch = 0, worst_index = 0;
    double max_abs = 0, max_rel = 0, rms = 0, max_bound_fraction = 0;
    hash64 output_hash;
    bool has_mismatch = false;
    size_t first_mismatch = 0;
    bool passed() const;
};

numeric compare(const config & cfg, const schedule & route, const std::vector<float> & x,
                const std::vector<float> & y);

void write_config(std::ostream & out, const config & cfg);
void write_plan(std::ostream & out, const plan & p);
void write_schedule(std::ostream & out, const schedule & route);
const char * phase(const config & cfg, unsigned index);
} // namespace pp

#if PP_A0_FAST_MMQ_PROTO
namespace pp {
struct qblock { float d; int8_t q[32]; };
struct quality {
    size_t compared = 0, nz = 0;
    double absolute = 0, relative = 0, p99 = 0, rms = 0, cosine = 0, ref = 0, actual = 0;
};
qblock quant32(const float *);
reference dot_q8_1_ref(const config &, const float *, int, unsigned);
numeric compare_q8_1(const config &, const schedule &, const std::vector<float> &,
                     const std::vector<float> &, quality &);
}
#endif
