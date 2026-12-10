# MEASUREMENT-PLAN: 定常性能基準確定と最小限の区間別計測計画

本書は、新規監督ツールや汎用プロファイラを新設せず、既存の適格化済み `PP-A0`（`HIP-5B-1` / `R2F-B-R1` / `HIP-5C-1`）および `HIP-4` 診断 v2 の実績部品を最小限に再利用して、**定常性能の確定**と**高速化方式選定に必要な区間別内訳の取得**を行う計画を定義する。

---

## 1. 定常性能基準の確定計画（調査 §10）

### 1.1 `HIP-5C-1` からの差分と最小条件

`HIP-5C-1`（`warmup=0, samples=1`）で `cold = 187.2162 ms`、`steady 欄単発 = 46.5488 ms`、worker wall = `1,210 ms` を実測済みである。これを踏まえ、**無変更の既存後継 EXE**（`evox2-pp-a0.exe`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）で以下を実行する。

| 項目 | 提案値 | 根拠 |
|---|---|---|
| ケース | **`balanced512-fixed`**（1 ケースのみ先行） | `HIP-5C-1` と同一形状（`T=1024, E=512, K=640, M=2560, slots=10`, 全 512 expert 各 20 列, `pitch=2048, offset=0`） |
| `seed` | **`1`**（固定） | `HIP-5C-1` と同一。不要な多 seed 展開を避ける |
| 反復数 | **`cold=1, warmup=5, samples=20`（＋検証 replay 1、計 27 dispatch）** | `HIP-5A-NEXT-STEP.md` / `HIP-5B-1-REPORT.md` 設計値と一致。1 op 約 46.6 ms 換算で GPU 演算合計約 `1.40 s`、worker wall 合計約 `2.4〜3.0 s` 見込み |
| 独立プロセス数 | **3 独立プロセス**（まず 1 プロセスで定常時間・安全回復を確認後、残り 2 プロセスを順次実行） | `BENCHMARK-RULES.md` §4（初期評価 3 run）に準拠 |
| 計時境界 | `gpu.cpp:172-180` のまま（入力準備完了〜`ggml_backend_graph_compute` 内の backend stream sync 復帰まで） | `HIP-5C-1` と 100% 同一の比較境界を維持 |
| 採用統計量 | プロセスごとに `cold` を分離し、`samples=20` の **中央値・最小値・最大値・IQR**、および 3 プロセス中央値の中央値・全生値（`ops.csv`）を保存 | `BENCHMARK-RULES.md` §7 準拠（異常値の無断除外禁止） |
| 数値照合条件 | `HIP-5C-1` と同一（FP64 参照 `1,546 / 1,546` 点一致、`Y` 全 `26,214,400` 要素の有限性確認、output hash `1cf617311d189595` 照合） | 既存の `pp-a0` 数値契約を変更しない |
| Worker 期限と根拠 | **60 秒**（`PModeTaskLimit=74`） | `HIP-5C-1` 実績（3 dispatch で `1.21 s`）＋24 dispatch 増分（約 `1.12 s`）でも 3 秒前後であり、60 秒枠に十分な余裕がある |
| 既存適格化の再利用 | 候補 30 ファイル・後継 EXE・固定 probe は無変更。同一 boot 維持なら `B3-2` 資格を再利用し、開始前カーソル確認・正式 `check` のみ実施（boot 変化時は `B3-2` 再取得） | `HIP-5C-1` で確立した運用をそのまま継承 |

### 1.2 不均一分布ケースを追加する最小条件

- 最初の定常ベースライン確定は `balanced512-fixed` のみに限定する。
- **追加が必要になる条件**: C-4（MMQ）または C-2（Batched GEMM）の比較段階に入ったとき、不均一な `n_e` 分布に対するタイル効率・負荷偏りを検証するため、既存の定義済みケース **`hot8`**（`n_e`: `1024×8, 773×2, 1×502`, `U=512`, `T=1024`、`HIP-5B-1` でオフライン検証済み）の **1 ケースだけ** を最小追加する。

---

## 2. 最小限の区間別計測方式の比較（調査 D）

`46.5488 ms` を以下の 6 区間に分解できれば、C-4 / C-1 / C-2 の選定判断が確定できる。

- 対象区間: (1) ID D2H＋同期待ち、(2) CPU grouping、(3) map H2D＋同期待ち、(4) `get_rows_cuda` gather、(5) 512 expert の F32 展開＋SGEMM（および展開 vs SGEMM の比率）、(6) 逆 `get_rows_cuda`（scatter）＋終端待ち。

### 2.1 4 方式の比較

