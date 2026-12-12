# HIP-5C-2C-B-3：FAST MMQ 実機適格化・GPU 数値検証 報告書

- **判定**: **PASS（現 boot `75002` B3-2 適格化 PASS、診断版 4 件・通常試作版 3 件の計 7 件すべて正式監督 PASS・`verify_mmq_sidecar.py` PASS）**
- **固定入力**: `main` `1918224594fa7478199f06d6bbf11ab48f117905` / tree `ed18ba32768c62c119537a7c6f70d50dc15ef5bd` / B-1 ZIP `871dfe97...` / B-2 ZIP `77404976...` / 正式監督 `PMODE-FRESHNESS-2` 採用版 (`connect.py` `7143dc7a...`, `PModeTaskObservation.ps1` `8b21eb37...`)
- **数値契約の扱い**: 運用者の明示承認のもと試作限定契約（Stage 1 量子化後 FP64 参照、Stage 2 元 F32 差分統計、`mmq-numeric.json` + `verify_mmq_sidecar.py`、診断版 CPU/GPU 直接照合）を適用。Stage 1 PASS は量子化後実装正当性であり、元 F32 製品品質 PASS とは区別する。既存 baseline 数値契約・EXE・DLL・監督コード・閾値は無変更。

## 1. Phase A：最新状態・EventAudit・B3-2 適格化

- **実機最新状態**: OS `26300.10253` (`26H2`), boot `75002` (FILETIME `134415142975000000`), LUID `luid_0x00000000_0x0000d86a` (`[0, 55402]`), Radeon 8060S / UMA 96 GB, `CBS_RebootPending=false`, `WU_RebootRequired=false`, `PendingFileRenameOperations` は EdgeUpdate 旧フォルダ削除予約 1 件（読み取り確認のみ・変更なし）。
- **EventAudit（前回正式 System `74533` / Application `48988` 以降の全差分 1,121 件）**:
  - `known_wer_repost`: `273` 件（固定台帳一致） / `allowed_info`: `49` 件 / `perf_disturbance`: `0` 件
  - 新規 WER 4 組（EdgeUpdate 3 組 + `setup.exe` `EdgeInstallerError|mscopilot` 1 組）、`AppXDeploymentServer` ID 2562 メッセージ欠測 6 件、boot 後 System 差分（GPU/Display/WHEA/BugCheck/KP41 すべて 0 件）、および直前 DCOM 10016（System `75226`）・`Security-SPP` 2 件（Application `49418–49419`）を運用者承認のもと個別処置し、開始カーソル System `75226` / Application `49419` へ拘束。
- **B3-2 3 起動適格化（`d53c2cb3r3`）**:
  - 初回〜3 回目は boot `75002` 後の各バイナリ初回起動スキャン遅延で HOLD（全 3 件保全・個別承認のうえ進行）。
  - 4 回目（`d53c2cb3r3`）で **PASS**（`gpu_launches=3`, 回復 `2.517 / 5.043 / 7.563` 秒, P-MODE Performance / Method ID 2, GPU-host/P-MODE 終了監査 PASS, イベント増分 0）。

## 2. Phase B・C：GPU 数値検証全 7 件の結果

全 7 件で正式監督 PASS・`verify_mmq_sidecar.py` PASS・`internal_census_verified=true`（H3N_ALL 11/11 + 外部 5 DLL、強制ロードなし）・回復 3 点・terminal-confirmation・両 lock 解放・新規イベント 0（System `75226` / Application `49419`）を達成。

| # | 版 | ケース (`pitch/offset`) | Stage 1 比較点 (`mismatch`) | `max_bound_fraction` | Stage 2 RMS / cosine | `output_hash` |
|---:|---|---|---:|---:|---|---|
| 1 | 診断 | `small-valid` (`2048/0`) | 51,200 (0) | `0.0668221` | `25.8534` / `0.99999295` | `b77803efd85fdb1b` |
| 2 | 診断 | `small-edges` (`40/40`) | 51,200 (0) | `0.0668221` | `24.0390` / `0.99999286` | `f169f50d5fd6bd58` |
| 3 | 診断 | `small-sentinel` (`2048/0`) | 51,200 (0) | `0` | `0` / `null` | `d5eabda9cd10a325` |
| 4 | 診断 | `balanced-fixed` (`2048/0`) | 1,546 (0) *(全 26,214,400 有限)* | `0.0359970` | `0.275295` / `0.99999343` | `bb9fc9a69beade02` |
| 5 | 通常 | `small-valid` (`2048/0`) | 51,200 (0) | `0.0668221` | `25.8534` / `0.99999295` | `b77803efd85fdb1b` |
| 6 | 通常 | `small-edges` (`40/40`) | 51,200 (0) | `0.0668221` | `24.0390` / `0.99999286` | `f169f50d5fd6bd58` |
| 7 | 通常 | `small-sentinel` (`2048/0`) | 51,200 (0) | `0` | `0` / `null` | `d5eabda9cd10a325` |

- 診断版 `balanced-fixed` にて、26,416 件の 0.5 タイを含む全有効列の CPU/GPU q 値・scale bits 直接照合が完全一致。
- 診断版・通常試作版の初回起動 HOLD（`diag-small-valid-r2`, `norm-small-valid`）は原本・両 lock とも実機および本 ZIP に保全。
