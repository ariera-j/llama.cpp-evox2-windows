# HIP-5C-2B 定常ベースライン・P-MODE 実機適格化 一次報告（2026-12-11）

**正式判定: PASS（定常 60 サンプル採用確定・P-MODE 限定修正正式採用）**。`HIP-5C-2B` は R3 の正式 1 プロセス（旧監督版、`pp1`）と R4 の正式 2 プロセス（修正後監督版、`pp2`・`pp3`）で PASS し、独立 3 プロセスの計 81 dispatch（steady 60 サンプル）を確定ベースラインとして採用した。また、`PMODE-FRESHNESS-1` の限定修正（2 ファイル）は `PMODE-FRESHNESS-2`（GPU なし実機試験＋現 boot B3-2 3 起動再取得）で適格化 PASS し、正本へ正式採用した。

---

## 1. 保存対象レビュー ZIP と固定チェックポイント

- **基準 `main` SHA**: `b22116588463ac76ea1238bfc5cfa5ba7a162802`
- **基準 Tree**: `819ddb538288fdcd4434410402f49893efe3889a`

| 工程 | レビュー ZIP | 外側 SHA-256 | 判定・位置づけ | 保存先 |
|---|---|---|---|---|
| `HIP-5C-2B` | `HIP-5C-2B-REVIEW-20261211.zip` | `c605b59dd988957ae64f3c64b4a742e01d65bea36348bdee9d926f075d3b1b2f` | **HOLD**（Phase A 停止、WER 4 組帰属未完了） | [r0-hold/REPORT.md](evidence/hip-5c-2b/r0-hold/REPORT.md) |
| `HIP-5C-2B-R1` | `HIP-5C-2B-R1-REVIEW-20261211.zip` | `a5c2c8bd6bc09cb4a845b0b518ac8d25e3b2dab04d346d93ae1c766f22f02eae` | **HOLD**（B3-2 3 起動 PASS・check PASS、PP1 system commit 増加上限超過、stop latch 後 50 ms 退出） | [r1-hold/REPORT.md](evidence/hip-5c-2b/r1-hold/REPORT.md) |
| `HIP-5C-2B-R2` | `HIP-5C-2B-R2-REVIEW-20261211.zip` | `ce3ac6633d02261c712d1511c8f1d31e9d8f34b3dad4fb2d176369cce3d64c62` | **調査完了**（R1 HOLD 維持、上限・メモリ計画無変更での再開推奨） | [r2-offline/REPORT.md](evidence/hip-5c-2b/r2-offline/REPORT.md) |
| `HIP-5C-2B-R3` | `HIP-5C-2B-R3-REVIEW-20261211.zip` | `733babd6c0f448da90907ef2562c4ea95a3f9305142e4c37d446e00a6e6a9555` | **HOLD**（`pp1` 正式 PASS・steady 20 点採用、`pp2` admission 前 `LastRunTime` 秒単位衝突 HOLD） | [r3-hold/REPORT.md](evidence/hip-5c-2b/r3-hold/REPORT.md) |
| `PMODE-FRESHNESS-1` | `PMODE-FRESHNESS-1-REVIEW-20261211.zip` | `64f964f55a611180a24961b46d7283f15f01db7603b4dd83dc14bc00f3e452e3` | **オフライン PASS**（根本原因特定＋2 ファイル限定修正、既存 16 件＋新規 15 件 PASS） | [pmode-freshness-1/REPORT.md](evidence/pmode-freshness-1/REPORT.md) |
| `PMODE-FRESHNESS-2` | `PMODE-FRESHNESS-2-REVIEW-20261211.zip` | `b04ff659b7aa7b9b9cfbffc86c1af9e94a031fc1de04ccdd149574e9b1a5ce13` | **PASS**（GPU なし実機試験＋現 boot B3-2 3 起動再取得、2 ファイル正式採用、先行 2 件ハーネス HOLD 保全） | [pmode-freshness-2/REPORT.md](evidence/pmode-freshness-2/REPORT.md) |
| `HIP-5C-2B-R4` | `HIP-5C-2B-R4-REVIEW-20261211.zip` | `cda5edceed35137b980c3cbd653883c1fcb018e40cf891ece0e1c799a255de8b` | **PASS**（`pp2`・`pp3` 正式 PASS・40 点採用、R3 `pp1` と統合し steady 60 点確定） | [r4-pass/REPORT.md](evidence/hip-5c-2b/r4-pass/REPORT.md) |

※ 全 7 ZIP について外側 SHA-256、ZIP CRC、内部 `SHA256SUMS` の完全一致を確認済み。巨大な重複 `capsule.json` / `schedules.json` / 生イベント TSV 原本は GitHub へ重複保存せず、`source-evidence.json` および `SHA256SUMS` により保全先とハッシュを索引化している。

---

## 2. P-MODE 正式採用コード

対象ディレクトリ: `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/`