| 比較項目 | 方式 1: 既存 PP-A0 計時の再利用 | 方式 2: 最小限の CPU タイマー＋粗粒度 HIP Event（推奨） | 方式 3: 既存プロファイラ（RGP / RDP / rocprofv3） | 方式 4: 分離ベンチ（dequant 単体 / SGEMM 単体） |
|---|---|---|---|---|
| **計測可能な区間** | op 全体 wall のみ（内部 6 区間は不可） | **全 6 区間**（CPU 側 7 区分＋GPU 粗粒度 5 区間＋代表 3 expert の dequant/SGEMM 比） | カーネル名・GPU タイムライン・Tensile 選択（CPU grouping 内部は別） | 展開単体・SGEMM 単体（N 別）のみ（grouping/同期は不可） |
| **必要なコード変更** | **0**（既存 config の `warmup/samples` のみ） | **小**（`hip-fast-tg-profile.hpp` v2 を PP 向けに縮小移植した別ビルド `GGML_HIP_FAST_PP_PROFILE=1`） | 0（但し RGP キャプチャ用の実行セッション・適格化手順が別途必要） | 中（新規分離ハーネス作成・ビルドが必要） |
| **Windows / ROCm 利用可否の根拠** | `HIP-5C-1` で PASS 実証済み | `HIP-4B-4D` で同 API（`hipEventRecord` / `hipEventElapsedTime`）実証済み。負値現象（`BL-CLK-04`）も v2 処理で対処済み | **未適格化**。`HIP-5A-NEXT-STEP.md` 確認済み: TheRock native Windows は `rocprofiler-sdk` / `rocprofv3` **非対応**。RGP/RDP は現行 `26300.10248 + Adrenalin 26.11.2 + TheRock 10.0.0` で未適格化、かつ RDP 開閉で VRAM クロック変動の歴史記録あり | 技術的には可能だが、PP-A0 との条件乖離が生じる |
| **追加ビルド** | 不要 | **必要**（`ggml-hip.dll` のみ instrumentation 版を別ディレクトリへビルド） | 不要 | 必要 |
| **計測オーバーヘッド** | 0 | **極小見込み**（12〜24 events/op。TG v2 の 48 events/op の 1/2〜1/4、かつ 1 op が 46.5 ms と長いため相対擾乱は TG の 15% より大幅に小さいと推測。実測で ON/OFF wall 差を確認する） | RGP キャプチャ時は通常速度と分離必須（`BENCHMARK-RULES.md` §3） | 分離実行のため直接比較不可 |
| **非同期実行・同期位置への影響** | なし | **なし**（expert ループ内に `cudaStreamSynchronize` を一切追加しない。既存の 2 同期＋op 終端同期のみ維持） | キャプチャ境界で強制同期が入る場合あり | 元の `MUL_MAT_ID` 経路と異なる |
| **既存監督・安全契約への影響** | なし | 既存 `evox2-pp-a0.exe` の DLL pin 契約と分離し、明示的な計測専用ステージ・別 DLL ハッシュで運用 | 既存監督への組み込みは未適格化 | 新規バイナリの安全審査が必要 |
| **PP-A0 ベースラインとの比較可能性** | **完全一致** | **高**（同一 `balanced512-fixed` 上で instrumentation ON/OFF wall を直接突合可能） | 低（別セッション・別クロック状態リスク） | 低（補助データ扱い） |

### 2.2 採用する計測設計（方式 1 ＋ 方式 2 の 2 段階）

1. **通常計測版と instrumentation 版の厳格な区別**:
   - **通常計測版（clean DLL）**: `GGML_HIP_FAST_PP_PROFILE` 未定義（既存 `h3n` DLL を無変更で維持）。定常性能・高速化倍率の公式比較は必ずこちらを使う。
   - **instrumentation 版（profile DLL）**: `GGML_HIP_FAST_PP_PROFILE=1` を付与して別ディレクトリへビルドし、環境変数 `GGML_HIP_FAST_PP_PROFILE=1` 時のみ有効化、出力ログに `PP5C,v1,profile_build=1` を明記し、通常性能表に混入させない。
2. **instrumentation 版の最小イベント配置（expert ごとの全件計測・ループ内同期を禁止）**:
   - **CPU monotonic タイマー（同期追加 0）**: `id_submit_ns`, `id_wait_ns`, `cpu_group_ns`, `map_submit_ns`, `map_wait_ns`, `gather_submit_ns`, `expert_loop_submit_ns`, `inverse_submit_ns`, `end_wait_ns`。
   - **粗粒度 HIP Events（基本 12 events/op ＋ 代表 3 expert 用 12 events/op = 最大 24 events/op）**:
     - `id_d2h` (start/end), `map_h2d` (start/end), `gather` (start/end), `experts_all` (expert 0 前〜expert 511 後), `inverse` (start/end), `span` (`id_d2h` 前〜`inverse` 後)。
     - 代表 3 expert（例: `ordinal = 0, 255, 511`）のみ `dequant` (start/end) と `sgemm` (start/end) を記録し、**512 expert 全体における展開 vs SGEMM の比率**を推定する（512×4 = 2,048 events を避ける）。
   - **v2 契約の継承**: `hipEventElapsedTime` の生 float32 bit 保持、微小負値のゼロ丸め禁止（`PARTIAL` 分類、`BL-CLK-04` 準拠）、CPU 内訳の独立保全。
   - **擾乱検証**: 同一 `balanced512-fixed` で clean DLL vs profile DLL の op wall を比較し、擾乱が小さいことを確認した上で区間比率を採用する。
