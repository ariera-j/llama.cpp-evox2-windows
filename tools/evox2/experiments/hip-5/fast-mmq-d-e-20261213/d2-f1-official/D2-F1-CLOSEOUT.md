# HIP-5C-2C-D-2 終了記録: 統合版 FAST MMQ 正式 F1 GPU 数値検証 完了

**ステータス: 完了（正式 F1 GPU 数値検証 PASS・追加 System32 DLL 26 件 運用者承認済み）**

---

## 1. 確定した検証結果（`f1-d2f-20261213-01`）

- **対象製品**: `experiment/hip-5c-2c-c3-fast-mmq-20261212`（`c161aacf586d6c122795d955f48e7211e15bff12`, Tree `971522d7522d5081dec6ebbcffef4599229b95a6`）、固定 runtime `C:\llama-build\automation\w71\build-r-fmmq1\bin\Release`（274/274 ファイル個別 SHA-256 一致、`BuildIdentity=Verified`）。
- **実行環境**: Windows `26300.10253` / GPU driver `32.0.32029.2010` / Radeon 8060S (`gfx1151`, LUID `luid_0x00000000_0x0000d6b7`) / boot `75335` / UMA 96 GiB / P-MODE `Performance` / 運用者在席ローカル手動実行（17 変数子環境）。
- **数値検証 (`f1_result.py` `audit_numeric` PASS)**:
  - CLI 終了コード: **`0`** / 終端マーカー: **`F1_NUMERIC_PASS backend_released=1`**
  - 実 dispatch (`stderr`): `FAST_PP_MMQ weight=F1.ffn_down_exps.weight node=F1.output T=1024 stream=0 action=dispatch reason=eligible`
  - 固定 fixture (`skew-hot-empty-1024`, `T=1024, E=512, K=640, M=2560, S=10, seed=1`): `weights=abeccd49a987fc71`, `activation=f54f70064fdc8140`, `ids=bd05ee020c10fcdc`
  - 出力ハッシュ: **`d5ce68deba999aa0`**（D-2E 診断実行とビット単位で完全一致）
  - 全出力有限性: **`26,214,400 / 26,214,400` 有限** (`nonfinite=0`)
  - Stage 1 (`Q8_1` 1066 点 FP64 参照): **`compared=1066`, `mismatch=0`, `sentinel_mismatch=0`, `first=0`, `max_bound_fraction=0.026619711111337797`**（既存受理境界 `<= 1.0` の **2.66%**、D-2E と完全一致）
  - Stage 2 (元 F32 参照・別集計): `stage2_rms=0.28205854019438764`, `max_abs=1.0529747009277344`, **`cosine=0.99999328340672733`**, `p99_rel=0.23480043106956805`（D-2E と完全一致）
  - 決定論的 `active_tiles`: `570`（`capacity=832`、固定 fixture からの期待計算値であり GPU 実測カウンタではない）
- **Module Census (`f1_census.py` `audit_census` PASS) および追加 DLL レビュー承認**:
  - `module-census.json`: 全 **`56`** モジュールを 2-pass 監査。固定ホスト・固定 runtime 以外の別 ROCm/HIP 混入 `0` 件。
  - 原監査 JSON（`f1-official-audit.json`）の `exit 3` / `PENDING_OPERATOR_REVIEW` は書き換えず保全した上で、追加 System32 DLL 26 件の一覧・パス・SHA-256 に対する運用者承認を `OPERATOR-DLL-APPROVAL.json` として別保存した。
- **安全監査・回復 (`PASS`)**:
  - 実行中イベント差分 (`System 75528->75528`, `Application 49973->49973`): 新着 `0` 件（`EventAudit stop_required=False`, `safety_hold=0`）
  - WDDM Dedicated 差分 `0 B` / Shared 差分 `+1,347,584 B` / ADLX `18` サンプル `exit=0` / P-MODE `Performance` / 残留プロセス `0`
- **運用者報告（ウイルススキャン）**:
  - `Invoke-F1Official.ps1` 実行直後にウイルススキャン要求が表示されたが、F1 完了後に運用者がスキャンを実施し、問題は検出されなかった（運用者報告として記録）。

---

## 2. D-2A〜D-2F の工程推移と保全先

| 工程 | 内容 | 結果 / 保全扱い |
|---|---|---|
| `D-2A` | 既存 F1 資産確認・契約復元・最小ローカル手動ラッパー設計 | 完了（GPU 0 回） |
| `D-2B` | 元 `f1-host.exe` によるローカル単発実行 (`f1-d2b-20261213-01`) | `amdhip64_7.dll + 0x472fd0` で `0xC0000005`（HOLD/FAIL 保全） |
| `D-2C` | `0x472fd0` 逆アセンブル解析・ABI 照合・最小診断差分案作成 | 完了（GPU 0 回） |
| `D-2D` | 診断ホスト `f1-host-diag.exe` 単発実行 (`f1-d2d-20261213-01`) | `alloc_ctx_tensors_begin` 直後（`ggml_backend_cuda_buffer_init_tensor`）と特定（保全） |
| `D-2E` | ユーザー環境変数 4 点（`TEMP`, `TMP`, `LOCALAPPDATA`, `USERPROFILE`）追加切り分け (`f1-d2e-20261213-01`) | `0xC0000005` 解消・Stage 1 全点一致・数値比較後の QPC 同一 tick で `ExitCode=1`（`DIAG_CRASH` 保全） |
| `D-2F` | 非診断 QPC 最小修正ホスト `f1-host-qpcfix.exe` 単発実行 (`f1-d2f-20261213-01`) | **`ExitCode=0`・数値 PASS・安全監査 PASS・`module-census.json` 取得・追加 26 System32 DLL 運用者承認 → 正式 F1 完了** |

- 共有成果物台帳: `D2A-D2F-ARTIFACTS.tsv`（全 6 ZIP は ChatGPT 独立確認済み）
- D-2A〜D-2F および D1 の GitHub 保存は、後続のチェックポイント保存時にまとめて実施する。

---

## 3. 独立 BACKLOG 移管事項

1. 4 環境変数（`TEMP`, `TMP`, `LOCALAPPDATA`, `USERPROFILE`）の個別必須性確認、および `amdhip64_7.dll + 0x472fd0` 内部の根本原因解析。
2. D1 ローカル転送監視ファイル競合（`MONITORING-BACKLOG.md`）・無人遠隔監督の改善。

---

## 4. 次工程

- 運用者が既存の **Qwen4 手動計測ループ** に **FAST MMQ OFF / ON** を追加し、**`MH-128k`・`MH-Hard` の実モデル品質評価** を実施する。
- 品質検証用の新規監督ツール開発、追加 GPU 試行、追加ビルドは行わない。
