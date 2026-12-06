#pragma once

#include "fixture.h"
#include <filesystem>

namespace pp {
struct placement {
    size_t alignment, arena;
    std::array<size_t, 4> offsets;
};

struct op_time {
    int64_t start_utc_ms, end_utc_ms;
    double wall_ms;
};

struct measurement {
    double setup_ms = 0, generation_ms = 0, upload_ms = 0, validation_prep_ms = 0, readback_ms = 0, reference_ms = 0;
    placement storage{};
    hash64 weights, activation;
    std::vector<schedule> routes;
    std::vector<op_time> ops;
    op_time validation{};
    numeric check;
};

void write_report(const plan & p, const measurement & run, const std::filesystem::path & output,
                  const std::string & run_id, unsigned process_index, unsigned pid, uint64_t filetime,
                  clock::time_point main_begin);
} // namespace pp
