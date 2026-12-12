#pragma once

#include "fixture.h"
#include <filesystem>

namespace pp {
bool run_gpu(const plan & p, const std::filesystem::path & dll, const std::filesystem::path & output,
             const std::string & run_id, unsigned process_index, clock::time_point main_begin);
}
