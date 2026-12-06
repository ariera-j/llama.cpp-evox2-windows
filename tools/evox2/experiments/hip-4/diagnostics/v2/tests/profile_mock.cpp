#include "fast-tg-profile.hpp"

#include <algorithm>
#include <cassert>
#include <cstring>
#include <limits>
#include <string_view>

struct mock_event {
    unsigned serial = 0;
};

namespace {
int create_calls = 0, record_calls = 0, elapsed_calls = 0, destroy_calls = 0, live = 0;
int fail_create = -1, fail_record = -1, fail_elapsed = -1, fail_destroy = -1;
bool synced = false;
int invalid_elapsed = -1;
float invalid_ms = 0;
unsigned serial = 0;
int stream_tag = 0, other_stream_tag = 0;
hipStream_t stream = &stream_tag;

void reset() {
    assert(live == 0);
    create_calls = record_calls = elapsed_calls = destroy_calls = 0;
    fail_create = fail_record = fail_elapsed = fail_destroy = -1;
    synced = false;
    invalid_elapsed = -1;
    serial = 0;
}
} // namespace

hipError_t hipEventCreateWithFlags(hipEvent_t * event, unsigned flags) {
    assert(flags == hipEventDefault);
    if (++create_calls == fail_create) {
        return hipErrorOutOfMemory;
    }
    *event = new mock_event;
    ++live;
    return hipSuccess;
}

hipError_t hipEventRecord(hipEvent_t event, hipStream_t target) {
    assert(event && target == stream && !synced);
    if (++record_calls == fail_record) {
        return hipErrorInvalidValue;
    }
    event->serial = ++serial;
    return hipSuccess;
}

hipError_t hipEventElapsedTime(float * ms, hipEvent_t first, hipEvent_t last) {
    assert(synced && first->serial && first->serial <= last->serial);
    if (++elapsed_calls == fail_elapsed) {
        return hipErrorNotReady;
    }
    *ms = elapsed_calls == invalid_elapsed ? invalid_ms : float(last->serial - first->serial) * 0.01f;
    return hipSuccess;
}

hipError_t hipEventDestroy(hipEvent_t event) {
    delete event;
    --live;
    return ++destroy_calls == fail_destroy ? hipErrorInvalidValue : hipSuccess;
}

namespace {
using profile = ggml_fast_tg_profile;

void pair(profile & p, int section) {
    p.record(section, false, stream);
    p.record(section, true, stream);
}

void op(profile & p, int step = 0, bool rotate = false, bool wrong_stream = false, bool bad_cpu = false, bool missing_event = false) {
    synced = false;
    p.begin(true);
    auto & r = *p.active;
    r.u = r.expansions = r.sgemms = 10;
    r.allocs = r.reuses = r.releases = 13;
    r.request_bytes = 65664080;
    r.reuse_bytes = 68947456;
    r.pool_peak_bytes = 7015936;
    std::array<int, 10> ids{};
    for (int i = 0; i < 10; ++i) {
        ids[i] = (511 + 73*(10*(rotate ? step : 0) + i)) % 512;
    }
    std::sort(ids.begin(), ids.end());
    pair(p, profile::id_d2h);
    pair(p, profile::map_h2d);
    pair(p, profile::gather);
    for (int i = 0; i < 10; ++i) {
        r.experts[i] = {ids[i], 1, 10};
        pair(p, profile::dequant(i));
        pair(p, profile::sgemm(i));
    }
    if (!missing_event) {
        pair(p, profile::inverse);
    }
    if (bad_cpu) {
        r.group_ns = std::numeric_limits<uint64_t>::max();
    }
    synced = true;
    const auto wait_begin = fast_tg_clock::now();
    p.finish(wrong_stream ? &other_stream_tag : stream, wait_begin, fast_tg_clock::now());
}
} // namespace

