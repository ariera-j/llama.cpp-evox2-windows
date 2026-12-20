# TG-HISTORY-AUDIT-1：TG高速化目標・実績・候補の独立調査報告書

- **調査日**: `2026-12-20` JST
- **対象リポジトリ**: `https://github.com/ariera-j/llama.cpp-evox2-windows/`（ローカル参照リポジトリ `./rules-main` を読み取り専用で使用）
- **基準コミット**: `55fa94f8b979fbf9f1e9c4fa95ef55733f2018e7`（`git rev-parse HEAD` で一致確認済み、履歴 79 コミット、作業ツリークリーン）
- **調査範囲**: 読み取り専用の文書・パッチ・Git履歴調査のみ（Windows実機SSH/SCP、ビルド、GPU計測、既存リポジトリ変更、GitHub push は一切未実施）

---

## 1. エグゼクティブサマリー

1. **過去のTG目標（厳密な数値目標は未設定）**:
   - リポジトリ全体を通じて、**ROCmFP4 FAST PLE16 HIP版に対する厳密な「数値TG目標（固定tok/s）」や「backend横断速度比目標」は正式設定されていない**（`SRC-11`: `B12651-ROCMFP4-HIP-VALIDATION-PLAN-20261128.md` L42）。
   - 最も明示的な当面の目標は、2026-12-05引き継ぎの **「同一比較条件で従来のFAST PLE16 Vulkan版と同等以上のPP/TG速度（TG重視）」**（参考値: R5 `b11588` 32k TG `27.18` / `b11561` 64k TG `26.12 tok/s`）である（`SRC-04`）。
   - 2026-12-06のHIP-4完了後には、**「長文TGの実用域（`20–22.5 tok/s`）への回復を達成」** としつつ、旧IQ3 ROCm（32k `24.88 tok/s`）およびFAST Vulkan R5（32k `27.18` / 64k `26.12 tok/s`）との差を改善余地として保持している（`SRC-05`, `SRC-06`）。
   - 一方、PPには段階的暫定目標（32k `350 / 422 / 495 tok/s`）が明示されており（`SRC-07`）、旧IQ3 PLE16 / Gemma 4 31Bには `b12709` 基準比 **-5%超低下で停止** という非退行ゲートがある（`SRC-11`, `SRC-12`）。

2. **HIP-4 TG direct dot の現状**:
   - `GGML_HIP_FAST_TG_DIRECT_DOT=1`（**既定 OFF、製品未統合**）。固定形状 `K=640, M=2560, E=512, slots=10, T=1`・`wave32`・物理GPU 1台・`unified_memory` 無効の条件でのみ適用される（`SRC-08`）。
   - 単体12独立プロセス反復計測で **`fixed 7.5138x`（`0.924200 -> 0.123000 ms/op`）、`rotate 6.1967x`（`0.951200 -> 0.153500 ms/op`）**（`SRC-10`）。
   - 実モデル `MTP OFF` では **32k TG `10.75 -> 22.56 tok/s`（`2.099x`、`PASS`）**、**64k TG `10.08 -> 20.16 tok/s`（`2.000x`、`64k-off` PASS / `64k-on` HOLD: Defender更新外乱可能性）**（`SRC-05`, `SRC-09`）。
   - **未検証6項目が残存**: ①全48層個別適用証明（`std::call_once` 1件のみ）、②長文品質・MH回帰、③128k/256k性能・メモリ、④既存量子化・PP非干渉、⑤OFF等価性・HIP-2/3累積回帰、⑥製品統合・既定値判断（`SRC-01`, `SRC-06`）。

3. **長コンテキストTG（128k / 256k）の重要なギャップ**:
   - HIP-5 D3（`direct dot` **未統合**・`MTP OFF`）では、ROCmFP4 FAST PLE16 のTGは **64k `10.04` / 128k `8.91-9.16` / 256k `3.95 tok/s`** まで急落している（`SRC-19`）。
   - `HIP-4 TG direct dot` は **256kでの倍率が未計測であり、2倍とは仮定できない**（`SRC-02` L45）。したがって、32k/64kだけでなく **128k/256kでの実測** と、QSA長文TGボトルネック対策（`COMMON-005` / `FA-T` `#30370`→`#32741`）の評価が不可欠である。

