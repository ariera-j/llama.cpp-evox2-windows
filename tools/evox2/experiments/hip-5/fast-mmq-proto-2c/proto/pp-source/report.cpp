#include "report.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <string_view>

namespace pp {
namespace fs = std::filesystem;

static size_t validate_utf8_and_count_utf16(std::string_view text) {
    require(!text.empty(), "empty module path");
    size_t utf16_units = 0;
    size_t i = 0;
    while (i < text.size()) {
        const unsigned char c0 = static_cast<unsigned char>(text[i]);
        uint32_t cp = 0;
        size_t width = 0;
        if (c0 < 0x80) {
            require(c0 >= 0x20 && c0 != 0x7f, "control character in module path");
            cp = c0;
            width = 1;
        } else if ((c0 & 0xe0) == 0xc0) {
            width = 2;
            require(i + width <= text.size(), "truncated UTF-8 in module path");
            const unsigned char c1 = static_cast<unsigned char>(text[i + 1]);
            require((c1 & 0xc0) == 0x80, "invalid UTF-8 continuation byte");
            cp = ((uint32_t(c0 & 0x1f) << 6) | uint32_t(c1 & 0x3f));
            require(cp >= 0x80, "overlong UTF-8 in module path");
        } else if ((c0 & 0xf0) == 0xe0) {
            width = 3;
            require(i + width <= text.size(), "truncated UTF-8 in module path");
            const unsigned char c1 = static_cast<unsigned char>(text[i + 1]);
            const unsigned char c2 = static_cast<unsigned char>(text[i + 2]);
            require((c1 & 0xc0) == 0x80 && (c2 & 0xc0) == 0x80, "invalid UTF-8 continuation byte");
            cp = ((uint32_t(c0 & 0x0f) << 12) | (uint32_t(c1 & 0x3f) << 6) | uint32_t(c2 & 0x3f));
            require(cp >= 0x800 && !(cp >= 0xd800 && cp <= 0xdfff), "overlong or surrogate UTF-8 in module path");
        } else if ((c0 & 0xf8) == 0xf0) {
            width = 4;
            require(i + width <= text.size(), "truncated UTF-8 in module path");
            const unsigned char c1 = static_cast<unsigned char>(text[i + 1]);
            const unsigned char c2 = static_cast<unsigned char>(text[i + 2]);
            const unsigned char c3 = static_cast<unsigned char>(text[i + 3]);
            require((c1 & 0xc0) == 0x80 && (c2 & 0xc0) == 0x80 && (c3 & 0xc0) == 0x80,
                    "invalid UTF-8 continuation byte");
            cp = ((uint32_t(c0 & 0x07) << 18) | (uint32_t(c1 & 0x3f) << 12) |
                  (uint32_t(c2 & 0x3f) << 6) | uint32_t(c3 & 0x3f));
            require(cp >= 0x10000 && cp <= 0x10ffff, "invalid UTF-8 code point");
        } else {
            require(false, "invalid UTF-8 lead byte");
        }
        utf16_units += (cp > 0xffff) ? 2 : 1;
        require(utf16_units < census_max_utf16_units, "module path exceeds UTF-16 limit");
        i += width;
    }
    return utf16_units;
}

static void write_json_string(std::ostream & out, std::string_view text) {
    out << '"';
    for (const char ch : text) {
        if (ch == '"' || ch == '\\') {
            out << '\\' << ch;
        } else {
            out << ch;
        }
    }
    out << '"';
}

void validate_module_census(const module_census & census) {
    require(census.captured, "module census not captured");
    require(census.qpc_freq > 0, "invalid QPC frequency");
    require(census.validate_qpc > 0 && census.validate_qpc < census.capture_begin_qpc &&
            census.capture_begin_qpc <= census.capture_end_qpc &&
            census.capture_end_qpc < census.teardown_qpc, "invalid module census QPC order");
    require(census.capture_ms >= 0.0 && std::isfinite(census.capture_ms), "invalid module census capture_ms");
    require(census.enumeration_passes == census_enumeration_passes, "invalid module census enumeration passes");
    require(!census.modules.empty() && census.modules.size() <= census_max_modules,
            "module census count out of bounds");
    for (const auto & path : census.modules) {
        validate_utf8_and_count_utf16(path);
    }
}

std::string serialize_module_census(const module_census & census, const std::string & run_id,
                                    unsigned process_index, unsigned pid, uint64_t filetime) {
    validate_module_census(census);
    require(!run_id.empty() && run_id.size() <= 80 &&
            run_id.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") ==
                std::string::npos, "invalid census run_id");
    require(process_index >= 1 && pid >= 1 && filetime > 0, "invalid census worker identity");
    std::ostringstream out;
    out << std::setprecision(17)
        << "{\"schema\":\"pp-a0-module-census-v1\",\"run_id\":\"" << run_id
        << "\",\"process_index\":" << process_index
        << ",\"pid\":" << pid
        << ",\"creation_filetime\":\"" << filetime
        << "\",\"qpc_frequency_hz\":\"" << census.qpc_freq
        << "\",\"validate_qpc\":\"" << census.validate_qpc
        << "\",\"capture_begin_qpc\":\"" << census.capture_begin_qpc
        << "\",\"capture_end_qpc\":\"" << census.capture_end_qpc
        << "\",\"teardown_qpc\":\"" << census.teardown_qpc
        << "\",\"capture_ms\":" << census.capture_ms
        << ",\"enumeration_passes\":" << census.enumeration_passes
        << ",\"module_count\":" << census.modules.size()
        << ",\"modules\":[";
    for (size_t i = 0; i < census.modules.size(); ++i) {
        if (i != 0) {
            out << ',';
        }
        write_json_string(out, census.modules[i]);
    }
    out << "]}\n";
    const std::string payload = out.str();
    require(payload.size() <= census_max_json_bytes, "module census JSON exceeds 256 KiB limit");
    return payload;
}

void write_module_census(const module_census & census, const fs::path & output,
                         const std::string & run_id, unsigned process_index, unsigned pid, uint64_t filetime) {
    const std::string payload = serialize_module_census(census, run_id, process_index, pid, filetime);
    const fs::path tmp = output / "module-census.json.tmp";
    const fs::path target = output / "module-census.json";
    require(!fs::exists(tmp) && !fs::exists(target), "module census file already exists");
    {
        std::ofstream out(tmp, std::ios::binary);
        out.exceptions(std::ios::failbit | std::ios::badbit);
        out.write(payload.data(), std::streamsize(payload.size()));
        out.flush();
        out.close();
    }
    fs::rename(tmp, target);
}

static void write_position(std::ostream & out, const schedule & route, size_t index) {
    const auto n = index / m;
    out << "{\"token\":" << n / slots << ",\"slot\":" << n % slots << ",\"row\":" << index % m
        << ",\"expert\":" << route.ordered[n] << '}';
}

static void write_numeric(std::ostream & out, const numeric & n, const schedule & route) {
    out << "{\"step\":" << route.step << ",\"finite_checked\":" << n.finite_checked << ",\"nonfinite\":" << n.nonfinite
        << ",\"sentinel_checked\":" << n.sentinel_checked << ",\"sentinel_mismatch\":" << n.sentinel_mismatch
        << ",\"compared\":" << n.compared << ",\"mismatch\":" << n.mismatch
        << ",\"max_abs\":" << n.max_abs << ",\"max_rel_nonzero_ref\":" << n.max_rel << ",\"rms\":" << n.rms
        << ",\"max_bound_fraction\":" << n.max_bound_fraction << ",\"output_hash\":\"" << n.output_hash.hex()
        << "\",\"worst_abs_position\":";
    write_position(out, route, n.worst_index);
    out << ",\"first_mismatch\":";
    if (n.has_mismatch) {
        write_position(out, route, n.first_mismatch);
    } else {
        out << "null";
    }
    out << '}';
}

static void write_steady(std::ostream & out, const plan & p, const measurement & run) {
    if (p.cfg.verify) {
        out << "null";
        return;
    }
    std::vector<double> values;
    for (size_t i = 1 + p.cfg.warmup; i < run.ops.size(); ++i) {
        values.push_back(run.ops[i].wall_ms);
    }
    std::sort(values.begin(), values.end());
    const size_t mid = values.size() / 2;
    const double median = values.size() % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2;
    out << "{\"n\":" << values.size() << ",\"median_ms\":" << median << ",\"min_ms\":" << values.front()
        << ",\"max_ms\":" << values.back() << '}';
}

void write_report(const plan & p, const measurement & run, const fs::path & output,
                  const std::string & run_id, unsigned process_index, unsigned pid, uint64_t filetime,
                  clock::time_point main_begin) {
    require(run.ops.size() == p.cfg.ops() && run.routes.size() == run.ops.size(), "report op count mismatch");
    const auto file_begin = clock::now();
    {
        std::ofstream out(output / "schedules.json", std::ios::binary);
        out.exceptions(std::ios::failbit | std::ios::badbit);
        out << "{\"schema\":\"pp-a0-schedules-v1\",\"run_id\":\"" << run_id << "\",\"schedules\":[";
        for (size_t i = 0; i < run.routes.size(); ++i) {
            if (i != 0) {
                out << ',';
            }
            write_schedule(out, run.routes[i]);
        }
        out << "]}\n";
        out.close();
    }
    {
        std::ofstream out(output / "ops.csv", std::ios::binary);
        out.exceptions(std::ios::failbit | std::ios::badbit);
        out << "run_id,process_index,op_index,phase,step,wall_ms,start_utc_ms,end_utc_ms,valid,used,ids_hash,storage_hash\n"
            << std::setprecision(17);
        for (unsigned i = 0; i < run.ops.size(); ++i) {
            const auto & op = run.ops[i];
            const auto & route = run.routes[i];
            out << run_id << ',' << process_index << ',' << i << ',' << phase(p.cfg, i) << ',' << route.step
                << ',' << op.wall_ms << ',' << op.start_utc_ms << ',' << op.end_utc_ms << ',' << route.valid
                << ',' << route.used << ',' << route.ids_hash.hex() << ',' << route.storage_hash.hex() << '\n';
        }
        out.close();
    }
    const auto files_ms = ms(file_begin);
    {
        std::ofstream out(output / "result.json.tmp", std::ios::binary);
        out.exceptions(std::ios::failbit | std::ios::badbit);
        out << std::setprecision(17)
            << "{\"schema\":\"pp-a0-result-v1\",\"status\":\"" << (run.check.passed() ? "PASS" : "FAIL")
            << "\",\"run_id\":\"" << run_id << "\",\"process_index\":" << process_index << ",\"pid\":" << pid
            << ",\"creation_filetime\":\"" << filetime << "\",\"plan\":";
        write_plan(out, p);
        out << ",\"placement\":{\"device\":\"ROCm0\",\"buffer\":\"ROCm0\",\"alignment\":" << run.storage.alignment
            << ",\"arena\":" << run.storage.arena << ",\"offsets\":[";
        const auto & offsets = run.storage.offsets;
        out << offsets[0] << ',' << offsets[1] << ',' << offsets[2] << ',' << offsets[3] << "]}"
            << ",\"weights_hash\":\"" << run.weights.hex() << "\",\"activation_hash\":\"" << run.activation.hex()
            << "\",\"timing\":{\"backend_setup_ms\":" << run.setup_ms << ",\"fixture_generation_ms\":" << run.generation_ms
            << ",\"fixture_upload_ms\":" << run.upload_ms << ",\"validation_prep_ms\":" << run.validation_prep_ms
            << ",\"readback_ms\":" << run.readback_ms << ",\"cpu_reference_ms\":" << run.reference_ms
            << ",\"files_ms\":" << files_ms << ",\"main_to_summary_ms\":" << ms(main_begin)
            << ",\"validation_replay_ms\":";
        if (p.cfg.verify) {
            out << "null";
        } else {
            out << run.validation.wall_ms;
        }
        out << "},\"steady\":";
        write_steady(out, p, run);
        out << ",\"numeric\":";
        write_numeric(out, run.check, run.routes.back());
        out << "}\n";
        out.close();
    }
    fs::rename(output / "result.json.tmp", output / "result.json");
}

} // namespace pp

