# HIP-5B 正式適格化（R2F-A〜R2F-B-R1）・HIP-5C-1 初回 PP 性能計測 累積記録（2026-12-10）

本書は、`HIP-5B-3-R12-SAVE`（`main` SHA `317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50`, Tree `0f40ab70e9494a5b6a8fe172ffbeba82e19061cd`）以降に実施した **`R2F-A` / `R2F-B` / `R2F-B-R1` / `HIP-5C-1`** の累積成果を一次証跡と照合して保存する正本記録である。

- **PP 高速化再開の入口**: [ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md)
- **前回累積記録（R11A〜R2E）**: [ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md](ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md)
- **最新正式状態**: **`HIP-5B` 正式 `small-2-valid` 適格化完了（`R2F-B-R1` PASS）、`HIP-5C-1` 初回正式 PP-A0 性能計測完了（`balanced512-fixed` PASS）、`HIP-5C-2` 未開始、PP 高速化実装未実施・倍率未評価**。
- **旧 HOLD の保全**: `R2E` および `R2F-B` の正式 `HOLD` 判定は保持し、遡及的に `PASS` へ変更しない。

---

## 1. 一次証跡（共有 handover ZIP 4 件照合結果）

`/srv/evox2-handover/` 配下の以下 4 件について、外側 SHA-256、CRC エラー 0、内部 `SHA256SUMS` 計 559/559 件の一致を確認した（前回保存証跡 `HIP-5B-3-R12-SAVE-REVIEW-20261210.zip` SHA-256 `ab9c9e1cd7a713a47614fc9326337fbb64209243997c0c9aef9ca2a9534661ee` も照合済み）。

| 工程 | レビュー ZIP | 内部件数 | 外側 SHA-256 | 正式判定 |
|---|---|---:|---|---|
| `R2F-A` | `HIP-5B-3B-R11D-2-R2F-A-REVIEW-20261210.zip` | 12 | `a7bd7f9469ce91a593c2e9c4918b24962b604c3c0d4611d0190d75862ba3a4ce` | **PASS**（オフライン限定） |
| `R2F-B` | `HIP-5B-3B-R11D-2-R2F-B-REVIEW-20261210.zip` | 69 | `f7a38e392fb2734caf748419d3577a0a66345798a2470147626e817db777d957` | **HOLD**（実機事前確認、限定追加修正は **PASS**） |
| `R2F-B-R1` | `HIP-5B-3B-R11D-2-R2F-B-R1-REVIEW-20261210.zip` | 253 | `8725984d955dc152307dbe16607a784dd0b49ec10a2fd8e3099a36821168dc29` | **PASS**（`small-2-valid` 正式適格化） |
| `HIP-5C-1` | `HIP-5C-1-REVIEW-20261210.zip` | 225 | `1bddbd28af7fe5516860bd9bcac2cc15483828360662755f8c43d35989a35e15` | **PASS**（`balanced512-fixed` 初回正式 PP 計測） |

---

## 2. 実装成果（`events.py` 限定分類・追加修正）

変更対象は `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/events.py` のみ（`supervisor.py`、`connect.py`、`Read-PpEventDelta.ps1`、後継 EXE は無変更）。候補 30 ファイル中他 29 ファイルは `R2E` と同一。

| 版 | SHA-256 | 保存パッチ・内容 |
|---|---|---|
| `R2E` 原版 | `509665ce39c98c414a15b7732354b890af609d6d588e934eb59821f10bf93c3d` | R12-SAVE 時点の基準版 |
| `R2F-A` 原版 | `bd012dc0f8bac07ec5346bb2593f5b6acb7ddf9cbc50ae958c8677a773394e0a` | [r11d-2-r2f-a-events.patch](../../tools/evox2/experiments/hip-5/r10-qualification/patches/r11d-2-r2f-a-events.patch)。R3B 既知 39 件（`LiveKernelEvent` 33, `BlueScreen` 5, `AppTermFailureEvent` 1）の固定台帳 `KNOWN_WER_REPOSTS` による `known_wer_repost` 限定分類、XML `<System>`/`<EventData>` と `message` 整合性検証、`utc_ms > prior_utc_ms`・`level == 4`・UUID/許可 `StorePath` 検証を実装 |
| **`R2F-B` 最終適格化版** | **`89644998389b4fad39dd1678d8630cb192ec86390ed547ad806b7fb1a57ac44d`** | [r11d-2-r2f-b-events.patch](../../tools/evox2/experiments/hip-5/r10-qualification/patches/r11d-2-r2f-b-events.patch)。`R2F-A` で再現した `StorePath` 接尾辞部分一致およびメッセージ内識別項目（`EventName`, `P1`, `ReportId`, `StorePath`）重複の誤受理を修正。見出し直後の単独行から `StorePath` を取得して正規化後完全一致を要求し、メッセージ内重複を拒否 |

- **オフライン検証実績**:
  - `R2F-A`: 新規 WER 再掲・故障注入 12/12 + R2A–R2E 回帰 52 PASS / 2 SKIP + 終端・commit 27/27 = **91 PASS / 2 SKIP**（`0 FAIL / 0 ERROR`）。
  - `R2F-B`: `R2F-A` 12 件 + 接尾辞/重複 P1/他識別子重複 3 件 = **15 PASS**（`0 FAIL / 0 ERROR / 0 SKIP`）。
  - 本保存工程でも `test_r2f_a_wer_repost.py` / `test_r2f_b_wer_message.py` の全 39 テストケースの PASS を再確認した。

---

## 3. 正式実機適格化（`R2F-B` HOLD → `R2F-B-R1` PASS）

