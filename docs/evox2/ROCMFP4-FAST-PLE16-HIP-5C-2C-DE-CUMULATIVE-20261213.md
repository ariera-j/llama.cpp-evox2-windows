# ROCmFP4 FAST PLE16 HIP PP 高速化 累積検証記録（HIP-5C-2C-D1〜E-1, 2026-12-13）

- **作成日**: `2026-12-13`
- **対象工程**: `HIP-5C-2C-D1`（32k 正式 6 試行途中停止）、`HIP-5C-2C-D2`（D-2A〜D-2F 正式 F1 GPU 数値検証完了）、`D3`（初回 MH 品質評価 50 run 報告値記録）、`HIP-5C-2C-E-0`（現行製品移植設計）、`HIP-5C-2C-E-1`（隔離製品移植候補ブランチ準備）
- **保存索引**: [tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/README.md](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/README.md)
- **現行ステータス入口**: [STATUS.md](STATUS.md) · **PP 高速化入口**: [ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)

---

## 1. D1：32k PP 性能再現性（部分完了・正式 6 試行未完了）

- **出典**: `/srv/evox2-handover/HIP-5C-2C-D1-CLOSEOUT-20261213.zip`（SHA-256 `565bf39bf076a99138dfa0c596e0bd224190ba178cec68e152669eee0a65a5c9`）および `d1-32k-pp/D1-CLOSEOUT.md`
- **結果（保全済み）**:
  - `R2` で OFF 1 回・ON 2 回が Final 監査まで PASS（第 1 ペア PP：OFF `268.73` → ON `507.77 tok/s`, `1.890` 倍；ON 2 回は `507.77 / 507.82 tok/s`）。`R1` OFF `268.61 tok/s` は参考値として維持。
  - `R2` 試行 4 は PP 途中で停止し、試行 5・6 は未実施（**正式 6 試行未完了・R2 試行 4 HOLD 保全**）。
  - 直接停止契機は Event Watch による `transfer-heartbeat.json` 読み取り時の `Permission denied`（管理者監視 `Watch-Transfers.ps1` の `File.Replace` と `model-events.py` の `read_bytes()` の並行動作が原因候補、根本原因未確定）。独立 BACKLOG（`d1-32k-pp/MONITORING-BACKLOG.md`）へ移管した。

---

## 2. D2：正式 F1 GPU 数値検証および D-2A〜D-2F 障害調査・解決経緯

- **出典**: `/srv/evox2-handover/HIP-5C-2C-D-2-CLOSEOUT-20261213.zip`（SHA-256 `529eed79329614ca22f372178d978b539e8165c1e422c7f4442ec59bff07fa1b`）および `d2-f1-official/D2-F1-CLOSEOUT.md`, `D2A-D2F-ARTIFACTS.tsv`, `OPERATOR-DLL-APPROVAL.json`
- **工程推移（元の HOLD / 失敗記録を改変せず保全）**:
  - `D-2A`: 既存 F1 資産確認・契約復元・最小ローカル手動ラッパー設計（GPU 0 回）。
  - `D-2B`: 元 `f1-host.exe` 単発実行（`f1-d2b-20261213-01`）が `amdhip64_7.dll + 0x472fd0` で `0xC0000005` クラッシュ（`FAIL_HOLD_PRESERVED`）。
  - `D-2C`: `0x472fd0` 逆アセンブル解析・ABI 照合・最小診断差分案作成（GPU 0 回）。
  - `D-2D`: 診断ホスト `f1-host-diag.exe`（`f1-d2d-20261213-01`）でクラッシュ箇所を `alloc_ctx_tensors_begin` 直後（`ggml_backend_cuda_buffer_init_tensor`）と特定（`DIAG_CRASH_PRESERVED`）。
  - `D-2E`: ユーザー環境変数 4 点（`TEMP`, `TMP`, `LOCALAPPDATA`, `USERPROFILE`）追加切り分け（`f1-d2e-20261213-01`）で `0xC0000005` 解消、Stage 1 全点一致。ただし数値比較後の QPC 同一 tick 厳密順序判定で `ExitCode=1`（`DIAG_QPC_FAIL_PRESERVED`）。
  - `D-2F`: 非診断 QPC 最小修正ホスト `f1-host-qpcfix.exe`（`f1-d2f-20261213-01`）で **正式 F1 GPU 数値検証 PASS**。
- **確定した `D-2F` 検証結果（`c161aacf586d6c122795d955f48e7211e15bff12` / `w71\build-r-fmmq1\bin\Release`）**:
  - `F1_NUMERIC_PASS backend_released=1`、`FAST_PP_MMQ weight=F1.ffn_down_exps.weight node=F1.output T=1024 stream=0 action=dispatch reason=eligible`
  - 出力ハッシュ `d5ce68deba999aa0`（D-2E とビット単位完全一致）、全 `26,214,400 / 26,214,400` 要素有限（`nonfinite=0`）
  - Stage 1（`Q8_1` FP64 参照）：`compared=1066`, `mismatch=0`, `sentinel_mismatch=0`, `max_bound_fraction=0.026619711111337797`（受理境界 `<= 1.0` の 2.66%）
  - Stage 2（元 F32 参照）：`cosine=0.99999328340672733`、`max_abs=1.0529747009277344`
  - Module Census：全 `56` モジュール 2-pass 監査、別 ROCm/HIP 混入 `0` 件。原監査 JSON（`f1-official-audit.json`）の `exit 3`（`NUMERIC_AND_SAFETY_PASS_PENDING_DLL_REVIEW`）は書き換えず保全し、追加 System32 DLL 26 件への運用者承認を `OPERATOR-DLL-APPROVAL.json` として別保存した。
  - 安全監査・回復 PASS（実行中新規イベント `0`、WDDM Dedicated 差分 `0 B`、ADLX `18` サンプル `exit 0`、残留プロセス `0`）。

