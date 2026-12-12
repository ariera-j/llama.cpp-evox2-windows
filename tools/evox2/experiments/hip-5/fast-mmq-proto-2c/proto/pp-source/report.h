#pragma once

#include "fixture.h"
#include <filesystem>

namespace pp {
constexpr size_t census_max_modules = 512;
constexpr size_t census_max_utf16_units = 32768;
constexpr size_t census_max_json_bytes = 256 * 1024;
constexpr unsigned census_enumeration_passes = 2;

struct placement {
    size_t alignment, arena;
    std::array<size_t, 4> offsets;
};

struct op_time {
    int64_t start_utc_ms, end_utc_ms;
    double wall_ms;
};

struct module_census {
    bool captured = false;
    uint64_t qpc_freq = 0;
    uint64_t validate_qpc = 0;
    uint64_t capture_begin_qpc = 0;
    uint64_t capture_end_qpc = 0;
    uint64_t teardown_qpc = 0;
    double capture_ms = 0;
    unsigned enumeration_passes = 0;
    std::vector<std::string> modules;
};

struct measurement {
    double setup_ms = 0, generation_ms = 0, upload_ms = 0, validation_prep_ms = 0, readback_ms = 0, reference_ms = 0;
    placement storage{};
    hash64 weights, activation;
    std::vector<schedule> routes;
    std::vector<op_time> ops;
    op_time validation{};
    numeric check;
#if PP_A0_FAST_MMQ_PROTO
    quality stats;
#endif
    module_census census;
};

void validate_module_census(const module_census & census);
std::string serialize_module_census(const module_census & census, const std::string & run_id,
                                    unsigned process_index, unsigned pid, uint64_t filetime);
void write_module_census(const module_census & census, const std::filesystem::path & output,
                         const std::string & run_id, unsigned process_index, unsigned pid, uint64_t filetime);

void write_report(const plan & p, const measurement & run, const std::filesystem::path & output,
                  const std::string & run_id, unsigned process_index, unsigned pid, uint64_t filetime,
                  clock::time_point main_begin);
} // namespace pp
#if PP_A0_FAST_MMQ_PROTO
namespace pp {
void write_mmq_numeric_sidecar(const plan &, const measurement &, const std::filesystem::path &,
    const std::string &, unsigned, unsigned, uint64_t, const std::string &);
}
#endif