1. **`R2F-B`（正式 HOLD）**: 実機事前確認で OS boot 変化（`73337 → 73551`）、台帳外 WER（Edge Update `48477` `new_wer` / `48479` `indeterminate_wer`）、System Level 2 エラー 9 件を検出し HOLD。GPU 起動・Windows 正式 `check` は 0 回。
2. **`R2F-B-R1`（正式 PASS）**:
   - **実験間イベントの個別処置**: R2F-B の 414 件＋追加 50 件の計 464 件（`System 73527–73764` 238 件、`Application 48332–48557` 226 件、うち `inter-run-event-assessment.tsv` 463 件＋候補後追加の `Time-Service 158` `System 73764` 1 件）を個別評価し、運用者承認を得て開始基準点（`System 73764 / Application 48557`）を拘束した。**実験間イベントの個別処置は、正式 run 中の厳格な `EventAudit` 契約および恒久的なイベント除外規則とは厳密に区別する**。
   - **現 boot 資格・正式 `small-2-valid` 結果**:
     - 現 boot `73551`（FILETIME `134413751685000000`, LUID `luid_0x00000000_0x0000d876`, PCI `0000:c5:00.0`）で `B3-2`（3 起動, 回復 2,512/5,037/7,552 ms）および Windows 正式 `check` PASS。
     - `small-2-valid` 実行 1 回、worker exit 0（wall `560 ms`, `main_to_summary 470.7213 ms`）。
     - **数値照合**: 全 `51,200 / 51,200` 点一致（mismatch 0, nonfinite 0, max abs `0.0232696533203125`, max bound fraction `0.005754564664688727`）。
     - **安全・監査・終端**: 実行中新規イベント 0 件、worker 退出後 `8.042` 秒で回復監視完了（連続 3 点 `0.894 / 3.455 / 6.004` 秒）、GPU-host・P-MODE 終了監査 PASS、内部 DLL census 55 モジュール・必須 16 DLL パス一致、`internal_census_verified == true`、`terminal-confirmation` PASS、両 lock 解放。

---

## 4. `HIP-5C-1` 初回正式 PP 性能計測（`balanced512-fixed` PASS）

- **同一 boot 資格再利用と開始前イベント処置**:
  - `R2F-B-R1` と同一 boot `73551` の `B3-2` 資格を再利用し、`B3-2` を再実行せずに承認・実行負荷を削減した。
  - 起動前に `Time-Service 158`（`System 73765`）および Microsoft Store 関連更新 4 件に伴う追加イベント（`System 73766–73783` / `Application 48558–48568`、厳格分類 `safety_hold 27`, `allowed_info 2`）を検出し、開始を一時保留・更新完了を確認後、運用者の画面確認・個別処置承認を得て capsule を `System 73783 / Application 48568` へ再拘束して正式 `check` PASS のうえ 1 回のみ起動した（旧 2 capsule での起動は 0 回）。
- **ケース・計時・数値・安全結果**:
  - ケース: `balanced512-fixed`, `seed=1`, `T=1024`, `E=512`, `K=640`, `M=2560`, `slots/token=10`（各 expert 20 列）、`warmup=0`, `samples=1`、計 3 dispatch（cold 1 + steady 欄 1 + 検証 replay 1）、worker 上限 60 秒、`PModeTaskLimit=74`。
  - 同期済み op wall: **Cold `187.2162 ms`（`179.23 GFLOP/s`）**、**Steady 欄単発 op `46.5488 ms`（`720.84 GFLOP/s`）**、検証 replay `46.9705 ms`。1 op 論理演算量 `33,554,432,000 FLOP`。
  - プロセス・区間別: Worker wall `1,210 ms`、`main_to_summary 1,148.1497 ms`、Backend setup `144.2065 ms`、Fixture 生成 `424.6557 ms`、Upload `103.2199 ms`、Readback `15.8569 ms`、CPU 参照 `87.1198 ms`。
  - 数値照合: FP64 参照 `1,546 / 1,546` 点一致、全 `26,214,400` 要素有限性確認（不一致 0、非有限 0、sentinel 対象 0、output hash `1cf617311d189595`）。
  - 安全適格化: 新規イベント 0、`safety_hold=0`、性能外乱 0、外部 lease 失効・取消 0、回復監視 `8.715` 秒（連続 3 点 `1.589 / 4.124 / 6.669` 秒）、GPU-host・P-MODE 終了監査 PASS、内部 census 55 モジュール・必須 16 DLL パス一致、`terminal-confirmation` PASS、両 lock 解放。
  - **位置づけ**: `warmup=0, samples=1` の初回単発計測であり、定常性能・再現性・高速化倍率は未評価。`46.5488 ms` は既存方式の基準値である。

---

## 5. `HIP-5C-1` 終了時点の引き継ぎ基準情報（過去時点記録）

> 以下は `HIP-5C-1` 終了時点の過去記録であり、将来の実機再開時に現在値として流用しないこと。

- OS `26300.10248` / boot `73551` / FILETIME `134413751685000000` / LUID `luid_0x00000000_0x0000d876` / PCI `0000:c5:00.0`
- System cursor: `73783` / Application cursor: `48568` / P-MODE: `Performance`
- 後継 EXE: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）
- 次工程: **`HIP-5C-2A`（オフライン静的調査）**。関連評価・消費枠は [AI-AGENT-EVALUATION-20261127.md §41](AI-AGENT-EVALUATION-20261127.md#41-hip-5b-r2f-ahip-5c-1-のエージェント評価2026-12-10) を参照。