---

## 3. D3：初回 MH 品質評価（2026-12-13 合同 50 run 報告値）

- 詳細は [MH-50RUN-SCREENING-SUMMARY.md](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/d3-mh-screening/MH-50RUN-SCREENING-SUMMARY.md) を参照。
- **報告値（ChatGPT 集計、原ログは ThinkPad 不在のため独立未検証）**:
  - `Qwen3.8 ROCmFP4 FAST PLE16` MH-128k（4 入力 × 14 問）：OFF `56/56`, ON `56/56`、全 4 入力で回答一致、PP 平均 `164.21 → 294.91 tok/s`（約 `1.796` 倍）。
  - 同 MH-Hard（6 入力 × 14 問）：OFF `68/84`, ON `69/84`（改善 5 問、悪化 4 問）、PP 平均 `158.34 → 296.10 tok/s`（約 `1.870` 倍）。
  - 全 10 入力で PP 高速化、TG 顕著な低下なし、全 20 run 正常終了、最小空き物理 RAM OFF 約 `24.52 GiB` / ON 約 `24.48 GiB`。
- **制約**: 初回品質スクリーニングは良好だが、正式な 3 反復品質判定は未完了。従来の ROCm 経路では `temperature=0` でも非決定性が観測されており、設問別正誤差の原因は未確定。全モデル比較（Qwen4 3 種含む）は夜間 44 run 完了後に非公開実験リポジトリ `evox2-llm-experiments` へ保存する。

---

## 4. E-0：現行製品移植設計

- **出典**: `/srv/evox2-handover/HIP-5C-2C-E-0-PORTING-DESIGN-20261213.zip`（SHA-256 `319bad56fac811788ad59a7fdbbf9cddeb75ee4b2c006364ffad76584810e7bd`）および `e0-porting-design/`
- **要点**:
  - 現行製品基準 `a650d641ee99198543697e1e3913c593059721f7` から実験版 `c161aacf586d6c122795d955f48e7211e15bff12` までの全 25 ファイルを 7 分類に整理。
  - `COMMON-001`, `ROCmFP4 Vulkan`, `ROCM-002`（`IQ4_NL` `GET_ROWS`）との論理競合 0 件、TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT`）未混入を確認。
  - 4 パッチ適用順（`P1-HIP2-FAST-CORE` → `P2-HIP3-FP3-GETROWS` → `P3-HIP5-FAST-PP-MMQ` → `P4-BUILD-DEPENDENCY-AUDIT`）および Gate 0〜Gate 5 累積回帰計画を策定。

---

## 5. E-1：製品移植候補ブランチと検証状態

- **出典**: `/srv/evox2-handover/HIP-5C-2C-E-1-PORTING-CANDIDATE-20261213.zip`（SHA-256 `e4f22a4a4025f4c4a18a2f98da4640f43316ffc6451d2f0b443812a10c44c89c`）および `e1-porting-candidate/`
- **候補ブランチ**: `candidate/hip-5c-2c-e1-product-porting-20261213`
  - HEAD: `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed` / Tree: `00559ec70549ddef2bd6e30b839a05f5fc676dee`
  - 4 コミット：`P1` `009a1764385b` → `P2` `699622d4ca5e` → `P3` `3c3746570983` → `P4` `119aeaaab1ad`
  - 案 A（純粋製品版、`GGML_HIP_ROCMFP4_TEST` ハーネス除外）を採用し、`ggml/src/ggml-hip/CMakeLists.txt` blob は **`b34b2a4239ec9978c004e62b021c9c221c034336`** に一致。
  - `GGML_HIP_FAST_PP_MMQ` 既定 OFF 維持、TG 直接 dot 不含、現行製品基準 `a650d641ee99198543697e1e3913c593059721f7` は不変。
- **Gate 0 検証状態**:
  - Linux PowerShell 7.4.22 で `Test-Evox2DependencyInputs.ps1` および `check.py` 静的照合 PASS。
  - `Test-Evox2RuntimeDependencies.ps1`（Windows 形式パス検証）および `Test-Evox2VulkanCpuAllVariants.ps1`（`Add-Type` `ConsoleApplication` 非対応）は **Windows PowerShell 5.1 での再試験待ち**（Gate 0 未完了）。

---

## 6. 翌日の引継ぎ

- 詳細は [HANDOVER-NEXT.md](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/HANDOVER-NEXT.md) を参照。夜間 44 run（MH 残り 2 セット 40 run＋日本語要約 64k/128k 各 2 run）完了後、結果回収・独立採点、MH 3 反復・日本語要約評価、PPL、MTP ON、E-1 Windows ビルド・Gate 0 残試験、製品累積回帰、正式採用判定の順で進める。