| ファイル | 旧 SHA-256 | 新 SHA-256 | 変更内容 |
|---|---|---|---|
| `connect.py` | `9c29ef3e886136d9b00d9f5b36b7e64475dd2e66a7af9e7840012d9de6594f12` | `7143dc7af6d76cb78226f24b048c2a45b1405d05689664756ce68ce2c1e3b875` | `confirm_host_before_probe()` での admission 観測直後に `self.due["pmode"] = r1.tick() + PMODE_POLL_INTERVAL_MS`（`+1,400 ms`）を設定 |
| `PModeTaskObservation.ps1` | `da8cdd613235f153fa823d70f0deb4fe69913f16f6ca7c9163a12ab910f8f8fd` | `8b21eb37e8483447f7c6ef3a3d51b1fd6cc4b7c8878c15af505be02d7da92b32` | `Read-PModeTaskObservation` に同一秒内呼び出し時の秒境界待機（`+20 ms` マージン、残余予算 `< 500 ms` 拒否、`Get-PModeDynamicPreCheck` 再取得、`boundary_wait_ms` 出力）を追加。UTF-8 BOM 維持 |

- **維持された契約**: Method ID 2（Performance）、`2,500 ms` 応答期限、`GAPS["pmode"] = 4,500 ms`、鮮度判定、保護済み `\Evox2\PModeProbe` / `C:\Program Files\Evox2\PModeProbe` / ACL 無変更。
- **実機適格化（`PMODE-FRESHNESS-2`）**: 同一秒衝突待機 `467.8884 ms`（要求→応答 `1,013 ms`）、実 connector admission→初回周期 poll 間隔 `1,401 ms`（`boundary_wait_ms = 0`）、現 boot `74315` B3-2 固定 probe 3 起動再取得 PASS（回復 `2.532 / 5.058 / 7.573` 秒）。先行 2 セッションのハーネス起因 HOLD も保全。

---

## 3. 定常ベースライン確定値（`balanced512-fixed`）

- **実行条件**: `balanced512-fixed`（`seed=1`, `T=1024`, `E=512`, `K=640`, `M=2560`, `10 slots/token`）、`cold=1`, `warmup=5`, `steady=20`, `replay=1`（計 27 dispatch/プロセス × 独立 3 プロセス = 81 dispatch、steady 60 サンプル）、worker 上限 60 秒、`PModeTaskLimit=74`。EXE（`evox2-pp-a0.exe`, `b7f6ccbc...`）・必須 16 DLL・memory plan・commit 上限は無変更。
- **計時境界**: 入力準備完了から同一 backend stream sync 復帰までの独立 PP-A0 op wall（実モデル全体の PP `tok/s` とは区別する）。

| Run | 監督版 | steady 点数 | Cold (ms) | Steady 中央値 (ms) | Min–Max (ms) | IQR (ms) | CV |
|---|---|---:|---:|---:|---:|---:|---:|
| `R3-1` (`pp1`) | 旧監督版 | 20 | `182.6308` | `46.6083` | `45.7536–47.1208` | `0.1750` | `0.638%` |
| `R4-2` (`pp2`) | 修正後 | 20 | `178.0501` | `46.4916` | `45.3893–47.3269` | `0.9575` | `1.187%` |
| `R4-3` (`pp3`) | 修正後 | 20 | `174.9715` | `46.0527` | `45.0511–47.1578` | `0.6576` | `1.061%` |

- **後続 A/B 比較用代表値**: プロセス中央値の中央値 **`46.4916 ms`**（**`721.73 GFLOP/s`**、**`220,255 routed slots/s`**）
- **全 60 点統合統計**: median **`46.45225 ms`** / mean **`46.376158 ms`** / min–max **`45.0511 / 47.3269 ms`** / IQR **`0.64745 ms`** / 標本 SD **`0.501177 ms`** / CV **`1.081%`**
- **数値・安全・終端（全 3 正式 run）**: FP64 参照 `1,546 / 1,546` 一致、全 `26,214,400` 要素有限、mismatch/nonfinite `0`、output hash `1cf617311d189595`、実行中新規イベント `0`、安全監査・lease・回復 3 点・内部 census（55 モジュール）・terminal-confirmation・両 lock 解放すべて成立。
- **監督版の観測タイミング差**: admission-refresh から初回 poll までの capture 間隔は旧監督版 `471 ms`、修正後 `1,408 / 1,428 ms`（境界待機 `0`）。60 点は同一演算条件の記述的ベースラインとして採用するが、微小性能差の A/B 判定は同じ監督版・同じ boot のペアで行う。

---

## 4. 保存された重要知見・未解決事項

- **Windows Update**: `KB5143579` 適用成功（OS build `26300.10248 → 26300.10251`、GPU driver `32.0.32029.2010` 不変）。更新後の正式ベースライン取得成功（更新と R1 commit 超過の因果関係は未確定）。
- **実験間イベント**: 再起動後の WER 原報告 4 組の限定読み取りを実施（3 組は現 boot 前、`48866/48867` は現 boot 後の Edge Update 新規障害で個別承認処置）。追加 WER 39 件は既存 EventAudit で固定台帳一致の再掲。実行中新規イベントは全正式 run で `0`。
- **Commit 上限 HOLD（R1/R2）**: R1 は system commit 増加上限超過により停止（stop latch から 50 ms で退出、超過フレームは停止通知に置換され実値欠測、増加分の帰属未確定）。超過フレーム実測値保全は BACKLOG へ記録し、上限・メモリ計画は変更せず R3/R4 で再発なし。

---

## 5. 次工程（`HIP-5C-2C`）

詳細は [HIP-5C-2B-HANDOVER-HIP-5C-2C.md](handover/HIP-5C-2B-HANDOVER-HIP-5C-2C.md) を参照。今回 `HIP-5C-2C` には着手していない。