4. **HIP-5 PP MMQ との共存見通し**:
   - `HIP-4 TG direct dot` は **`T=1`（単一token decode）限定**、`HIP-5 FAST PP MMQ` は大batch prefill向けであり、**対象バッチ幅が分離**されている。ただし、**両者を同一バイナリで同時有効化した実測はまだ存在せず未確認**（`SRC-18`, `SRC-19`, `SRC-25`）。

---

## 2. 過去のTG高速化目標

一覧は [TG-TARGETS.tsv](file:///home/antigravity/workspaces/evox2-controller/tg-history-audit-1-20261220/TG-TARGETS.tsv) に収録した。

### 2.1 目標区分と変遷

| 時期 | 対象 | 区分 | 目標内容 / 参考値 | 根拠・変遷 |
|---|---|---|---|---|
| `2026-09-17` (r2) | ROCmFP4 FAST / IQ3 PLE16 (Vulkan) | 定性目標（旧） | 数値目標なし（128k/256kでできるだけ速く安定動作） | `SRC-23` §1 |
| `2026-10-29` (r6) | IQ3 PLE16 (ROCm) | 定性優先方針 | 統合Vulkan 256k（`301.30/25.08`）に対し劣後したROCm長文（`184.79/15.04`）を改善 | `SRC-16` §3, §5。10/30にMTP OFF `COMMON-005` 優先へ変更 |
| `2026-11-27/28` | 旧IQ3 PLE16 / Gemma 4 31B (ROCm) | **現行・回帰停止基準** | `b12709` 基準比 **-5%超で停止**（TG基準: `21.76 / 17.45 / 12.53 / 9.03 tok/s`） | `SRC-11` L44, `SRC-12` §4 |
| `2026-11-28` | ROCmFP4 FAST HIP vs Vulkan | **明示的未設定** | backend横断の速度比目標は未設定 | `SRC-11` L42 |
| `2026-12-05` | ROCmFP4 FAST PLE16 (ROCm, MTP OFF) | 当面の目標（履歴） | 同一比較条件で **従来FAST PLE16 Vulkan版と同等以上**（参考: R5 32k `27.18` / 64k `26.12`） | `SRC-04` §1。HIP移植直後の `10.74 / 10.05` を受け設定 |
| `2026-12-06` | ROCmFP4 FAST PLE16 (ROCm, MTP OFF) | **現行・到達評価** | 実用域 **`20–22.5 tok/s`（達成）**。旧IQ3（`24.88`）・Vulkan R5（`27.18 / 26.12`）との差を改善余地として保持 | `SRC-05` §5, `SRC-06` §1 |
| `2026-12-10` | ROCmFP4 FAST PLE16 (ROCm, MTP OFF) | PP暫定目標（参考） | **PPのみ** `350 / 422 / 495 tok/s`。TGの新規数値目標は追加設定なし | `SRC-07` §B |
| — | ROCmFP4 FAST Original（非PLE16） | 未設定 | 記録・計測実績ともに未確認 | `rules-main/docs/evox2/` 横断検索 |

### 2.2 明示的な目標値・参考値・期待値・推測値の区別

- **明示的な判定基準**: `b12709` 既存モデル回帰ゲート（`-5%` 超で停止）。
- **明示的な定性目標**: 「FAST PLE16 Vulkan版と同等以上」（2026-12-05、MTP OFF）。
- **参考値**: R5 Vulkan（32k `27.18`, 64k `26.12`）、旧IQ3 ROCm（32k `24.88`）、r6統合Vulkan 256k MTP ON（`25.08`）。
- **未設定**: ROCmFP4 FAST の backend 横断比率目標、コンテキスト長別（128k/256k）の数値TG目標、MTP ON時の数値TG目標、FAST Originalの目標。

---

## 3. 代表的なTG計測実績

全35レコードを [TG-BENCHMARK-HISTORY.tsv](file:///home/antigravity/workspaces/evox2-controller/tg-history-audit-1-20261220/TG-BENCHMARK-HISTORY.tsv) に整理した。

### 3.1 主要な実測値の抜粋（条件差に注意）

| 区分 | モデル / layout | バックエンド / 版 | ctx / MTP | PP (tok/s) | TG (tok/s) | 判定・注記 |
|---|---|---|---|---:|---:|---|
| Vulkan R5基準 | ROCmFP4 FAST / PLE16 | Vulkan / `b11588` | 32k / OFF | `422.08` | `27.18` | ABBA 2平均 (`SRC-15`) |
| Vulkan R5基準 | ROCmFP4 FAST / PLE16 | Vulkan / `b11561` | 64k / OFF | `277.50` | `26.12` | ABBA 2平均 (`SRC-15`) |
| Vulkan R5基準 | ROCmFP4 FAST / PLE16 | Vulkan / `b11588` | 32k/64k/128k / ON | `398.76 / 348.07 / 297.25` | `36.59 / 34.30 / 29.53` | FAST draft, 受入率67–71% (`SRC-15`) |
| r6統合版 | ROCmFP4 FAST / PLE16 | Vulkan / `b11908` | 64k / ON (all 5 ON) | `365.19` | `34.79` | OFF `325.12 / 33.21` (`SRC-16`) |
| r6統合版 | UD-IQ3_XXS / PLE16 | Vulkan / `b11908` | 256k / ON (all 5 ON) | `301.30` | `25.08` | G8-5 単発 (`SRC-16`) |
| r6統合版 | UD-IQ3_XXS / PLE16 | ROCm / `b11908` | 64k/128k/256k / ON | `371.43 / 282.24 / 184.79` | `28.63 / 22.64 / 15.04` | DENSE+NOOP ON (`SRC-16`) |
| r6 COMMON-005 | UD-IQ3_XXS / PLE16 | ROCm / `b12013` | 32k/64k/128k/256k / OFF | `488.50 / 403.18 / 300.46 / 198.93` | `25.31 / 24.56 / 22.715 / 19.760` | Gather OFF→ON `+3.69/+12.66/+28.88/+56.02%` (`SRC-17`) |
| b12651 Stage 2 | ROCmFP4 FAST / PLE16 | Vulkan / `b12676` | 64k / OFF | `385.76` | `26.13` | 単発 (`SRC-13`) |
| 製品基準版 | UD-IQ3_XXS / PLE16 | ROCm / `b12709` | 64k/128k/256k / OFF | `408.18 / 302.65 / 199.03` | `21.76 / 17.45 / 12.53` | ROCM-002最終回帰 (`SRC-12`) |
| 製品基準版 | Gemma 4 31B Q4_0 | ROCm / `b12709` | 32k / OFF | `186.30` | `9.03` | ROCM-002最終回帰 (`SRC-12`) |
| HIP移植直後 | ROCmFP4 FAST / PLE16 | ROCm / `w68` (`b12705`) | 32k / 64k / OFF | `247.89 / 235.61` | `10.74 / 10.05` | B1-2E-D (`SRC-14`) |
| 旧IQ3対照 | UD-IQ3_XXS / Original | ROCm / `w68` (`b12705`) | 32k / OFF | `495.25` | `24.88` | **安全床逸脱4.36MiB** (`SRC-14`) |
| **HIP-4直接dot** | ROCmFP4 FAST / PLE16 | ROCm / `r4c4` | **32k / OFF (ON)** | `260.91 -> 260.62` | **`10.75 -> 22.56`** | `32k-off` SPP HOLD / `32k-on` **PASS** (`SRC-05`, `SRC-09`) |
| **HIP-4直接dot** | ROCmFP4 FAST / PLE16 | ROCm / `r4c4` | **64k / OFF (ON)** | `236.64 -> 234.83` | **`10.08 -> 20.16`** | `64k-off` PASS / `64k-on` **HOLD** (`SRC-05`, `SRC-09`) |
| HIP-5 C-4-R7 | ROCmFP4 FAST / PLE16 | ROCm / `w71` (`c161aacf5`) | 32k / OFF (MMQ) | `268.68 -> 508.33` | `10.90 -> 10.90` | direct dotなし。探索OK (`SRC-18`) |
| HIP-5 D3 | ROCmFP4 FAST / PLE16 | ROCm / `w71` (`c161aacf5`) | 64k/128k/256k / OFF | `236.39->413.92` / `195.67->306.21` / `107.45->152.55` | **`10.04` / `8.91` / `3.95`** | direct dotなし。MH-Hard退行4件でHOLD (`SRC-19`) |
| HIP-5 D5C | ROCmFP4 FAST / PLE16 | ROCm / `w72` (`b12708`) | 64k / QSA MTP ON | `124.19 -> 161.93` | `11.18 -> 11.12` | 各3回確定。品質HOLD (`SRC-20`) |
| HIP-5 D5D | UD-IQ3_XXS / PLE16 | ROCm / `w73` (`b12709`) | 64k / OFF/Dense/QSA | `408.82 / 386.00 / 385.50` | `21.61 / 31.13 / 30.31` | 各1回探索OK (`SRC-21`) |
| b13171 prebuilt | UD-IQ3_XXS / Original | Vulkan / `88405c1af` | 32k/64k/128k/256k / OFF | `488.82 / 398.48 / 305.44 / 254.40` | `27.74 / 26.47 / 22.19 / 20.51` | **全件RAM床逸脱** (`SRC-18`) |
| b13171 prebuilt | UD-IQ3_XXS / Original | ROCm / `88405c1af` | 32k/64k/128k/256k / OFF | `459.88 / 413.42 / 309.66 / 204.91` | `26.30 / 22.88 / 18.12 / 12.87` | **全件RAM床逸脱** (`SRC-18`) |

### 3.2 比較可能条件と比較不能条件の明示

- **比較可能（因果的な速度比算出可）**:
  - `HIP-4C-4` `32k-off` vs `HIP-4C-4-R1` `32k-on`（同一DLL `r4c4\run`、同一boot、ただし生成長 `614` vs `539`）。
  - `HIP-4C-4-R2` `64k-off` vs `HIP-4C-4-R1` `64k-on`（同一DLL、ただし生成長 `534` vs `598` かつ `64k-on` はDefender更新あり）。
  - `r6 COMMON-005`（同一 `b12013` ABBA）、`D3`（同一 `w71` MMQ OFF/ON）、`D5C`（同一 `w72` MMQ OFF/ON）。
- **比較不能（単純な速度向上率算出を禁止）**:
  - Vulkan版 vs ROCm版、旧IQ3 Original（`--load-mode none`・RAM床逸脱） vs FAST PLE16（`UMA96GB` 安全域）。
  - ビルド・ドライバ・MTP有無・Draft量子化・生成トークン数が異なる世代間数値（例: `r5 b11588` vs `r6 b11908` vs `b12651` vs `b13171`）。

---

## 4. TG高速化の実装履歴

一覧と採用状態は [TG-OPTIMIZATION-CANDIDATES.tsv](file:///home/antigravity/workspaces/evox2-controller/tg-history-audit-1-20261220/TG-OPTIMIZATION-CANDIDATES.tsv) を参照。

- **製品採用済み（b12651）**:
  - `ROCmFP4 Vulkan`（`VULKAN-001A/B`）: Vulkan側 q8_1 MMQ/MMVQ。159/159限定op PASS (`SRC-03`, `SRC-13`)。
- **製品採用済み（r6 opt-in・既定OFF / b12651未移植）**:
  - `MTP-DENSE-001`（S5）: ratio=0 Draft indexerスキップ。r6 IQ3 ROCm TG 64k `+9.55%` / 128k `+12.11%` (`SRC-03`)。
  - `MTP-NOOP-001`（S6）: Target QSA no-op invalidation回避。r6 IQ3 ROCm TG 64k `+2.80%` / 128k `+3.00%` (`SRC-03`)。
- **限定検証PASS（r6 main統合済・既定OFF / b12651未移植）**:
  - `COMMON-005`（`QWEN4EXP_QSA_GATHER=1`）: 単一token・単一seqの compact-KV gather FA。r6 `b12013` ROCm IQ3 で 32k〜256k TG `+3.69% / +12.66% / +28.88% / +56.02%`、FA単体 `1490.8 -> 40.7 us` (`SRC-17`)。
- **限定検証PASS（一部HOLD・製品未統合・既定OFF）**:
  - `HIP-4 TG direct dot`（`GGML_HIP_FAST_TG_DIRECT_DOT=1`）: 次節で詳述 (`SRC-05`, `SRC-08`)。
- **HOLD（品質ゲート・既定OFF・製品未統合）**:
  - `HIP-5 FAST PP MMQ`（`GGML_HIP_FAST_PP_MMQ=1`）: PP専用高速化（32k `+89.20%`、D5C 64k MTP ON `+30.38%`）。TGへの影響はほぼゼロ（D3 128k `9.138 -> 9.126`）(`SRC-19`, `SRC-20`)。
- **棄却 / 保留（Vulkan b12651）**:
  - `PR #30904` 直接移植: 棄却（常用2モデルに `IQ3_XXS` テンソル0件）(`SRC-03`)。
  - `IQ2_S Vulkan MatVec A1/A2`: A1棄却（効果なし）、A2保留（TG256中央値 `+0.36%` で不確定）(`SRC-03`)。

---

## 5. HIP-4 TG direct dot の現状（重点調査）

### 5.1 対象演算と適用条件（`SRC-08`）

パッチ: `rules-main/tools/evox2/experiments/hip-4/direct-dot/hip-fast-tg-direct-dot.patch`（`ggml/src/ggml-cuda/ggml-cuda.cu`、clean base `ce6ce3646` 起点、診断計器不含）。

- **対象カーネル**: `rocmfp4_fast_tg_direct_dot`（`MUL_MAT_ID` かつ `GGML_TYPE_Q4_0_ROCMFP4_FAST`）
- **厳格ガード条件**:
  - `GGML_HIP_FAST_TG_DIRECT_DOT=1`（**既定 OFF**、`getenv` で厳密 `"1"` 判定）
  - 物理GPU 1台（`physical_device_count == 1`）、`unified_memory` 無効、`warp_size == 32`
  - 固定形状のみ: **`K=640, M=2560, E=512, slots=10, T=1`（`dst->ne[2] == 1`）**
  - バッファ条件: 4テンソル（`w, x, ids, dst`）すべて同一CUDA/HIPデバイス、メモリ領域非重複
  - 範囲外expert ID処理: `-1` は `+0.0f`、それ以外は NaN（`0x7fc00000u`）を書込み重み読取を回避
  - 条件不成立時は既存のF32展開 + SGEMM経路へfallback

### 5.2 効果と精度

- **カーネル単体（12独立プロセス `HIP-4C-3-R1`, `SRC-10`）**:
  - `fixed`: `0.924200 -> 0.123000 ms/op`（**`7.5138x`**, `86.69%` 短縮）
  - `rotate`: `0.951200 -> 0.153500 ms/op`（**`6.1967x`**, `83.86%` 短縮）
  - 数値検証: 25,600点一致 PASS、回復・イベント異常0。
- **エンドツーエンド（`HIP-4C-4/R1/R2`, `MTP OFF`, `SRC-05`, `SRC-09`）**:
  - `32k`: `10.75 -> 22.56 tok/s`（**`2.099x`**, `+109.86%`）、PP `260.91 -> 260.62`（`-0.11%`）
  - `64k`: `10.08 -> 20.16 tok/s`（**`2.000x`**, `+100.00%`）、PP `236.64 -> 234.83`（`-0.77%`）
  - ※コンテキスト長が長くなるとTGにおけるAttention/KV等の比率が増えるため、**128k/256kでは2倍を維持できない可能性が高い**（未計測）。

### 5.3 HOLD理由と未完了検証（過大評価防止）

- **HOLD理由（公式判定は2 PASS / 2 HOLD）**:
  - `32k-off`: 推論・回復OK後に `Security-SPP 16394+16384` でHOLD。
  - `64k-on`: 推論・回復OK後に `SecurityCenter Id=15` + Windows Update Defender `KB2267602` 3件（`71868/71869/71870`）でHOLD（性能外乱可能性）。
- **未完了の6項目**: ①全48層個別適用証明（現状 `std::call_once` 1件のみ）、②長文品質・MH回帰、③128k/256k性能・メモリ、④既存量子化・PP非干渉、⑤OFF等価性・HIP-2/3累積回帰、⑥製品統合・既定値判断。
- **製品候補（E-1）への統合状態**: **未統合・既定 OFF**。E-1移植候補（`119aeaaab1ad`）にも意図的に未混入（`SRC-19` §4-§5）。
- **HIP-5 PP MMQとの共存**: 設計上 `T=1`（TG direct dot）と大batch（PP MMQ）で非重複だが、**同一バイナリ併用での実測・非干渉証明は未実施**。

---

## 6. 未実装・保留中のTG高速化候補

### 6.1 既存文書に記録された候補（優先順候補）

| ID | 候補名 | 対象 | 想定効果・根拠 | 難易度 | 主なリスク・依存 |
|---|---|---|---|---|---|
| `OPT-02` | **`COMMON-005` compact-KV gather (`FA-G`)** | 長文QSA decode | r6 IQ3 ROCmで `64k +12.66% / 128k +28.88% / 256k +56.02%` (`SRC-17`) | 小〜中 | FAST適用・数値等価・MTP ON未検証。b12651 pooled Top-K差分監査要 |
| `OPT-07` | **`FA-T` / `FA-R` (HIP sparse tile FA `#30370`/`#32741`)** | TG・小batch QSA | GCN例 `nq1 505.6 -> 180.4 us` (`SRC-22`) | 中〜大 | `gfx1151`未実測。TDR既往のため限定テスト必須。`COMMON-005`と優劣比較要 |
| `OPT-08` | **FAST direct dot 改善（L2/MALL局所性・gate/up・T>1）** | MoE TG | `rotate ON (0.1535ms)` vs `fixed ON (0.1230ms)` 差の解消余地 (`SRC-06`) | 中 | 全48層適用率とgate/up/down内訳の実測が先行必須 |
| `OPT-03/04` | **`MTP-DENSE-001` / `MTP-NOOP-001`** | MTP ON時TG | r6 IQ3 ROCmで合計約 `+12–15%` 相当（参考、単純加算不可）(`SRC-03`) | 小 | MTP OFFには効果なし。次期upstreamで重複有無を再監査 (`SRC-24`) |
| `OPT-09` | **`MMVQ-T` (RDNA3.5専用 `nwarps`/`rows_per_block`)** | 一般量子化TG | RDNA3.5がRDNA2 table(`1/1`)扱いのため改善余地 (`SRC-22`) | 小〜中 | FAST固有層ではなく通常層対象 |
| `OPT-10` | **`FEW` / `MMVQ-B` (`#32224`/`#28613`)** | MTP verify幅 | `#28613` gfx1151 `npl4/6/8` TG `+6.4/+10.2/+20.5%` (`SRC-22`) | 中 | 通常T=1 TGには不適用。FAST非対応 |
| `OPT-11` | **HIP Graph capture 適用（FAST/FP3除外解消）** | launch遅延 | 未実測仮説 (`SRC-04`, `SRC-06`) | 中〜大 | `graph reallocs` (32k:31, 64k:63) との切り分け要 |
| `OPT-12` | **`FA-F` (`TOP_K_MASK -> FA`融合 `#32731`)** | QSA PP/TG | RTX4090例 decode64k `1.43-1.56x` (`SRC-22`) | 大 | HIP未検証。`COMMON-005`との競合監査要 |
| `OPT-15` | **`ROCm_Host compute buffer` 警告 / `graph reallocs` 解消** | 初期化・再割当 | 未実測 (`SRC-06`) | 小〜中 | 原因未特定（D5D w73でも64k終了時警告あり） |

### 6.2 本調査で新たに整理した候補

- `OPT-16` **TG時のID D2H / map H2D回避の確認（既存観測ベース）**: `HIP-4B-4D` ではOFF時 `ID D2H ~0.076-0.078 ms`、`map H2D ~0.092-0.098 ms` を観測済み（`SRC-05` §2.2）。`direct dot` はdown固定形状でdevice IDを直接参照するが、gate/up等の他層で旧grouping経路が残っているか切り分ける価値がある。

---

## 7. TG目標達成状況の評価

**※異なる実験の高速化率を単純乗算せず、3段階を厳格に区別する。**

| 評価段階 | 32k TG (`MTP OFF`) | 64k TG (`MTP OFF`) | 128k TG (`MTP OFF`) | 256k TG (`MTP OFF`) |
|---|---|---|---|---|
| **1. 検証済み実測値** | `22.56 tok/s` (`HIP-4C-4-R1`, PASS) | `20.16 tok/s` (`HIP-4C-4-R1`, HOLD・Defender外乱) | `8.91–9.16 tok/s` (D3, direct dot**未統合**) | `3.95 tok/s` (D3, direct dot**未統合**) |
| **2. TG direct dot統合後に期待される値** | **未確認**（MMQ併用時実測なし。参考: 単独時 `22.56`） | **未確認**（MMQ併用時実測なし。参考: 単独時 `20.16`） | **未確認**（実測なし・2倍と仮定しない） | **未確認**（実測なし・2倍と仮定しない） |
| **3. 追加高速化を行った場合の可能性** | 旧IQ3(`24.88`)〜Vulkan R5(`27.18`)への接近余地（direct dot改善・D2H確認） | `COMMON-005`/`FA-T`等でVulkan R5(`26.12`)接近の可能性（未検証） | `COMMON-005`等でQSA律速削減の可能性（未検証） | `COMMON-005`等で大幅改善の可能性（未検証） |

- **参考目標（Vulkan R5 FAST `MTP OFF`）に対する現状評価**:
  - 32k: `22.56 / 27.18`（**約83.0%**、`-4.62 tok/s` 不足）。旧IQ3 ROCm `24.88` に対しては **約90.7%**（`-2.32 tok/s` 不足）。
  - 64k: `20.16 / 26.12`（**約77.2%**、`-5.96 tok/s` 不足、ただしDefender外乱あり）。
  - 128k / 256k: **direct dot統合後の実測が皆無のため判定不能**。

---

## 8. 今後の開発順序への提案

前提となる開発順序（1. HIP PP MMQ製品候補検証 -> 2. TG direct dot統合・検証 -> 3. TG目標比較 -> 4. 未達なら追加TG高速化 -> 5. FAST MTP ON PP低下調査 -> 6. 累積回帰 -> 7. Qwen4 upstream移植 -> 8. 次期常用統合版検証）を維持する。

### 8.1 Step 3（追加TG高速化の要否判定）のための最小限計測条件と判定基準

新規監視ツールは作らず、既存の手動計測スクリプト（`Measure-LlamaCli.ps1` / 有人計測）で実施する。

- **対象ビルド**: `FAST PP MMQ` + `TG direct dot` 統合後の同一バイナリ（`GGML_HIP_FAST_PP_MMQ=1` 固定、`DIRECT_DOT` のみ OFF/ON 切替）
- **最小構成**: `ROCmFP4 FAST PLE16`, `MTP OFF`, `f16 KV`, `batch=2048 / ubatch=1024`, `UMA 96GB`, `P-MODE Performance`, 生成長固定（`-n 512` 固定または同一EOS入力で統一）
- **計測コンテキスト**: **32k / 64k / 128k / 256k**（まず32k/64k各3回で安定性・Defender等イベントなしを確認し、問題なければ128k/256k各1〜2回）
- **判定基準案（運用者承認用）**:
  - **目標達成（追加TG高速化を急がない基準）**: 32k/64k TGが `>= 25 tok/s`（旧IQ3以上・Vulkan近傍）、かつ 128k TG `>= 18 tok/s`・256k TG `>= 12 tok/s` 程度（旧IQ3 `b12709` 非劣後）。
  - **追加高速化着手（未達）**: 上記を大きく下回る場合（特に128k/256kでQSA長文律速が顕著な場合）。

### 8.2 目標未達時の追加TG高速化優先順位

1. **長文（128k/256k）TGが未達の場合**: `OPT-02`（`COMMON-005` compact-KV gather）のb12651/FAST適合性調査・PoC → 次いで `OPT-07`（`FA-T` `#30370`→`#32741`）との同一条件比較。
2. **短文（32k/64k）TGが未達の場合**: `OPT-08`（`direct dot` の全48層適用確認・`rotate` L2/MALL局所性・gate/up内訳・`OPT-16` D2H残余確認）→ 必要に応じて `OPT-09`（`MMVQ-T`）。
3. **MTP ONフェーズ（Step 5以降）**: PP低下調査と並行して、`OPT-03/04`（`MTP-DENSE` / `NOOP`）の適用状況・重複確認、`OPT-10`（`FEW` / `MMVQ-B`）の再評価。

---

## 9. 未確認事項・調査上の制約

- **未確認事項**:
  - `HIP-4 TG direct dot` + `HIP-5 PP MMQ` 同時有効化時の実測PP/TG・数値精度・品質・安全性。
  - `HIP-4 TG direct dot` の128k/256k実測値、全48層個別適用証明、長文MH品質。
  - `ROCmFP4 FAST Original`（非PLE16）に対する過去の目標・計測履歴（本リポジトリ内では未確認）。
  - 64k `HIP-4C-4-R1` のDefender更新外乱を除いたクリーン再測値。
  - 実機上の現在の常用バイナリ配置・OS boot状態（SSH禁止のため未確認）。
- **調査上の制約**:
  - 基準コミット `55fa94f8b979fbf9f1e9c4fa95ef55733f2018e7` のローカル参照リポジトリのみを参照（実機生ログZIPや非公開実験リポジトリ `evox2-llm-experiments` の中身は未参照）。
  - ビルド・推論・GPU計測・実機接続は一切行っていない。
