#include "fixture.h"
#include "report.h"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <limits>
#include <set>
#include <stdexcept>
#include <string_view>

using namespace pp;

template<class Function>
void negative(Function run, std::string_view reason) {
    try {
        run();
    } catch (const std::runtime_error & error) {
        require(std::string_view(error.what()).find(reason) != std::string_view::npos, "wrong rejection reason");
        return;
    }
    throw std::runtime_error("bad input accepted");
}

void layout_negatives() {
    const pp::plan p(config{});
    require(p.w.span() == 445644800 && p.ids.span() == 2095144 && p.weight_alloc == 445645004,
            "unexpected principal layout");
    negative([] { add(UINT64_MAX, 1); }, "addition overflow");
    negative([] { mul(UINT64_MAX, 2); }, "multiplication overflow");
    negative([] { contiguous(101, {639, 2560, 512, 1}); }, "block shape");
    negative([] { contiguous(0, {640, 0, 1, 1}); }, "stride or shape");
    negative([] { contiguous(0, {UINT64_MAX, 1, 1, 1}); }, "multiplication overflow");
    auto id = p.ids;
    id.nb[1] = 36;
    negative([&] { check_view(id, p.id_root); }, "stride or shape");
    id = p.ids;
    id.nb[1] = UINT64_MAX;
    negative([&] { check_view(id, p.id_root); }, "multiplication overflow");
    id = p.ids;
    id.offset = 2;
    negative([&] { check_view(id, p.id_root); }, "root or alignment");
    id.offset = 2048;
    negative([&] { check_view(id, p.id_root); }, "exceeds root");
    id.offset = UINT64_MAX - 3;
    negative([&] { check_view(id, p.id_root); }, "addition overflow");
    auto root = p.id_root;
    root.offset = 4;
    negative([&] { check_view(p.ids, root); }, "root or alignment");
    negative([] { check_ids({0, 32}, 32, 2); }, "out of range");
    negative([] { check_ids({0, -2}, 32, 2); }, "out of range");
    negative([] { check_ids({0, -1}, 32, 3); }, "incorrect ID count");
    config bad;
    bad.device_budget = p.device_required - 1;
    negative([&] { pp::plan reject(bad); }, "device design budget");
    bad.device_budget = p.device_required;
    bad.host_budget = p.host_required - 1;
    negative([&] { pp::plan reject(bad); }, "host design budget");
    bad.host_budget = p.host_required;
    pp::plan accepted(bad);
    require(accepted.device_required == bad.device_budget && accepted.host_required == bad.host_budget,
            "budget equality");
    std::cout << "PASS span, stride, offset, root, overflow, ID, and exact budget boundaries\n";
}

int64_t integer_weight(unsigned scale, unsigned code) {
    const int magnitude[] = {0, 1, 2, 3, 4, 6, 8, 10};
    int64_t scale_units = scale < 8 ? scale : scale > 126 ? 0 : (8 + scale % 8) << (scale / 8 - 1);
    return (code >= 8 ? -1 : 1) * scale_units * magnitude[code % 8];
}

void evaluate_small(const config & c) {
    const pp::plan p(c);
    const auto route = make_schedule(p, 0);
    const auto x = make_activation(c);
    std::vector<float> y(route.ordered.size() * m, 0.0f);
    std::set<unsigned> scales, low_codes, high_codes;
    packed_row bytes;
    for (size_t n = 0; n < route.ordered.size(); ++n) {
        if (route.ordered[n] == -1) {
            continue;
        }
        for (unsigned r = 0; r < m; ++r) {
            pack_row(c, unsigned(route.ordered[n]), r, bytes.data());
            int64_t sum = 0, sum_abs = 0;
            for (unsigned b = 0; b < k / 32; ++b) {
                const auto * packed = bytes.data() + b * block_bytes;
                const auto scale = packed[16];
                if (r == 0) {
                    scales.insert(scale);
                }
                for (unsigned pair = 0; pair < 16; ++pair) {
                    const unsigned lo = packed[pair] % 16, hi = packed[pair] / 16;
                    if (r == 0) {
                        low_codes.insert(lo);
                        high_codes.insert(hi);
                    }
                    const size_t i = n * k + b * 32 + pair;
                    const int64_t a = integer_weight(scale, lo) * int(x[i] * 64);
                    const int64_t b_term = integer_weight(scale, hi) * int(x[i + 16] * 64);
                    sum += a + b_term;
                    sum_abs += std::abs(a) + std::abs(b_term);
                }
            }
            const auto ref = dot(c, x.data() + n * k, route.ordered[n], r);
            constexpr double u = 0x1p-24;
            const double expected = std::ldexp(double(sum), -16);
            const double bound = 1e-7 + (1280 * u / (1 - 1280 * u)) * std::ldexp(double(sum_abs), -16);
            require(ref.value == expected && ref.bound == bound, "FP64 reference differs from integer oracle");
            y[n * m + r] = float(expected);
        }
    }
    if (route.valid) {
        require(scales.size() == 16 && low_codes.size() == 16 && high_codes.size() == 16, "codec fixture coverage");
        require(std::signbit(decode_value(0, 9)) && !std::signbit(decode_value(0, 8)) &&
                !std::signbit(decode_value(126, 0)), "FAST signed zero contract");
        const auto negative_zero = std::count_if(x.begin(), x.end(), [](float v) { return float_bits(v) == 0x80000000; });
        require(negative_zero > 0, "activation fixture lacks negative zero");
    }
    const auto checked = compare(c, route, x, y);
    require(checked.passed() && checked.compared == y.size() && checked.finite_checked == y.size() &&
            checked.sentinel_checked == y.size() - route.valid * m, "all-output numeric check failed");
    auto skipped = std::find(route.ordered.begin(), route.ordered.end(), -1);
    if (skipped != route.ordered.end()) {
        const size_t i = (skipped - route.ordered.begin()) * m + 2559;
        y[i] = -0.0f;
        const auto invalid = compare(c, route, x, y);
        require(!invalid.passed() && invalid.sentinel_mismatch == 1 && invalid.first_mismatch == i,
                "negative zero sentinel or position did not fail");
        y[i] = 0.0f;
    }
    if (c.distribution == "small-edges") {
        require(route.ordered[0] == route.ordered[1] && !std::equal(x.begin(), x.begin() + k, x.begin() + k),
                "duplicate slot activation incorrectly broadcast");
        std::swap_ranges(y.begin(), y.begin() + m, y.begin() + m);
        const auto invalid = compare(c, route, x, y);
        require(!invalid.passed() && invalid.first_mismatch < m && invalid.mismatch > 0,
                "same-expert slot swap did not fail");
    }
    y.back() = std::numeric_limits<float>::infinity();
    require(compare(c, route, x, y).nonfinite == 1, "nonfinite output did not fail");
    std::cout << "PASS " << c.distribution << " T=" << c.tokens << " pitch=" << c.pitch << " offset=" << c.offset
              << " elements=" << checked.compared << " sentinel_elements=" << checked.sentinel_checked
              << " output_hash=" << checked.output_hash.hex() << '\n';
}

