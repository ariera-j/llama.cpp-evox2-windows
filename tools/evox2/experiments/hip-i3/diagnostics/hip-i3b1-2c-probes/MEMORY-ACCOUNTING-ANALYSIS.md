# MEMORY-ACCOUNTING-ANALYSIS（64 MiB 実測に基づくメモリ課金分析と段階的試験提案）

## 1. Phase 2（64 MiB = `67,108,864 B`）全段階の実測推移

対象プロセス: `evox2-limited-gpu-probe.exe`（PID `11848`、`run_id: 37353a163b8cfa0d289dd1bafa94650e`）

| 段階 | `avail_phys` (OS 物理 RAM) | `avail_commit` (OS Commit) | 子内 DXGI LOCAL Usage | 子内 DXGI NON_LOCAL | `hipMemGetInfo.free` | 外部 WDDM PID Dedicated / Shared |
|---|---:|---:|---:|---:|---:|---|
| `pre_hip_init` | `27,099,148,288` | `128,658,374,656` | `0` | `0` | N/A | N/A |
| `pre_alloc` | `27,152,941,056` | `128,569,339,904` | `0` | `0` | `115,659,599,872` | N/A |
| `post_alloc` (+64 MiB) | `27,129,917,440` (**-21.96 MiB**) | `128,307,494,912` (**-249.72 MiB**) | **`225,382,400`** (+214.94 MiB) | `0` | `115,592,491,008` (**-64.00 MiB**) | **`239,435,776`** (228.34 MiB) / **`6,152,192`** (5.87 MiB) |
| `post_free` | `27,187,924,992` | `128,405,487,616` | `225,382,400` | `0` | `115,659,599,872` (**+64.00 MiB 回復**) | — |
| 終了後 1〜6 秒回復窓 | `27,224,674,304` → **`27,226,697,728`** | `128,682,987,520` → **`128,685,010,944`** | プロセス終了 | — | — | 残留 0 |

## 2. 今回の実測から確認された事実（推測を排した整理）

1. **HIP 空間 (`hipMemGetInfo.free`)**: 64 MiB 割当で厳密に `-67,108,864 B` 減少し、`hipFree` で厳密に `+67,108,864 B` 回復した。
2. **WDDM / DXGI 課金先**:
   - `DXGI LOCAL CurrentUsage` は `225,382,400 B`（214.94 MiB ≈ Phase 1 で観測した HIP 初期化分 `158,273,536 B` + 今回の `67,108,864 B` = `225,382,400 B` の**完全一致**！）。
   - 外部 WDDM PID カウンタも `Dedicated Usage = 239,435,776 B`（228.34 MiB）、`Shared Usage = 6,152,192 B`（5.87 MiB）であり、明示的 64 MiB 割当は **WDDM Dedicated / DXGI LOCAL** に課金されている。
   - `DXGI NON_LOCAL CurrentUsage` は全区間 `0 B` だが、これだけを根拠に大規模割当で通常 RAM への課金がゼロとは断定しない。
3. **OS 物理 RAM (`avail_phys`) と Commit (`avail_commit`)**:
   - `pre_alloc` → `post_alloc` で `avail_phys` は `-21.96 MiB` の変動にとどまった一方、**`avail_commit` は `-249.72 MiB` 減少**した。
   - プロセス終了後の 5 秒回復窓では `avail_phys`・`avail_commit` ともに開始前水準以上へ完全回復した。
   - なお `post_free` 時点では `DXGI LOCAL CurrentUsage` が `225,382,400 B` のまま維持されており、ROCm runtime のキャッシュプール解放はプロセス終了時に完了することが確認された。

## 3. 固定モデル arena (`92,951,820,544 B` = 86.57 GiB) に対する上界ステータス

- **現状維持**: `gpu_physical_bound_bytes = UINT64_MAX`, `gpu_nonlocal_bound_bytes = UINT64_MAX`（要求全量課金）、`model exit 3 / HOLD`。
- **外挿禁止**: 64 MiB 割当で `avail_phys` 減が 21.96 MiB であった事実だけから、86.57 GiB のモデル arena 全体の物理 RAM 増分上界を確定することはできない。また、`avail_commit` が HIP 割当に伴って減少している点から、86.57 GiB 規模で Commit（現在空き `119.84 GiB`）および `avail_phys`（現在空き `25.38 GiB`）がどう推移するかを直接実測する必要がある。

## 4. 最小限の段階的割当試験の提案（次工程・別承認）

不必要な繰り返しを避け、最小限の 1 ステップで 86.57 GiB 規模の課金先（`avail_phys` vs `avail_commit` vs `DXGI LOCAL` vs `WDDM Dedicated`）を確定するため、以下を提案する：
- **段階的スケール probe（例: 1 GiB → 8 GiB → 32 GiB → 64 GiB、単調増加・各段階前に 4 GiB RAM/Commit/Budget 床ガード適用・GPU 演算なし・即時 `hipFree`）**を独立レビュー承認下で 1 回実施する。
- これにより「Dedicated UMA 95.83 GiB 内の大規模 `hipMalloc` で `avail_phys` が増加しないか（あるいは何 % 課金されるか）」と「`avail_commit` が 1:1 課金されるか（119.84 GiB 空き内に 86.57 GiB + 4 GiB 床が収まるか）」を直接数値で確定でき、安全な `gpu_physical_bound_bytes` 上界の根拠が得られる。