int main(int argc, char ** argv) {
    if (argc > 1) {
        const std::string_view scenario = argv[1];
        const bool rotate = scenario != "emit-verify";
        if (scenario == "cold-negative" || scenario == "warm-negative") {
            invalid_elapsed = (scenario == "cold-negative" ? 0 : 5*25) + 20;
            invalid_ms = -0.000125f;
        } else if (scenario == "nan" || scenario == "inf" || scenario == "negative-inf") {
            invalid_elapsed = 4;
            invalid_ms = scenario == "nan" ? std::numeric_limits<float>::quiet_NaN()
                       : scenario == "inf" ? std::numeric_limits<float>::infinity()
                       : -std::numeric_limits<float>::infinity();
        } else if (scenario == "api-error") {
            fail_elapsed = 4;
        } else if (scenario == "destroy-error") {
            fail_destroy = 1;
        } else {
            assert(scenario == "emit" || scenario == "emit-verify" || scenario == "bad-cpu" || scenario == "unrecorded");
        }
        profile p;
        p.prepare(fast_tg_clock::now());
        for (int step = 0; !p.incomplete && step < (rotate ? 37 : 1); ++step) {
            op(p, step, rotate, false, scenario == "bad-cpu", scenario == "unrecorded");
        }
        if (invalid_elapsed >= 0) {
            assert(!p.incomplete && p.count == 37 && record_calls == 37*48 && elapsed_calls == 37*25);
        }
        p.cleanup();
        p.report();
        return 0;
    }
    for (int i : {1, 17, 48}) {
        reset();
        profile p;
        fail_create = i;
        p.prepare(fast_tg_clock::now());
        p.begin(true);
        assert(!p.active && p.incomplete && p.first_error == hipErrorOutOfMemory);
        assert(p.created == i-1 && p.destroyed == i-1 && live == 0);
        p.cleanup();
        assert(destroy_calls == i-1);
    }
    reset();
    {
        profile p;
        p.prepare(fast_tg_clock::now());
        p.begin(false);
        assert(!p.active && record_calls == 0);
        for (int i = 0; i < 37; ++i) {
            op(p, i, true);
            assert(p.results[i].structural_valid && p.results[i].cpu_timing_valid && p.results[i].gpu_timing_valid && !p.incomplete);
        }
        assert(create_calls == 48 && record_calls == 37*48 && elapsed_calls == 37*25 && p.count == 37);
        p.begin(true);
        assert(!p.active && p.incomplete);
    }
    assert(live == 0 && destroy_calls == 48);

    reset();
    {
        profile p;
        p.prepare(fast_tg_clock::now());
        fail_record = 8;
        op(p);
        assert(!p.active && p.incomplete && !p.results[0].structural_valid &&
               p.results[0].gpu[profile::dequant(0)].classify() == profile::interval::state::unrecorded);
        assert(std::strcmp(p.error_stage, "record") == 0 && p.first_error == hipErrorInvalidValue);
        p.begin(true);
        assert(!p.active);
    }
    reset();
    {
        profile p;
        p.prepare(fast_tg_clock::now());
        fail_elapsed = 4;
        op(p);
        assert(!p.results[0].structural_valid &&
               p.results[0].gpu[profile::inverse].classify() == profile::interval::state::api_error);
        assert(std::strcmp(p.error_stage, "elapsed") == 0 && p.first_error == hipErrorNotReady);
    }
    reset();
    {
        profile p;
        p.prepare(fast_tg_clock::now());
        invalid_elapsed = 25;
        invalid_ms = std::numeric_limits<float>::infinity();
        op(p);
        assert(!p.incomplete && p.results[0].structural_valid && p.results[0].cpu_timing_valid &&
               !p.results[0].gpu_timing_valid && p.results[0].span.classify() == profile::interval::state::infinity);
        op(p);
        assert(p.count == 2 && p.results[1].gpu_timing_valid);
    }
    reset();
    {
        profile p;
        p.prepare(fast_tg_clock::now());
        op(p, 0, false, true);
        assert(p.incomplete && elapsed_calls == 0);
    }
    reset();
    {
        profile p;
        p.prepare(fast_tg_clock::now());
        p.begin(true);
        p.begin(true);
        assert(p.incomplete && record_calls == 0);
        fail_destroy = 1;
        p.cleanup();
        assert(destroy_calls == 48 && live == 0 && p.destroy_errors == 1 && p.destroyed == 47);
        assert(std::strcmp(p.error_stage, "destroy") == 0);
    }
    std::puts("PASS mock: gates, 37x48 records, 37x25 elapsed reads, partial failure cleanup and missing values");
}