void coverage(const char * distribution, unsigned tokens) {
    config c;
    c.distribution = distribution;
    c.tokens = tokens;
    const auto route = make_schedule(pp::plan(c), 25);
    const auto indices = comparison_indices(c, route);
    std::set<int> left, right, interior;
    std::set<size_t> tail;
    for (const auto pos : indices) {
        const size_t n = pos / m, row = pos % m;
        const int expert = route.ordered[n];
        if (row == 0) {
            left.insert(expert);
        } else if (row == m - 1) {
            right.insert(expert);
        } else {
            interior.insert(expert);
        }
        if (n / slots == tokens - 1) {
            tail.insert(pos);
        }
    }
    require(left.size() == route.used && right == left && interior == left && tail.size() >= 2 * slots,
            "principal sample misses expert, row, or tail coverage");
    std::cout << "PASS " << distribution << " T=" << tokens << " sampled=" << indices.size() << '\n';
}

void report_control(const std::filesystem::path & output, bool verify) {
    const auto begin = pp::clock::now();
    config c;
    if (verify) {
        c.verify = true;
        c.distribution = "small-edges";
        c.tokens = 16;
        c.active = 32;
        c.pitch = 40;
        c.offset = 40;
        c.warmup = c.samples = 0;
    }
    const pp::plan p(c);
    measurement run;
    run.storage = {128, p.arena, {}};
    const uint64_t sizes[] = {p.weight_alloc, p.x.span(), p.y.span(), p.id_root.span()};
    for (size_t i = 1; i < std::size(sizes); ++i) {
        run.storage.offsets[i] = run.storage.offsets[i - 1] + (sizes[i - 1] + 127) / 128 * 128;
    }
    for (unsigned i = 0; i < c.ops(); ++i) {
        run.routes.push_back(make_schedule(p, i));
        run.ops.push_back({1870000000000 + 10 * i, 1870000000003 + 10 * i, 2.5});
    }
    run.check.finite_checked = p.y.span() / sizeof(float);
    run.check.sentinel_checked = (run.routes.back().ordered.size() - run.routes.back().valid) * m;
    run.check.compared = comparison_indices(c, run.routes.back()).size();
    require(std::filesystem::create_directory(output), "test output already exists");
    write_report(p, run, output, output.filename().string(), 1, 123, 134000000000000000ull, begin);
}

int main(int argc, char ** argv) {
    try {
        if (argc == 3) {
            require(std::string_view(argv[1]) == "verify" || std::string_view(argv[1]) == "timing", "test mode");
            report_control(argv[2], std::string_view(argv[1]) == "verify");
            return 0;
        }
        require(argc == 1, "unexpected test args");
        layout_negatives();
        config c;
        c.distribution = "small-valid";
        c.tokens = 2;
        c.active = 32;
        c.verify = true;
        c.warmup = c.samples = 0;
        evaluate_small(c);
        c.distribution = "small-edges";
        c.offset = 4;
        evaluate_small(c);
        c.pitch = 40;
        c.offset = 0;
        evaluate_small(c);
        c.tokens = 16;
        c.offset = 40;
        evaluate_small(c);
        c.pitch = 2048;
        c.offset = 4;
        evaluate_small(c);
        c.distribution = "small-sentinel";
        c.tokens = 2;
        c.offset = 0;
        evaluate_small(c);
        coverage("balanced-fixed", 1024);
        coverage("balanced-rotate", 1024);
        coverage("hot8", 1024);
        coverage("balanced-fixed", 349);
        coverage("balanced-fixed", 885);
        return 0;
    } catch (const std::exception & error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
