#include "fixture.h"
#ifdef PP_A0_WINDOWS_GPU
#include "gpu.h"
#endif

#include <charconv>
#include <iomanip>
#include <iostream>
#include <locale>
#include <string_view>

namespace pp {

uint64_t parse_uint(std::string_view text) {
    uint64_t value = 0;
    const auto parsed = std::from_chars(text.data(), text.data() + text.size(), value);
    require(parsed.ec == std::errc{} && parsed.ptr == text.data() + text.size(), "invalid unsigned integer");
    return value;
}

unsigned parse_unsigned(std::string_view arg) {
    const auto value = parse_uint(arg);
    require(value <= UINT32_MAX, "integer exceeds uint32");
    return unsigned(value);
}

config parse_config(char ** args) {
    config c;
    const std::string_view mode = args[0];
    require(mode == "verify" || mode == "timing", "invalid mode");
    c.verify = mode == "verify";
    c.distribution = args[1];
    c.tokens = parse_unsigned(args[2]);
    c.active = parse_unsigned(args[3]);
    c.pitch = parse_unsigned(args[4]);
    c.offset = parse_unsigned(args[5]);
    c.seed = parse_unsigned(args[6]);
    c.warmup = parse_unsigned(args[7]);
    c.samples = parse_unsigned(args[8]);
    c.first_step = parse_unsigned(args[9]);
    c.device_budget = parse_uint(args[10]);
    c.host_budget = parse_uint(args[11]);
    return c;
}

#ifndef PP_A0_WINDOWS_GPU
void write_codec() {
    std::cout << "scale,code,f32bits\n";
    for (unsigned scale = 0; scale < 256; ++scale) {
        for (unsigned code = 0; code < 16; ++code) {
            std::cout << scale << ',' << code << ',' << float_bits(decode_value(uint8_t(scale), code)) << '\n';
        }
    }
}

void write_fingerprints(const plan & p) {
    hash64 weights, activation;
    std::vector<uint8_t> chunk(expert_bytes);
    for (unsigned e = 0; e < p.cfg.experts(); ++e) {
        fill_expert(p.cfg, e, chunk);
        weights.bytes(chunk.data(), chunk.size());
    }
    for (const float value : make_activation(p.cfg)) {
        activation.word(float_bits(value));
    }
    std::cout << "{\"weights_hash\":\"" << weights.hex() << "\",\"activation_hash\":\""
              << activation.hex() << "\"}\n";
}

void write_reference(const plan & p) {
    const auto route = make_schedule(p, p.cfg.first_step);
    const auto activation = make_activation(p.cfg);
    std::cout << "token,slot,expert,row,value,bound\n" << std::setprecision(17);
    for (const auto i : comparison_indices(p.cfg, route)) {
        const size_t n = i / m;
        const auto result = dot(p.cfg, activation.data() + n * k, route.ordered[n], unsigned(i % m));
        std::cout << n / slots << ',' << n % slots << ',' << route.ordered[n] << ',' << i % m << ','
                  << result.value << ',' << result.bound << '\n';
    }
}
#endif

} // namespace pp

int main(int argc, char ** argv) {
#ifdef PP_A0_WINDOWS_GPU
    const auto begin = pp::clock::now();
#endif
    std::locale::global(std::locale::classic());
    const std::string_view command = argc > 1 ? argv[1] : "";
    try {
        if (argc == 2 && command == "--help") {
            std::cout << "pp-a0 plan|reference|fingerprints MODE DISTRIBUTION T U PITCH OFFSET SEED WARMUP SAMPLES FIRST_STEP "
                         "DEVICE_BUDGET HOST_BUDGET\n"
                         "pp-a0 run MODE DISTRIBUTION T U PITCH OFFSET SEED WARMUP SAMPLES FIRST_STEP "
                         "DEVICE_BUDGET HOST_BUDGET RUN_ID PROCESS_INDEX ABS_DLL ABS_NEW_OUTPUT\n";
            return 0;
        }
#ifndef PP_A0_WINDOWS_GPU
        if (argc == 2 && command == "codec") {
            pp::write_codec();
            return 0;
        }
#endif
        pp::require((argc == 14 && (command == "plan" || command == "reference" || command == "fingerprints")) ||
                    (argc == 18 && command == "run"), "invalid arguments; see --help");
        const pp::plan p(pp::parse_config(argv + 2));
        if (command == "plan") {
            std::cout << "{\"plan\":";
            pp::write_plan(std::cout, p);
            std::cout << ",\"schedules\":[";
            for (unsigned i = 0; i < p.cfg.ops(); ++i) {
                if (i != 0) {
                    std::cout << ',';
                }
                pp::write_schedule(std::cout, pp::make_schedule(p, p.cfg.first_step + i));
            }
            std::cout << "]}\n";
            pp::require(bool(std::cout), "write plan failed");
            return 0;
        }
#ifdef PP_A0_WINDOWS_GPU
        pp::require(command == "run", "reference is CPU build only");
        const std::string_view run_id = argv[14];
        pp::require(!run_id.empty() && run_id.size() <= 80 &&
            run_id.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") ==
                std::string_view::npos, "invalid run ID");
        const uint64_t index = pp::parse_uint(argv[15]);
        pp::require(index >= 1 && index <= UINT32_MAX, "invalid process index");
        for (const auto arg : {std::string_view(argv[16]), std::string_view(argv[17])}) {
            for (const unsigned char byte : arg) {
                pp::require(byte >= 32 && byte < 127, "worker paths must be printable ASCII");
            }
        }
        return pp::run_gpu(p, std::filesystem::path(argv[16]), std::filesystem::path(argv[17]),
                           std::string(run_id), unsigned(index), begin) ? 0 : 1;
#else
        pp::require(command == "reference" || command == "fingerprints", "GPU run is unavailable in CPU build");
        if (command == "reference") {
            pp::write_reference(p);
        } else {
            pp::write_fingerprints(p);
        }
        pp::require(bool(std::cout), "write CPU output failed");
        return 0;
#endif
    } catch (const std::exception & error) {
        std::cerr << "PP-A0 FAIL " << error.what() << '\n';
        return 1;
    }
}
