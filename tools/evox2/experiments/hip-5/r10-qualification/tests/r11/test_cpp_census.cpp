#include "report.h"

#include <cassert>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;

static bool throws_error(const std::function<void()> & fn) {
    try {
        fn();
        return false;
    } catch (const std::exception &) {
        return true;
    }
}

static pp::module_census valid_census() {
    pp::module_census c;
    c.captured = true;
    c.qpc_freq = 10000000ull;
    c.validate_qpc = 1000000000001ull;
    c.capture_begin_qpc = 1000000001000ull;
    c.capture_end_qpc = 1000000002000ull;
    c.teardown_qpc = 1000000003000ull;
    c.capture_ms = 0.125;
    c.enumeration_passes = 2;
    c.modules = {
        "C:\\llama-build\\automation\\d53r11\\runtime\\evox2-pp-a0.exe",
        "C:\\llama-build\\automation\\d53r11\\runtime\\ggml.dll",
        "C:\\llama-build\\automation\\d53r11\\runtime\\ggml-base.dll",
        "C:\\llama-build\\automation\\d53r11\\runtime\\ggml-hip.dll",
        "C:\\Windows\\System32\\ucrtbase.dll",
    };
    return c;
}

int main() {
    int passed = 0;

    // 1. Valid census validates and serializes cleanly with proper backslash escaping.
    {
        auto c = valid_census();
        pp::validate_module_census(c);
        const std::string json = pp::serialize_module_census(c, "r11a-cpp-test", 1, 1024, 134411983495000001ull);
        assert(json.find("\"schema\":\"pp-a0-module-census-v1\"") != std::string::npos);
        assert(json.find("\"validate_qpc\":\"1000000000001\"") != std::string::npos);
        assert(json.find("\"teardown_qpc\":\"1000000003000\"") != std::string::npos);
        assert(json.find("\"enumeration_passes\":2") != std::string::npos);
        assert(json.find("\"module_count\":5") != std::string::npos);
        assert(json.find("C:\\\\llama-build\\\\automation\\\\d53r11\\\\runtime\\\\ggml-hip.dll") != std::string::npos);
        ++passed;
    }

    // 2. begin == end is allowed by validate < begin <= end < teardown.
    {
        auto c = valid_census();
        c.capture_end_qpc = c.capture_begin_qpc;
        pp::validate_module_census(c);
        ++passed;
    }

    // 3. Same-tick boundary validate == begin or end == teardown must be rejected.
    {
        auto c1 = valid_census();
        c1.capture_begin_qpc = c1.validate_qpc;
        assert(throws_error([&] { pp::validate_module_census(c1); }));

        auto c2 = valid_census();
        c2.teardown_qpc = c2.capture_end_qpc;
        assert(throws_error([&] { pp::validate_module_census(c2); }));

        auto c3 = valid_census();
        c3.capture_end_qpc = c3.capture_begin_qpc - 1;
        assert(throws_error([&] { pp::validate_module_census(c3); }));

        auto c4 = valid_census();
        c4.qpc_freq = 0;
        assert(throws_error([&] { pp::validate_module_census(c4); }));
        ++passed;
    }

    // 4. Module count bounds: 0 rejected, 512 accepted, 513 rejected.
    {
        auto empty = valid_census();
        empty.modules.clear();
        assert(throws_error([&] { pp::validate_module_census(empty); }));

        auto exact512 = valid_census();
        exact512.modules.clear();
        for (size_t i = 0; i < 512; ++i) {
            exact512.modules.push_back("C:\\m\\" + std::to_string(i) + ".dll");
        }
        pp::validate_module_census(exact512);
        const std::string json512 = pp::serialize_module_census(exact512, "r11a-512", 1, 1024, 134411983495000001ull);
        assert(json512.size() <= pp::census_max_json_bytes);

        auto over512 = exact512;
        over512.modules.push_back("C:\\m\\512.dll");
        assert(throws_error([&] { pp::validate_module_census(over512); }));
        ++passed;
    }

    // 5. Invalid UTF-8, control characters, empty path, and UTF-16 limit overflow rejected.
    {
        auto ctrl = valid_census();
        ctrl.modules.push_back(std::string("C:\\bad\npath.dll"));
        assert(throws_error([&] { pp::validate_module_census(ctrl); }));

        auto bad_utf8 = valid_census();
        bad_utf8.modules.push_back(std::string("C:\\bad\xED\xA0\x80.dll")); // UTF-8 encoded surrogate
        assert(throws_error([&] { pp::validate_module_census(bad_utf8); }));

        auto overlong = valid_census();
        overlong.modules.push_back(std::string("C:\\bad\xC0\xAF.dll"));
        assert(throws_error([&] { pp::validate_module_census(overlong); }));

        auto too_long = valid_census();
        too_long.modules.push_back(std::string(pp::census_max_utf16_units, 'a'));
        assert(throws_error([&] { pp::validate_module_census(too_long); }));
        ++passed;
    }

    // 6. Serialized JSON > 256 KiB rejected.
    {
        auto huge = valid_census();
        huge.modules.clear();
        std::string long_path = "C:\\" + std::string(1000, 'x') + ".dll";
        for (size_t i = 0; i < 300; ++i) {
            huge.modules.push_back(long_path);
        }
        assert(throws_error([&] {
            pp::serialize_module_census(huge, "r11a-huge", 1, 1024, 134411983495000001ull);
        }));
        ++passed;
    }

    // 7. enumeration_passes != 2 and captured == false rejected.
    {
        auto p1 = valid_census();
        p1.enumeration_passes = 1;
        assert(throws_error([&] { pp::validate_module_census(p1); }));

        auto uncap = valid_census();
        uncap.captured = false;
        assert(throws_error([&] { pp::validate_module_census(uncap); }));
        ++passed;
    }

    // 8. Exclusive write_module_census creates final file, leaves no .tmp, and rejects overwrite.
    {
        const fs::path dir = fs::temp_directory_path() / "r11a_cpp_census_test_dir";
        fs::remove_all(dir);
        fs::create_directories(dir);
        auto c = valid_census();
        pp::write_module_census(c, dir, "r11a-write", 1, 1024, 134411983495000001ull);
        assert(fs::exists(dir / "module-census.json"));
        assert(!fs::exists(dir / "module-census.json.tmp"));
        // Second write into same directory must fail (exclusive).
        assert(throws_error([&] {
            pp::write_module_census(c, dir, "r11a-write", 1, 1024, 134411983495000001ull);
        }));
        fs::remove_all(dir);
        ++passed;
    }

    // 9. Existing write_report keeps pp-a0-result-v1 schema untouched (no census fields injected).
    {
        const fs::path dir = fs::temp_directory_path() / "r11a_cpp_report_compat_dir";
        fs::remove_all(dir);
        fs::create_directories(dir);
        pp::config cfg;
        cfg.verify = true;
        cfg.distribution = "small-valid";
        cfg.tokens = 2;
        cfg.active = 32;
        cfg.pitch = 2048;
        cfg.offset = 0;
        cfg.seed = 1;
        cfg.warmup = 0;
        cfg.samples = 0;
        cfg.first_step = 0;
        pp::plan p(cfg);
        pp::measurement run;
        run.routes.push_back(pp::make_schedule(p, 0));
        run.ops.push_back({1000, 1005, 5.0});
        run.storage = {128, p.arena, {0, 27853056, 27904256, 28109056}};
        run.check.finite_checked = 2 * 10 * 2560;
        run.check.compared = 2 * 10 * 2560;
        run.census = valid_census();
        pp::write_module_census(run.census, dir, "r11a-compat", 1, 1024, 134411983495000001ull);
        pp::write_report(p, run, dir, "r11a-compat", 1, 1024, 134411983495000001ull, pp::clock::now());
        std::ifstream in(dir / "result.json");
        std::stringstream buf;
        buf << in.rdbuf();
        const std::string res = buf.str();
        assert(res.find("\"schema\":\"pp-a0-result-v1\"") != std::string::npos);
        assert(res.find("module-census") == std::string::npos);
        assert(res.find("capture_ms") == std::string::npos);
        fs::remove_all(dir);
        ++passed;
    }

    std::cout << "C++ offline census unit tests: " << passed << "/9 PASSED\n";
    return 0;
}
