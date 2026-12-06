"""Generate HIP-5A logical cost tables. No GPU or model files are used."""
import argparse
import csv
from pathlib import Path

# GGML order. The 50 type-101 entries in the pinned tensor-targets.csv
# are checked separately against these three shapes and their multiplicities.
K, M, EXPERTS, SLOTS, LAYERS = 640, 2560, 512, 10, 48
HC_SHAPES = ((10240, 320), (320, 10240))
TOKEN_COUNTS = (349, 373, 512, 885, 1024, 2048)


def packed_bytes(k, m):
    return k // 32 * 17 * m


def balance(slots, experts):
    q, r = divmod(slots, experts)
    return [q + (i < r) for i in range(experts)]


def distributions(tokens):
    slots = SLOTS * tokens
    return {
        "fixed10": [tokens] * SLOTS,
        "balanced128": balance(slots, 128),
        "balanced512": balance(slots, EXPERTS),
        "hot8_balanced_rest": [tokens] * 8 + balance(2 * tokens, EXPERTS - 8),
        "singletons": [tokens] * 8
        + balance(2 * tokens - (EXPERTS - 10), 2)
        + [1] * (EXPERTS - 10),
    }


def expert_cost(k, m, experts_used, columns):
    return {
        "packed_read_B": packed_bytes(k, m) * experts_used,
        "expanded_f32_write_B": 4 * k * m * experts_used,
        "sgemm_a_read_min_B": 4 * k * m * experts_used,
        "sgemm_b_read_min_B": 4 * k * columns,
        "sgemm_c_write_B": 4 * m * columns,
        "gather_x_read_write_B": 0,
        "scatter_y_read_write_B": 0,
        "device_map_read_B": 0,
        "id_d2h_pitched_B": 0,
        "id_d2h_compact_B": 0,
        "map_h2d_B": 0,
        "gemm_flop": 2 * k * m * columns,
        "group_comparisons": 0,
        "dequant_kernels": experts_used,
        "gather_scatter_kernels": 0,
        "sgemm_api_calls": experts_used,
        "explicit_stream_syncs": 0,
        "peak_device_scratch_requested_B": 4 * k * m if experts_used else 0,
        "peak_host_vectors_requested_pitched_B": 0,
        "peak_host_vectors_requested_compact_B": 0,
    }


def routed_cost(tokens, counts):
    slots = tokens * SLOTS
    assert sum(counts) == slots and all(0 < n <= tokens for n in counts)
    result = expert_cost(K, M, len(counts), slots)
    id_pitched = (tokens - 1) * EXPERTS * 4 + SLOTS * 4
    id_compact = SLOTS * 4 * tokens
    result.update(
        gather_x_read_write_B=8 * K * slots,
        scatter_y_read_write_B=8 * M * slots,
        device_map_read_B=8 * slots,
        id_d2h_pitched_B=id_pitched,
        id_d2h_compact_B=id_compact,
        map_h2d_B=8 * slots,
        group_comparisons=EXPERTS * slots,
        gather_scatter_kernels=2,
        explicit_stream_syncs=2,
        peak_device_scratch_requested_B=4 * K * M + (4 * (K + M) + 8) * slots,
        peak_host_vectors_requested_pitched_B=id_pitched + 12 * slots + 4 * EXPERTS,
        peak_host_vectors_requested_compact_B=id_compact + 12 * slots + 4 * EXPERTS,
    )
    return result


def sum_ops(*groups):
    result = {}
    for key in groups[0][1]:
        if key.startswith("peak_"):
            result[key] = max(op[key] for count, op in groups if count)
        else:
            result[key] = sum(count * op[key] for count, op in groups)
    return result


def traffic(cost):
    device_keys = (
        "packed_read_B", "expanded_f32_write_B", "sgemm_a_read_min_B",
        "sgemm_b_read_min_B", "sgemm_c_write_B", "gather_x_read_write_B",
        "scatter_y_read_write_B", "device_map_read_B",
    )
    return {
        "logical_device_payload_B": sum(cost[key] for key in device_keys),
        "f32_weight_round_trip_B": cost["expanded_f32_write_B"] + cost["sgemm_a_read_min_B"],
        "visible_non_blas_kernels": cost["dequant_kernels"] + cost["gather_scatter_kernels"],
    }


def rows():
    for columns in (1, 4, 10, 20, 40, 80, 128, 1024, 2048):
        yield {"scope": "down_expert", "tokens": "", "profile": "", "selected_experts": 1,
               "n_min": columns, "n_max": columns}, expert_cost(K, M, 1, columns)

    for h in (1, *TOKEN_COUNTS):
        for (k, m), name in zip(HC_SHAPES, ("hc_down", "hc_up")):
            yield {"scope": name, "tokens": h, "profile": "", "selected_experts": 1,
                   "n_min": h, "n_max": h}, expert_cost(k, m, 1, h)

    for tokens in TOKEN_COUNTS:
        for name, counts in distributions(tokens).items():
            meta = {"tokens": tokens, "profile": name, "selected_experts": len(counts),
                    "n_min": min(counts), "n_max": max(counts)}
            op = routed_cost(tokens, counts)
            hc_one = [(1, expert_cost(k, m, 1, 1)) for k, m in HC_SHAPES]
            hc_all = [(1, expert_cost(k, m, 1, tokens)) for k, m in HC_SHAPES]
            yield {"scope": "down_op", **meta}, op
            yield {"scope": "48_down_only", **meta}, sum_ops((LAYERS, op))
            yield {"scope": "48_down_hc1", **meta}, sum_ops((LAYERS, op), *hc_one)
            yield {"scope": "48_down_hc_all", **meta}, sum_ops((LAYERS, op), *hc_all)
            yield {"scope": "47_down_no_output", **meta}, sum_ops((LAYERS - 1, op))
            yield {"scope": "47_down_last1_hc1", **meta}, sum_ops(
                (LAYERS - 1, op), (1, routed_cost(1, [1] * SLOTS)), *hc_one
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path(__file__).with_name("HIP-5A-COST.csv"))
    args = parser.parse_args()
    records = [{**meta, **cost, **traffic(cost)} for meta, cost in rows()]
    with args.output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    main()
