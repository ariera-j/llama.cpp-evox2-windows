#include "fixture.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <iomanip>
#include <limits>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <utility>

namespace pp {
static_assert(sizeof(size_t) == 8 && sizeof(float) == 4 && std::numeric_limits<float>::is_iec559);

void require(bool condition, const char * message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

uint64_t add(uint64_t a, uint64_t b) {
    require(b <= UINT64_MAX - a, "integer addition overflow");
    return a + b;
}

uint64_t mul(uint64_t a, uint64_t b) {
    require(a == 0 || b <= UINT64_MAX / a, "integer multiplication overflow");
    return a * b;
}

double ms(clock::time_point begin) {
    return std::chrono::duration<double, std::milli>(clock::now() - begin).count();
}

int64_t utc_ms() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

uint32_t float_bits(float value) {
    uint32_t bits;
    std::memcpy(&bits, &value, sizeof(bits));
    return bits;
}

void hash64::bytes(const void * data, size_t size) {
    const auto * next = static_cast<const uint8_t *>(data);
    for (size_t i = 0; i < size; ++i) {
        value = (value ^ next[i]) * 1099511628211ull;
    }
}

void hash64::word(uint32_t value) {
    const uint8_t little[] = {uint8_t(value), uint8_t(value >> 8), uint8_t(value >> 16), uint8_t(value >> 24)};
    bytes(little, sizeof(little));
}

std::string hash64::hex() const {
    std::ostringstream out;
    out << std::hex << std::setw(16) << std::setfill('0') << value;
    return out.str();
}

uint64_t tensor::span() const {
    require(block != 0 && ne[0] >= block && ne[0] % block == 0, "invalid tensor block shape");
    uint64_t result = nb[0];
    uint64_t inner_span = nb[0];
    for (unsigned axis = 0; axis < 4; ++axis) {
        require(ne[axis] != 0 && nb[axis] != 0 && nb[axis] >= inner_span, "invalid tensor stride or shape");
        const uint64_t steps = ne[axis] / (axis == 0 ? block : 1) - 1;
        result = add(result, mul(steps, nb[axis]));
        inner_span = result;
    }
    return result;
}

tensor contiguous(int type, dims shape) {
    require(type == 101 || type == 0 || type == 26, "unsupported tensor type");
    const uint64_t block = type == 101 ? 32 : 1;
    const uint64_t size = type == 101 ? 17 : 4;
    require(shape[0] >= block && shape[0] % block == 0, "invalid contiguous tensor block shape");
    dims stride = {size, mul(size, shape[0] / block), 0, 0};
    stride[2] = mul(stride[1], shape[1]);
    stride[3] = mul(stride[2], shape[2]);
    tensor result{type, shape, stride, block, 0};
    (void) result.span();
    return result;
}

void check_view(const tensor & view, const tensor & root) {
    const auto view_span = view.span();
    require(root.offset == 0 && view.type == root.type && view.block == root.block &&
            view.nb[0] == root.nb[0] && view.offset % view.nb[0] == 0, "unsupported view root or alignment");
    require(add(view.offset, view_span) <= root.span(), "view span exceeds root");
}

bool config::small() const {
    return distribution == "small-valid" || distribution == "small-edges" || distribution == "small-sentinel";
}

unsigned config::experts() const { return small() ? 32 : 512; }
unsigned config::ops() const { return verify ? 1 : 1 + warmup + samples; }

void config::validate() const {
    require(warmup <= 100 && samples <= 100 && (verify ? warmup == 0 && samples == 0 : samples > 0),
            "verify requires zero warmup/samples; timing requires 1..100 samples and 0..100 warmup");
    require(first_step < 256 && ops() <= 256 - first_step, "schedule step outside 0..255");
    require(device_budget > 0 && device_budget <= 2 * gib && host_budget > 0 && host_budget <= 2 * gib,
            "budgets must be within the 2 GiB design caps");
    require(pitch == 2048 || pitch == 40, "unsupported ID pitch");
    if (small()) {
        require((tokens == 2 || tokens == 16) && active == 32 && verify, "small fixtures require E=32, T=2/16 and verify");
        require(offset == 0 || offset == (pitch == 40 ? 40u : 4u), "unsupported ID view offset");
        return;
    }
    require(tokens == 349 || tokens == 512 || tokens == 885 || tokens == 1024 || tokens == 2048,
            "unsupported performance token count");
    require(offset == 0, "performance ID requires zero offset");
    if (distribution == "subset-fixed" || distribution == "subset-rotate") {
        require(tokens == 1024 && (active == 128 || (distribution == "subset-fixed" && active == 10)),
                "subset requires T=1024, U=128 or fixed U=10");
    } else {
        require(active == 512 && (distribution == "balanced-fixed" || distribution == "balanced-rotate" ||
                    distribution == "hot8"), "unsupported distribution or active expert count");
        require(distribution != "hot8" || tokens == 1024, "hot8 requires T=1024");
    }
}

plan::plan(config input) : cfg(std::move(input)) {
    cfg.validate();
    const uint64_t rows = mul(cfg.tokens, slots);
    require(rows <= UINT32_MAX / 256 && mul(rows, k) <= INT32_MAX &&
            mul(rows, m) <= INT32_MAX && mul(k, m) <= INT32_MAX, "backend indexing limit");
    w = contiguous(101, {k, m, cfg.experts(), 1});
    x = contiguous(0, {k, slots, cfg.tokens, 1});
    y = contiguous(0, {m, slots, cfg.tokens, 1});
    const unsigned root_tokens = cfg.tokens + (cfg.offset == cfg.pitch ? 1 : 0);
    id_root = contiguous(26, {cfg.pitch / 4, root_tokens, 1, 1});
    ids = {26, {slots, cfg.tokens, 1, 1}, id_root.nb, 1, cfg.offset};
    check_view(ids, id_root);

    const auto align = [](uint64_t bytes) { return add(bytes, 127) / 128 * 128; };
    weight_alloc = add(w.span(), (512 - k % 512) / 32 * block_bytes);
    payload = add(add(w.span(), x.span()), add(y.span(), id_root.span()));
    arena = add(add(align(weight_alloc), align(x.span())), add(align(y.span()), align(id_root.span())));
    maps = mul(rows, 2 * sizeof(int32_t));
    gather = x.span();
    scatter = y.span();
    expansion = mul(mul(k, m), sizeof(float));
    pool_reserve = 64 * mib;
    blas_reserve = 256 * mib;
    device_runtime_reserve = 128 * mib;
    device_required = device_with_arena(arena);
    require(device_required <= cfg.device_budget, "device design budget exceeded");

    const uint64_t per_schedule = add(add(id_root.span(), mul(rows, 4)), add(mul(cfg.experts(), 4), 1024));
    schedules = mul(cfg.ops(), per_schedule);
    activation = x.span();
    weight_chunk = expert_bytes;
    readback = y.span();
    reference_work = add(64 * mib, mul(rows, 2 * sizeof(size_t)));
    grouping = add(add(ids.span(), mul(rows, 3 * sizeof(int32_t))), mul(cfg.experts(), 4));
    host_runtime_reserve = 128 * mib;
    host_required = add(add(add(schedules, activation), add(weight_chunk, readback)),
                        add(add(reference_work, grouping), host_runtime_reserve));
    require(host_required <= cfg.host_budget, "host design budget exceeded");
}

uint64_t plan::scratch() const {
    return add(add(maps, gather), add(scatter, expansion));
}

uint64_t plan::device_with_arena(uint64_t actual) const {
    return add(add(actual, scratch()), add(add(pool_reserve, blas_reserve), device_runtime_reserve));
}

void check_ids(const std::vector<int32_t> & ids, unsigned experts, size_t expected) {
    require(ids.size() == expected, "incorrect ID count");
    for (const int32_t id : ids) {
        require(id >= -1 && id < int32_t(experts), "ID out of range before backend");
    }
}

schedule make_schedule(const plan & p, unsigned step) {
    require(step < 256, "schedule step outside 0..255");
    const auto & c = p.cfg;
    const unsigned rows = c.tokens * slots;
    schedule result{};
    result.step = step;
    result.ordered.resize(rows);
    result.counts.resize(c.experts());
    result.storage.assign(p.id_root.span() / 4, -99);
    unsigned multiplier = 1, shift = 0;
    if (c.distribution == "balanced-rotate") {
        multiplier = 3 + 2 * (c.seed % 127);
        while (std::gcd(multiplier, rows) != 1) {
            multiplier += 2;
        }
        shift = 1 + c.seed % (rows - 256) + step;
    }
    for (unsigned n = 0; n < rows; ++n) {
        const unsigned t = n / slots, s = n % slots;
        int32_t id = (multiplier * n + shift) % rows % c.active;
        if (c.distribution == "subset-rotate") {
            id += 128 * (step % 4);
        } else if (c.distribution == "hot8") {
            const unsigned tail = 2 * t + (s % 2);
            id = s < 8 ? s : tail < 502 ? 10 + tail : 8 + (tail % 2);
        } else if (c.small()) {
            id = c.distribution == "small-sentinel" ? -1 : int32_t((31 + 7 * n) % 32);
            if (c.distribution == "small-edges") {
                if (s == 1) {
                    id = (31 + 7 * (n - 1)) % 32;
                } else if (s == 4 || n + 1 == rows) {
                    id = -1;
                }
            }
        }
        result.ordered[n] = id;
    }
    check_ids(result.ordered, c.experts(), rows);
    for (unsigned n = 0; n < rows; ++n) {
        const int32_t id = result.ordered[n];
        const size_t at = (c.offset + (n / slots) * c.pitch) / 4 + n % slots;
        result.storage.at(at) = id;
        result.ids_hash.word(uint32_t(id));
        if (id >= 0) {
            ++result.counts[id];
            ++result.valid;
        }
    }
    for (const int32_t id : result.storage) {
        result.storage_hash.word(uint32_t(id));
    }
    result.used = std::count_if(result.counts.begin(), result.counts.end(), [](unsigned n) { return n != 0; });
    return result;
}

float decode_value(uint8_t scale, unsigned code) {
    static constexpr int values[] = {0, 1, 2, 3, 4, 6, 8, 10, 0, -1, -2, -3, -4, -6, -8, -10};
    const int exponent = scale / 8, mantissa = scale % 8;
    const float factor = scale > 126 ? 0.0f :
        exponent == 0 ? mantissa * 0x1p-10f : std::ldexp(float(8 + mantissa), exponent - 11);
    return values[code] * factor;
}

static uint32_t mix(uint32_t value) {
    value *= 0x9e3779b9u;
    value ^= value >> 16;
    value *= 0x85ebca6bu;
    return value ^ (value >> 13);
}

void pack_row(const config & cfg, unsigned expert, unsigned row, uint8_t * packed) {
    static constexpr uint8_t edges[] = {0, 1, 7, 8, 9, 15, 16, 63, 64, 119, 120, 125, 126, 127, 128, 255};
    for (unsigned b = 0; b < k / 32; ++b) {
        const auto hash = mix((expert * m + row) * (k / 32) + b + 1u + cfg.seed * 0x1000193u);
        for (unsigned j = 0; j < 16; ++j) {
            const unsigned low = (j + hash) & 15u;
            packed[j] = uint8_t(low | ((15u - low) << 4));
        }
        packed[16] = cfg.small() ? edges[(expert + row + b) % std::size(edges)] : 48 + (hash >> 4) % 24;
        packed += block_bytes;
    }
}

void fill_expert(const config & cfg, unsigned expert, std::vector<uint8_t> & bytes) {
    require(expert < cfg.experts() && bytes.size() == expert_bytes, "invalid expert chunk");
    for (unsigned r = 0; r < m; ++r) {
        pack_row(cfg, expert, r, bytes.data() + r * row_bytes);
    }
}

std::vector<float> make_activation(const config & cfg) {
    std::vector<float> x(size_t(cfg.tokens) * slots * k);
    for (size_t i = 0; i < x.size(); ++i) {
        const auto hash = mix(uint32_t(i) + cfg.seed);
        const int code = int(hash % 127) - 63;
        x[i] = code == 0 && (hash & 128u) ? -0.0f : code * 0x1p-6f;
    }
    return x;
}

reference dot(const config & cfg, const float * x, int32_t expert, unsigned row) {
    if (expert == -1) {
        return {0, 0};
    }
    packed_row packed;
    pack_row(cfg, unsigned(expert), row, packed.data());
    double sum = 0, sum_abs = 0;
    for (unsigned j = 0; j < k; ++j) {
        const uint8_t * block = packed.data() + (j / 32) * block_bytes;
        const unsigned nibble = (block[j % 16] >> (j % 32 < 16 ? 0 : 4)) & 15u;
        const double term = double(decode_value(block[16], nibble)) * x[j];
        sum += term;
        sum_abs += std::abs(term);
    }
    constexpr double nu = 2 * k * 0x1p-24;
    return {sum, 1e-7 + nu / (1 - nu) * sum_abs};
}

std::vector<size_t> comparison_indices(const config & cfg, const schedule & route) {
    const size_t size = route.ordered.size() * m;
    if (cfg.small()) {
        std::vector<size_t> all(size);
        std::iota(all.begin(), all.end(), size_t{0});
        return all;
    }
    std::vector<size_t> first(cfg.experts(), size), last(cfg.experts(), size);
    for (size_t n = 0; n < route.ordered.size(); ++n) {
        const int32_t id = route.ordered[n];
        if (id >= 0) {
            if (first[id] == size) {
                first[id] = n;
            }
            last[id] = n;
        }
    }
    std::vector<size_t> points;
    for (unsigned e = 0; e < cfg.experts(); ++e) {
        if (first[e] != size) {
            points.push_back(first[e] * m);
            points.push_back(last[e] * m + m - 1);
            points.push_back(first[e] * m + 1 + mix(cfg.seed + e) % (m - 2));
        }
    }
    for (size_t at = route.ordered.size() - slots; at < route.ordered.size(); ++at) {
        points.push_back(at * m);
        points.push_back(at * m + m - 1);
    }
    std::sort(points.begin(), points.end());
    points.erase(std::unique(points.begin(), points.end()), points.end());
    return points;
}

bool numeric::passed() const { return mismatch == 0 && nonfinite == 0 && sentinel_mismatch == 0; }

numeric compare(const config & cfg, const schedule & route, const std::vector<float> & x,
                const std::vector<float> & y) {
    require(x.size() == route.ordered.size() * k && y.size() == route.ordered.size() * m,
            "incorrect numeric input or output size");
    numeric result;
    const auto fail = [&](size_t index) {
        if (!result.has_mismatch || index < result.first_mismatch) {
            result.has_mismatch = true;
            result.first_mismatch = index;
        }
    };
    for (size_t i = 0; i < y.size(); ++i) {
        const uint32_t bits = float_bits(y[i]);
        result.output_hash.word(bits);
        ++result.finite_checked;
        if (!std::isfinite(y[i])) {
            ++result.nonfinite;
            fail(i);
        }
        if (route.ordered[i / m] == -1) {
            ++result.sentinel_checked;
            if (bits != 0) {
                ++result.sentinel_mismatch;
                fail(i);
            }
        }
    }
    double error_squared = 0;
    size_t finite_compared = 0;
    for (const size_t i : comparison_indices(cfg, route)) {
        ++result.compared;
        const size_t n = i / m;
        const auto ref = dot(cfg, x.data() + n * k, route.ordered[n], unsigned(i % m));
        if (!std::isfinite(y[i])) {
            ++result.mismatch;
            continue;
        }
        ++finite_compared;
        const double error = std::abs(double(y[i]) - ref.value);
        if (error > ref.bound || (route.ordered[n] == -1 && float_bits(y[i]) != 0)) {
            ++result.mismatch;
            fail(i);
        }
        if (error > result.max_abs) {
            result.max_abs = error;
            result.worst_index = i;
        }
        if (ref.value != 0) {
            result.max_rel = std::max(result.max_rel, error / std::abs(ref.value));
        }
        if (ref.bound > 0) {
            result.max_bound_fraction = std::max(result.max_bound_fraction, error / ref.bound);
        }
        error_squared += error * error;
    }
    result.rms = finite_compared ? std::sqrt(error_squared / finite_compared) : 0;
    return result;
}

void write_config(std::ostream & out, const config & c) {
    out << "{\"schema\":\"pp-a0-config-v1\",\"distribution\":\"" << c.distribution
        << "\",\"tokens\":" << c.tokens << ",\"active\":" << c.active << ",\"pitch\":" << c.pitch
        << ",\"offset\":" << c.offset << ",\"seed\":" << c.seed << ",\"warmup\":" << c.warmup
        << ",\"samples\":" << c.samples << ",\"first_step\":" << c.first_step
        << ",\"device_budget\":" << c.device_budget << ",\"host_budget\":" << c.host_budget
        << ",\"mode\":\"" << (c.verify ? "verify" : "timing") << "\"}";
}

static void write_tensor(std::ostream & out, const tensor & t, uint64_t alloc, const char * root) {
    const auto array = [&](const dims & d) {
        out << '[' << d[0] << ',' << d[1] << ',' << d[2] << ',' << d[3] << ']';
    };
    out << "{\"type\":" << t.type << ",\"shape\":";
    array(t.ne);
    out << ",\"stride\":";
    array(t.nb);
    out << ",\"span\":" << t.span() << ",\"offset\":" << t.offset
        << ",\"allocation_bytes\":" << alloc << ",\"root\":";
    if (root) {
        out << '"' << root << '"';
    } else {
        out << "null";
    }
    out << '}';
}

void write_plan(std::ostream & out, const plan & p) {
    out << "{\"schema\":\"pp-a0-plan-v1\",\"source_sha\":\"" << source_sha << "\",\"backend_sha256\":\""
        << hip_sha << "\",\"boundary\":\"" << boundary << "\",\"fixture_hash\":\"fnv1a64-le\",\"config\":";
    write_config(out, p.cfg);
    out << ",\"tensors\":{\"w\":";
    write_tensor(out, p.w, p.weight_alloc, nullptr);
    out << ",\"x\":";
    write_tensor(out, p.x, p.x.span(), nullptr);
    out << ",\"y\":";
    write_tensor(out, p.y, p.y.span(), nullptr);
    out << ",\"ids_root\":";
    write_tensor(out, p.id_root, p.id_root.span(), nullptr);
    out << ",\"ids\":";
    write_tensor(out, p.ids, 0, "ids_root");
    out << "},\"op_count\":" << p.cfg.ops() << ",\"memory\":{\"payload\":" << p.payload
        << ",\"arena\":" << p.arena << ",\"scratch_maps\":" << p.maps << ",\"scratch_gather\":" << p.gather
        << ",\"scratch_scatter\":" << p.scatter << ",\"scratch_expand\":" << p.expansion
        << ",\"pool_reserve\":" << p.pool_reserve << ",\"blas_reserve\":" << p.blas_reserve
        << ",\"device_runtime_reserve\":" << p.device_runtime_reserve << ",\"device_required\":" << p.device_required
        << ",\"host_schedules\":" << p.schedules << ",\"host_activation\":" << p.activation
        << ",\"host_weight_chunk\":" << p.weight_chunk << ",\"host_readback\":" << p.readback
        << ",\"host_reference_work\":" << p.reference_work << ",\"host_grouping\":" << p.grouping
        << ",\"host_runtime_reserve\":" << p.host_runtime_reserve << ",\"host_required\":" << p.host_required << "}}";
}

void write_schedule(std::ostream & out, const schedule & s) {
    const auto array = [&](const auto & values) {
        out << '[';
        const char * comma = "";
        for (const auto value : values) {
            out << comma << value;
            comma = ",";
        }
        out << ']';
    };
    out << "{\"step\":" << s.step << ",\"valid\":" << s.valid << ",\"used\":" << s.used
        << ",\"ids_hash\":\"" << s.ids_hash.hex() << "\",\"storage_hash\":\"" << s.storage_hash.hex()
        << "\",\"counts\":";
    array(s.counts);
    out << ",\"ordered\":";
    array(s.ordered);
    out << '}';
}

const char * phase(const config & cfg, unsigned index) {
    return index == 0 ? "cold" : index <= cfg.warmup ? "warmup" : "steady";
}
} // namespace pp

#if PP_A0_FAST_MMQ_PROTO
namespace pp {
qblock quant32(const float * x) {
    float a = 0;
    for (int i = 0; i < 32; ++i) a = std::max(a, std::abs(x[i]));
    qblock v{};
    if (a > 0) {
        const float inv = 127.f / a;
        v.d = 1.f / inv;
        for (int i = 0; i < 32; ++i) v.q[i] = int8_t(std::roundf(x[i] * inv));
    }
    return v;
}

reference dot_q8_1_ref(const config & cfg, const float * x, int e, unsigned row) {
    if (e == -1) return {0,0};
    packed_row w;
    pack_row(cfg, e, row, w.data());
    double sum = 0, magnitude = 0;
    for (int b = 0; b < k/32; ++b) {
        const auto v = quant32(x + b*32);
        const auto * p = w.data() + b*17;
        int acc = 0;
        for (int j = 0; j < 32; ++j) {
            const unsigned code = (p[j%16] >> (4*(j/16))) & 15;
            acc += int(decode_value(64, code)) * int(v.q[j]);
        }
        const double term = double(acc) * decode_value(p[16], 1) * v.d;
        sum += term;
        magnitude += std::abs(term);
    }
    constexpr double nu = 4*(k/32)*0x1p-24;
    return {sum, 1e-7 + nu/(1-nu)*magnitude};
}
numeric compare_q8_1(const config & cfg, const schedule & route, const std::vector<float> & x,
                const std::vector<float> & y, quality & stats) {
    stats = {};
    require(x.size() == route.ordered.size() * k && y.size() == route.ordered.size() * m,
            "incorrect numeric input or output size");
    numeric result;
    const auto fail = [&](size_t index) {
        if (!result.has_mismatch || index < result.first_mismatch) {
            result.has_mismatch = true;
            result.first_mismatch = index;
        }
    };
    for (size_t i = 0; i < y.size(); ++i) {
        const uint32_t bits = float_bits(y[i]);
        result.output_hash.word(bits);
        ++result.finite_checked;
        if (!std::isfinite(y[i])) {
            ++result.nonfinite;
            fail(i);
        }
        if (route.ordered[i / m] == -1) {
            ++result.sentinel_checked;
            if (bits != 0) {
                ++result.sentinel_mismatch;
                fail(i);
            }
        }
    }
    double error_squared = 0;
    size_t finite_compared = 0;
    const auto indices = comparison_indices(cfg, route);
    std::vector<double> rel;
    rel.reserve(indices.size());
    for (const size_t i : indices) {
        ++result.compared;
        const size_t n = i / m;
        const auto ref = dot_q8_1_ref(cfg, x.data() + n * k, route.ordered[n], unsigned(i % m));
        if (!std::isfinite(y[i])) {
            ++result.mismatch;
            continue;
        }
        ++finite_compared;
        const double original = dot(cfg, x.data()+n*k, route.ordered[n], unsigned(i%m)).value;
        const double actual = y[i], diff = std::abs(actual-original);
        ++stats.compared;
        stats.absolute = std::max(stats.absolute, diff);
        stats.rms += diff*diff;
        stats.ref += original*original;
        stats.actual += actual*actual;
        stats.cosine += original*actual;
        if (original != 0) rel.push_back(diff/std::abs(original));
        const double error = std::abs(double(y[i]) - ref.value);
        if (error > ref.bound || (route.ordered[n] == -1 && float_bits(y[i]) != 0)) {
            ++result.mismatch;
            fail(i);
        }
        if (error > result.max_abs) {
            result.max_abs = error;
            result.worst_index = i;
        }
        if (ref.value != 0) {
            result.max_rel = std::max(result.max_rel, error / std::abs(ref.value));
        }
        if (ref.bound > 0) {
            result.max_bound_fraction = std::max(result.max_bound_fraction, error / ref.bound);
        }
        error_squared += error * error;
    }
    result.rms = finite_compared ? std::sqrt(error_squared / finite_compared) : 0;
    stats.nz = rel.size();
    if (stats.nz) {
        std::sort(rel.begin(), rel.end());
        stats.relative = rel.back();
        stats.p99 = rel[(99*stats.nz-1)/100];
    }
    if (stats.compared) stats.rms = std::sqrt(stats.rms/stats.compared);
    stats.ref = std::sqrt(stats.ref);
    stats.actual = std::sqrt(stats.actual);
    if (stats.ref && stats.actual) stats.cosine /= stats.ref*stats.actual;
    return result;
}

}
#endif
