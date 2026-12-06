# ROCmFP4 FAST PLE16 HIP TG 直接 dot 累積検証記録（2026-12-06）

本記録は、EVO-X2（Windows 11 / 96 GiB UMA / AMD Radeon 8060S `gfx1151` / TheRock 10.0.0）上で実施した **HIP-4A 〜 HIP-4C-4-R2**（2026-12-05 〜 2026-12-06 JST）の累積検証成果をまとめたものである。  
**TG 単体直接 dot カーネル（`GGML_HIP_FAST_TG_DIRECT_DOT=1`、既定 OFF）は、12 独立プロセスの単体反復計測（`fixed 7.5138x`, `rotate 6.1967x`）および 32k/64k 実モデル計測（`32k TG 2.099x`, `64k TG 2.000x`）で大幅な TG 高速化を実証した採用候補である。ただし、製品統合・既定 ON 変更・全 48 層個別適用証明・長文品質/MH 回帰・PP 高速化は未完了である。**

- **基準ソース**:
  - HIP-2/3 累積実装 base: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 固定製品ブランチ（未変更）: `a650d641ee99198543697e1e3913c593059721f7`
  - 文書・ツール起点 `main`: `6d41166e46b1db3e578bac13cdfd3ed6812bfd3b`
- **関連文書**:
  - [HIP-I3-B1-2〜B1-2E-E 累積検証記録](B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md)
  - [次工程 PP 高速化・文書棚卸し引き継ぎ](ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-NEXT-20261206.md)
  - [計測・監視・実機運用改善 BACKLOG](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)
  - [AI エージェント評価記録（第34節追記）](AI-AGENT-EVALUATION-20261127.md#34-hip-4ahip-4c-4-r2-のエージェント評価記録2026-12-052026-12-06)
  - [実験ツール・成果物一覧](../../tools/evox2/experiments/hip-4/README.md)

---

## 1. 初期性能問題と調査経緯（HIP-4A）

1. **HIP 移植直後の速度低下と旧 IQ3 対照**:
   - `B1-2E-D`（`w68/build-h3n`）では、ROCmFP4 FAST PLE16 が `32k PP 247.89 / TG 10.74 tok/s`、`64k PP 235.61 / TG 10.05 tok/s` に留まった。
   - 同一バイナリ上の旧 IQ3 対照（`B1-2E-E`）は `32k PP 495.25 / TG 24.88 tok/s`（過去基準比 `98.59% / 97.88%`）を達成しており、既存 HIP 演算経路全体の大幅な回帰ではなく FAST PLE16 経路固有のボトルネックが示唆された。
2. **静的分析（`HIP-4A-COST-ESTIMATION.md` 等）**:
   - 既存経路は MoE `MUL_MAT_ID`（FAST packed 重み）で、F32 展開（`dequant`）→ 一時バッファ書込み → rocBLAS `SGEMM` → `gather` を expert グループごとに実行し、さらに expert ID の D2H 転送・map H2D 転送・同期処理を伴っていた。
   - 静的論理転送量見積りでは、TG 1 token あたり **約 2.954 GiB**（`3,171,942,400 B`）の F32 展開書込みと同量の SGEMM 論理読取りが発生すると推定された（48 層 down のみで `3,145,728,000 B`、F32 往復を含め論理約 `6.344 GB/token`）。**これは論理アクセス量の推定であり、キャッシュ・writeback・コントローラ計数に依存する実効 DRAM 転送量とは区別する。**
3. **用語区別と未解決事項**:
   - `llama.cpp` ログの `graphs reused` / `graph reallocs`（`31/0` at 32k, `63/0` at 64k）は ggml 計算グラフ・バッファの再割当であり、HIP の GPU Graph capture（`hipGraphExecLaunch`）とは区別して扱う。
   - `ROCm_Host compute buffer` サイズ不一致警告（`435.07 MiB` vs 予定等）は HIP-4A〜4C-4 時点でも未解決であり、次工程の調査対象として保持する。

---

## 2. 単体ベンチと詳細プロファイリング（HIP-4B-1 〜 HIP-4B-4D）

1. **TG-A0 fixture・CPU 参照・初回 GPU 検証（HIP-4B-1 / 4B-2 / 4B-3）**:
   - 対象演算のみを切り出した `evox2-tg-a0.cpp`（`tg-a0-bench/`）により、固定形状・ID スケジュール（`fixed` / `rotate`, 32 warm + 5 cold/warmup 等）と CPU 参照比較（`verify_reference.py`）を構築。
   - 通常版 `h3n` DLL による初回基準計測（HIP-4B-3）で、GPU 数値一致と単体速度（`fixed` warm median `0.913650 ms/op`, `rotate` `0.955650 ms/op`）を確立。
2. **HIP Event 診断計器 v1/v2（HIP-4B-4A 〜 4B-4D）**:
   - 計器 v1（HIP-4B-4B）では極短連続区間で `hipEventElapsedTime` が `hipSuccess` のまま微小負値を返す事例と、48 event/op 挿入による **約 15%（`+14.92%`〜`+15.58%`）の性能擾乱** が判明。
   - 計器 v2（HIP-4B-4C / 4B-4D）では、生 float32 保持・負値保全・`PARTIAL` ステータス導入・ASan/UBSan 付き C++ モック検証・replay テスト（`check_analysis.py`）を追加。GPU 時間一部欠測時（`PARTIAL`）でも CPU 内訳と正常区間を保全した。
   - **HIP-4B-4D 実測内訳（近似・順位判断用。計器 OFF 時の厳密内訳ではない）**:
     - `gpu_sgemm_total_ms`（10 expert 合計）: `fixed 0.524035 ms` / `rotate 0.520555 ms`（最大支配要因、`fixed`/`rotate` で同等）
     - `gpu_dequant_total_ms`（10 expert 合計）: `fixed 0.228055 ms` → `rotate 0.274415 ms`（`+0.0464 ms`, `+20.3%` 増加し、`rotate` 遅延差の主因が packed weight の L2/MALL キャッシュミス差と整合）
     - CPU 側内訳: `cpu_end_wait_ns` が約 `76–77%`（`0.788 / 0.847 ms`）、`map H2D` 約 `0.092–0.098 ms`、`ID D2H` 約 `0.076–0.078 ms`、CPU grouping `0.0025 ms`、pool/blas_handle `~0.0016 ms`。

---

## 3. 直接 dot 実装と単体反復検証（HIP-4C-1 〜 HIP-4C-3-R1）

1. **直接 dot 実装仕様（`direct-dot/hip-fast-tg-direct-dot.patch`）**:
   - `ce6ce3646` clean base 上に実装（**診断計器コードは一切含まない**）。
   - 固定 TG-A0 形状に限定した **wave32 カーネル**により、F32 展開・SGEMM を介さず、**device 上の ID 直接参照**・packed FAST 重み・F32 activation を **1 kernel dispatch** で直接計算する。
   - 有効化は `GGML_HIP_FAST_TG_DIRECT_DOT=1`（**既定 OFF**）。guard 不成立時（対象外形状・条件）は既存経路へ fallback する。`-1` や範囲外 ID の境界処理も `tg-a0-edges.patch` / C++ CPU 模擬テスト（`direct-dot/offline/`）および実機で検証済み。
2. **初回実機検証・dispatch 証明（HIP-4C-2）**:
   - 数値検証・dispatch marker・fallback・OFF/ON 速度比較の全 9 run が PASS。
   - ※注意: dispatch marker は `std::call_once` による 1 件の到達記録であり、全 48 層の個別適用証明とは区別する。
3. **12 独立プロセス反復検証（HIP-4C-3-R1 — 正式反復結果）**:
   - ※旧 HIP-4C-3 の途中 HOLD 2 run は混合せず除外。`HIP-4C-3-R1` の 12 独立プロセス（交互順序・各条件 3 プロセス・444 op）すべてが一発 PASS・数値 25,600 点 PASS・3 連続回復 PASS・イベント異常 0 で完了。

| 条件 | 各プロセス warm median (ms/op) | 中央値の中央値 (ms/op) | 改善倍率 / 短縮率 |
|---|---:|---:|---:|
| `fixed OFF` | `0.924200, 0.916650, 0.924250` | **`0.924200`** | ref |
| **`fixed ON`** | `0.123050, 0.120200, 0.123000` | **`0.123000`** | **`7.5138x`**（**`86.69%` 短縮**） |
| `rotate OFF` | `0.949900, 0.951200, 0.961100` | **`0.951200`** | ref |
| **`rotate ON`** | `0.155650, 0.150500, 0.153500` | **`0.153500`** | **`6.1967x`**（**`83.86%` 短縮**） |

---

## 4. 実モデル性能評価（HIP-4C-4 〜 HIP-4C-4-R2）

同一候補バイナリ（`C:\llama-build\automation\r4c4\run`, 274 pins 一致, `ggml-hip.dll` SHA `fe2c085b...`）を使用し、同一ブート（`71535 / 134409030025000000`）・`UMA96GB`・`P-MODE Performance` で OFF/ON 計測を実施した。原本 `summary.csv` から再抽出した値を以下に示す。

### 4.1 短時間推論（Phase A, `ctx=2048, gen=32`, `HIP-4C-4`）
- `PP 29.68 tok/s`（`27 tokens / 909.83 ms`）、`TG 24.98 tok/s`（`32 tokens / 1,241.16 ms`, `40.04 ms/tok`）。
- 過去基準 `B1-2E-C`（`w68/build-h3n`, `TG 11.69 tok/s`）比で **2.14x**。`DIRECT_DOT_LOG=1` により実モデル上での直接 dot dispatch marker 1 件を確認（`std::call_once` 1 件のため全 48 層個別証明ではない）。

### 4.2 長文 32k / 64k 計測（Phase B, `HIP-4C-4` / `R1` / `R2`）

| ソース工程 | ケース (`direct_dot`) | RunId | Prompt / Gen | PP (tok/s) | TG (tok/s) | Realloc (`n_same`) | 公式判定 / イベント記録 |
|---|---|---|---:|---:|---:|---:|---|
| `B1-2E-D` *(旧基準)* | `32k` (`h3n`) | `3d563c61b6e7` | 29,557 / 614 | 247.89 | 10.74 | 31 | PASS（別時点・別バイナリ比較） |
| `HIP-4C-4` | **`32k-off`** (`off`) | `20261205-234218-625-...` | 29,557 / 614 | **260.91** | **10.75** | 31 | 推論・回復 OK 後 HOLD（`Security-SPP 16394+16384`） |
| `HIP-4C-4-R1` | **`32k-on`** (`on`) | `20261205-235557-603-...` | 29,557 / 539 | **260.62** (`-0.11%`) | **22.56** (**`2.099x`**, `+109.86%`) | 31 | **PASS**（`app_allowed=2`, `disallowed=0`） |
| `B1-2E-D` *(旧基準)* | `64k` (`h3n`) | `8c9c14f5147d` | 61,789 / 534 | 235.61 | 10.05 | 63 | PASS（別時点・別バイナリ比較） |
| `HIP-4C-4-R2` | **`64k-off`** (`off`) | `20261206-003724-768-...` | 61,789 / 534 | **236.64** | **10.08** | 63 | **PASS**（`app_allowed=2`, `sys=0`） |
| `HIP-4C-4-R1` | **`64k-on`** (`on`) | `20261206-000109-211-...` | 61,789 / 598 | **234.83** (`-0.77%`) | **20.16** (**`2.000x`**, `+100.00%`) | 63 | 推論・回復 OK 後 HOLD（`SC15` + WU Defender `3` 件） |

### 4.3 比較上の制約・訂正事項の明記
1. **比較区分の明確化**: 上記 `32k-off vs 32k-on` および `64k-off vs 64k-on` は**同一候補 DLL の単発比較**であり、旧基準 `B1-2E-D`（別時点）や旧 IQ3 / Vulkan（異モデル・異バックエンド）との参考比較とは区別する。
2. **公式 HOLD の保全と R1 訂正**:
   - `32k-off`（`HIP-4C-4`）および `64k-on`（`HIP-4C-4-R1`）の旧公式 HOLD 記録は変更しない。
   - `HIP-4C-4-R1` `64k-on` の `phase_b_r1_manifest.json`（`runs[1].post.sys_diff`）には、当初報告の `0` 件ではなく **`Microsoft-Windows-WindowsUpdateClient` イベント 3 件**（`RecordId 71868` Id 44 ダウンロード開始、`71869` Id 43 Defender `KB2267602 v1.463.618.0` インストール開始、`71870` Id 19 インストール成功）および `Application RecordId 46838`（`SecurityCenter Id=15`）が含まれていた事実を正式に反映する。このため `64k-on` にはバックグラウンド更新による**性能外乱の可能性**がある。
3. **生成トークン数・PP 非干渉・OFF 証明**:
   - 生成トークン数は `32k`（OFF `614` vs ON `539`）および `64k`（OFF `534` vs ON `598`）で異なる。
   - PP 非干渉（`32k -0.11%`, `64k -0.77%`）は今回条件での初回観測であり、全条件での保証ではない。
   - `GGML_HIP_FAST_TG_DIRECT_DOT_LOG` 無効時は marker 0 件のみでは OFF 証明にならず、OFF 時の環境変数 `unset` 確認（`hip4c4_r2_precheck.json` / ランチャー実行記録）を根拠とする。

---

## 5. メモリ・実用性（旧 IQ3 vs FAST 直接 dot）

| 構成 (32k) | PP (tok/s) | TG (tok/s) | 最小空き物理 RAM (GiB) | 実用性・安全性 |
|---|---:|---:|---:|---|
| 旧 IQ3 / ROCm (`B1-2E-E`, `UMA96GB`, `--load-mode none`) | `495.25` | `24.88` | **`~0.004`** (`4.36 MiB`, `<4 GiB` 79 件) | ロード中に安全床逸脱 |
| **FAST 直接 dot ON / ROCm (`HIP-4C-4-R1`, `UMA96GB`)** | **`260.62`** | **`22.56`** | **`24.899`** | 余裕ある空き物理 RAM を維持しつつ TG を旧 IQ3 の `90.7%` へ回復 |

`UMA96GB` 環境では、モデル本体（約 `93.48 GB`）をほぼ全量 `ROCm0` に配置しながら安全域（空き物理 RAM `~24.1–24.9 GiB`）を保てる点に FAST PLE16 移植の意義があり、今回の直接 dot により長文 TG 速度の実用域（`20–22.5 tok/s`）への回復を達成した。なお、**物理 RAM 増分の厳密な上界はまだ確定していない**。
