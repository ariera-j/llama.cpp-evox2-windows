#include "report.h"

#include <algorithm>
#include <fstream>
#include <iomanip>

namespace pp {
namespace fs = std::filesystem;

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