#if PP_A0_FAST_MMQ_PROTO
namespace pp {
void write_mmq_numeric_sidecar(const plan & p, const measurement & run, const fs::path & dir,
    const std::string & id, unsigned index, unsigned pid, uint64_t time, const std::string & sha) {
    const auto & n = run.check;
    const auto & s = run.stats;
    const auto & c = p.cfg;
    for (double v : {n.max_abs,n.max_rel,n.max_bound_fraction,n.rms,s.absolute,s.relative,s.p99,
                     s.rms,s.cosine,s.ref,s.actual}) require(std::isfinite(v), "nonfinite MMQ metric");
    const auto tmp = dir/"mmq-numeric.json.tmp";
    std::ofstream o(tmp, std::ios::binary);
    o.exceptions(std::ios::badbit | std::ios::failbit);
    o << std::setprecision(17) << std::boolalpha
      << R"({"schema":"pp-a0-mmq-numeric-v1","numeric_contract":"stage1-q8_1-proto-only")"
      << R"(,"quality_gate_status":"not_evaluated_proto_only","run_id":")" << id
      << R"(","process_index":)" << index << R"(,"pid":)" << pid
      << R"(,"creation_filetime":")" << time << R"(","exe_sha256":")" << sha
      << R"(","weights_hash":")" << run.weights.hex() << R"(","activation_hash":")" << run.activation.hex()
      << R"(","output_hash":")" << n.output_hash.hex()
      << R"(","fixture":{"distribution":")" << c.distribution << R"(","tokens":)" << c.tokens
      << R"(,"active":)" << c.active << R"(,"pitch":)" << c.pitch << R"(,"offset":)" << c.offset
      << R"(,"seed":)" << c.seed << R"(,"mode":")" << (c.verify?"verify":"timing")
      << R"(","step":)" << run.routes.back().step
      << R"(},"stage1_q8_1":{"compared":)" << n.compared << R"(,"mismatch":)" << n.mismatch
      << R"(,"nonfinite":)" << n.nonfinite << R"(,"sentinel_mismatch":)" << n.sentinel_mismatch
      << R"(,"max_abs":)" << n.max_abs << R"(,"max_bound_fraction":)" << n.max_bound_fraction
      << R"(,"rms":)" << n.rms << R"(,"passed":)" << n.passed()
      << R"(},"stage2_f32_ref":{"compared":)" << s.compared << R"(,"nonzero_ref_count":)" << s.nz
      << R"(,"max_abs":)" << s.absolute << R"(,"max_rel_nonzero_ref":)" << s.relative
      << R"(,"p99_rel_nonzero_ref":)";
    if (s.nz) o << s.p99; else o << "null";
    o << R"(,"rms":)" << s.rms << R"(,"cosine_similarity":)";
    if (s.ref && s.actual) o << s.cosine; else o << "null";
    o << R"(,"ref_norm_l2":)" << s.ref << R"(,"actual_norm_l2":)" << s.actual << "}}\n";
    o.close();
    fs::rename(tmp, dir/"mmq-numeric.json");
}
}
#endif
