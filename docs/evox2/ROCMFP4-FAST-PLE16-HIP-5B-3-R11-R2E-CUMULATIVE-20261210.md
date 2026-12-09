# HIP-5B-3B-R11A〜R11D-2-R2E 累積記録（2026-12-09〜12-10）

本書は、2026-12-09〜2026-12-10 未明に実施した `HIP-5B-3B-R11A` 〜 `HIP-5B-3B-R11D-2-R2E`（全 13 工程）の累積成果を、一次証跡（共有 handover ZIP 13 件・payload 計 1,909 件）と照合して保存する正本記録である。

- **保存基準 `main` SHA**: `a111fd7d32ad23ac30c894899e129a31c4744535`（Tree: `76b7231717e4db91ef59f39fce01cf3a322cc2ae`）
- **前回保存チェックポイント**: `HIP-5B-3-R11-SAVE-REVIEW-20261208.zip`（`10,009 B`, SHA-256 `e2aadf719ca844d2d93a59bba6cccadeee332a0576ed438cff8b7c2a706f477b`）
- **最新総合判定**: **HOLD**（R2E `small-2-valid` で初の正式 PP-A0 実 GPU 演算・exit 0・保存済み実出力のオフライン 51,200 点一致および 56 module 内部 census を確認したが、worker 退出後の回復中に既存ルールが既知 WER 再掲 27 件を `safety_hold` / `unqualified event` と分類し HOLD。**HIP-5C-1 未開始、PP 高速化効果未実証、TG 直接 dot 既定 OFF・製品未統合**）
- **保存工程の位置づけ**: 本工程（`HIP-5B-3-R12-SAVE`）は累積成果の GitHub 保存のみであり、保存工程の `PASS` と実機適格化の `HOLD` を混同しない。

---

## 1. 一次証跡（共有 handover ZIP 13 件照合結果）

`/srv/evox2-handover/` 配下の 13 件すべてについて、ファイルサイズ、外側 SHA-256、CRC、内部 `SHA256SUMS`（payload 計 1,909 件）、`MANIFEST.json`、配置権限（mode `0640` / group `evox2-handover`）を照合し完全一致を確認した。

| # | 工程 | ZIP ファイル名 | サイズ (B) | 内部件数 | 外側 SHA-256 | 一次判定 |
|---:|---|---|---:|---:|---|---|
| 1 | R11A | `HIP-5B-3B-R11A-REVIEW-20261209.zip` | 181,524 | 49 | `14086a3f6a84176479248264e270553744d850cb874d90218b0ccaf311aa8cc4` | **PASS**（オフライン） |
| 2 | R11B | `HIP-5B-3B-R11B-REVIEW-20261209.zip` | 206,616 | 50 | `731c7e0e850dd95031335b193ee1c4a1ebf537ae46518b5f2081af651e65855e` | **PASS**（オフライン） |
| 3 | R11C | `HIP-5B-3B-R11C-REVIEW-20261209.zip` | 557,673 | 143 | `d97024b2ba91d116c7d14c7b267c1247d275f0065d686da17a721301aae9cd03` | **HOLD**（ビルド・静的 PASS、総合 HOLD） |
| 4 | R11C-R1 | `HIP-5B-3B-R11C-R1-REVIEW-20261209.zip` | 183,127 | 49 | `1ad0cf08144225da271447aea16714228d7bcdd277831bf9acdc4220cdb496d4` | **PASS**（オフライン 22 件） |
| 5 | R11D-1 | `HIP-5B-3B-R11D-1-REVIEW-20261209.zip` | 530,063 | 263 | `a0dba99f66ff0ff9d24ac79e5e316f36a856ff999fc035a4c10dada35999ecbc` | **HOLD**（無害単発 PASS、実切断未実証・競合発見） |
| 6 | R11D-1-R1 | `HIP-5B-3B-R11D-1-R1-REVIEW-20261209.zip` | 311,663 | 218 | `350b2a9ac219835351cb3a300d3a5a239d3c809ebcc97bdccd4085b1ac58bd64` | **PASS**（正常単発・実 SSH 切断試験 PASS、切断 run 判定 HOLD） |
| 7 | R11D-2 | `HIP-5B-3B-R11D-2-REVIEW-20261209.zip` | 294,934 | 116 | `d9a6f36021807d47a674501006b3520255bf2d9dd70e811eb3ee1895a115c802` | **HOLD**（同期 P-MODE 1,047.3 ms 超過） |
| 8 | R11D-2-R1 | `HIP-5B-3B-R11D-2-R1-REVIEW-20261209.zip` | 137,725 | 52 | `c19aa3e878a4411e92908af75b2096bf1e29cc44988d755801f3bc200997e49b` | **HOLD**（同期 P-MODE 1,037.3 ms 再再現） |
| 9 | R11D-2-R2A | `HIP-5B-3B-R11D-2-R2A-REVIEW-20261209.zip` | 162,745 | 39 | `502f9f4cc9d2e46c4704e42ec08b1b80c241cb5b61bb796470473ab3fe47e3a2` | **PASS**（案 B オフライン新規 16 件） |
| 10 | R11D-2-R2B | `HIP-5B-3B-R11D-2-R2B-REVIEW-20261209.zip` | 536,371 | 333 | `7143924a4b6d164ead0dcb189ea4d829ec25c55509458796fae30581499265ab` | **HOLD**（B3-2/SSH 切断 PASS、pin 検証中欠測 4,620 ms） |
| 11 | R11D-2-R2C | `HIP-5B-3B-R11D-2-R2C-REVIEW-20261210.zip` | 321,038 | 180 | `15f7837847359e64aed31ef6a623e3cdc79214da3156ae36d7784e71cf1e5075` | **HOLD**（再取得中の native RAM 未処理） |
| 12 | R11D-2-R2D | `HIP-5B-3B-R11D-2-R2D-REVIEW-20261210.zip` | 392,416 | 226 | `5e61823cd0c2f13d5e197f8ad3563e0fc236a652ca66b4023a7053cbf8c34fb7` | **HOLD**（probe JSON 整数 FILETIME 拒否） |
| 13 | R11D-2-R2E | `HIP-5B-3B-R11D-2-R2E-REVIEW-20261210.zip` | 374,271 | 191 | `3cce4cf9630a6d10d30a55565b17d03ee1420d9583319fa13b0af649563982a7` | **HOLD**（初 PP-A0 実 GPU 演算 exit 0・回復中 WER `unqualified event`） |

---

## 2. 工程別の累積結果

### 2.1 R11A：内部 DLL 採取（オフライン PASS）

- C++ 内部 census（`internal-census-v1`）および `PinnedFileGuard` を `pp-source/`（`gpu.cpp` / `report.cpp` 等）に実装。
- QPC による `validate` / `capture` / `teardown` 境界、必須 h3n 11 DLL と外部 CRT/UCRT/OpenMP 5 DLL の照合を既存演算タイマー外で実行。
- C++ 単体 9 件、内部証跡 43 件、既存関連回帰がオフライン PASS。

### 2.2 R11B：SSH 切断対策（オフライン PASS）

- 通常権限 `evox2-runner` による Windows 側単発監督の独立起動（`CreateProcessW`、breakaway 試行）を実装。
- 外側 lease 更新 `1,000 ms`・失効 `5,000 ms`、外側制御喪失と真の内部 pipe EOF の分離、異常時 HOLD・両 lock 保全・元 30 秒窓内の回復 3 点を実装。
- 新規 19 件がオフライン PASS。

### 2.3 R11C / R11C-R1：後継 EXE ビルドと終端契約（R11C HOLD → R11C-R1 オフライン PASS）

- **R11C**: 後継 EXE `evox2-pp-a0.exe`（`162,304 B`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）を Windows でビルド（コンパイル 6.008 秒）。PE32+ x64・直接 HIP import なし等の静的検査 PASS。ただし connector 終端失敗時に R1 が admission lock を解放済みとなる競合により総合 HOLD。
- **R11C-R1**: 終端判定の一元化、`candidate_pass`、connector 正式判定、両 lock の解放責任、実制御 challenge/ACK を実装し、オフライン 22 件 PASS（旧 fixture の契約差は区別して記録）。

### 2.4 R11D-1 / R11D-1-R1：無害実機試験と実 SSH 切断試験（R11D-1 HOLD → R11D-1-R1 PASS）

- **R11D-1**: Windows PowerShell 標準入力の Win32 `ReadFile` 経路および `File.Replace` の `NullString` 対応を実装。無害 worker 正常単発・無害 loader・内部 census が PASS。ただし実 SSH 切断は未実証であり、最終 lease poll と outcome 公開境界の競合を追加発見して HOLD。
- **R11D-1-R1**: 運用者承認の終端契約（固定 lease 期限内の候補公開と revoke 再確認、候補ハッシュ・identity・run ID 拘束の `terminal-confirmation`、確定前異常時の両 lock 保全）を実装。
  - 正常単発 PASS。
  - 実 SSH 切断試験 PASS（切断 run の正式判定は期待どおり **HOLD**）：最終 lease 発行から `1,028 ms` で revoke、1 ms 後に stop latch、その `37 ms` 後に worker 退出。回復 3 点は退出後 `866 / 3,423 / 5,969 ms`、終了監査 `6,484 ms`、`recover` の証跡不変。
  - *(注)* 実切断では revoke 経路が成立。通知不達時の期限満了はオフライン証跡であり実機確認済みとは扱わない。

### 2.5 R11D-2 / R11D-2-R1：案 A の構造的限界確認（HOLD）

- R11D-2（タスク要求→新規結果 `1,047.3044 ms`、GPU host 合成幅 `1,139 ms`）および R11D-2-R1（`1,037.3035 ms`、合成幅 `1,125 ms`）の双方で、案 A の既存高速化処理を維持したまま同期 P-MODE 取得が GPU の `1,000 ms` 条件に抵触（native PDH は両方 `4 ms`、GPU なしでも再現）。GPU probe と PP-A0 起動は各 0 回。

### 2.6 R11D-2-R2A / R2B：案 B 導入と B3-2・SSH 切断実機 PASS（R2B 正式単発 HOLD）

- **正式承認済み案 B 契約**:
  - GPU 周期 `1,400 ms`、GPU 応答期限・合成幅 `1,000 ms`。
  - P-MODE 独立単一フライト（周期 `1,400 ms`、応答期限・合成幅 `2,500 ms`）。
  - 双方鮮度 `4,500 ms`、`WRITE_AGE 250 ms`、既設 `\Evox2\PModeProbe` タスク（毎回新規結果、Method 2、Performance、初回直接 WMI 確認後 `ScheduledTaskOnly`）。
  - 起動時・終了時固定監査、初回新鮮 Performance 成立前の worker 起動禁止、観測元時刻から鮮度判定、GPU 更新による P-MODE 鮮度延長禁止。
  - *(注)* `4,525 ms` は設計周期に基づく検出時間であり OS 実行遅延を含む絶対保証ではない。一時的な P-MODE 変化と復帰、保護対象変更と復元の未検知リスクは運用者承認済み。
- **R2A**: オフライン新規 16 件 PASS（独立再実行には R11C の `tests/fixtures/recovery.json` が必要）。
- **R2B**: 終了監査保存失敗時の誤 PASS と最終 P-MODE 受理直後の追加要求を限定修正。Windows 実機で GPU なし独立観測 3 点（GPU host `48/3/3 ms`、P-MODE `1,298/1,014/1,005 ms`）、無害 worker 正常単発、案 B 込み実 SSH 切断・停止・回復、B3-2 実 GPU probe 3 起動（GPU 合成幅 `235/166/172 ms`、回復 `2.516/5.043/7.569 秒`、両 observer 終了監査）が PASS。ただし正式 `small-2-valid` は pin 検証中の observer 監視欠測 `4,620 ms` で HOLD（worker 起動 0 回）。

### 2.7 R11D-2-R2C / R2D：pin 検証中監視継続・native RAM 処理修正（HOLD）

- **R2C**: reserved 前の observer 監視継続を実装し、正式 pin 検証 `4,556 ms`・無演算最大採取間隔 `261 ms`・正式単発最大 `350 ms` を達成。ただし予約後の同期再取得中に native RAM 観測が処理されず `1,000 ms` 鮮度違反で HOLD（無演算ハーネスに native RAM が含まれていなかった試験範囲の不足も記録）。
- **R2D**: 同一 `Tail` を利用して再取得中も native RAM を処理するよう修正（正式 pin 検証 `4,404 ms`、P-MODE 再取得受理 `1,109 ms`、native RAM 5 点の最大処理 age `52 ms`、無演算最大採取間隔 `336 ms`）。正式 GPU probe が初起動したが、probe JSON の整数 Creation FILETIME を文字列限定の正式 connector が拒否し HOLD（PID と FILETIME 実値は所有 handle と一致、PP-A0 worker 起動 0 回）。

### 2.8 R11D-2-R2E：初の正式 PP-A0 実 GPU 演算（総合 HOLD）

- **FILETIME 型契約の限定修正（PASS）**: `connect.py` の GPU probe 境界（`WindowsSources.once_result()`）に限定して正確な JSON 整数 uint64 または既存十進整数文字列を受理し、所有 handle の PID/FILETIME 完全一致を維持（1 tick 差・float 等を拒否、共通 FILETIME 契約は不変）。保存済み実応答と明示した合成入力により正式 Gate・mock worker 起動境界まで統合検証（R2D 回帰 40 + R2E 14 = 54 件、終端 12 件 PASS）、Windows 正式 `check` PASS。
- **正式 `small-2-valid`（`r11d2r2e-small-2-valid`）**:
  - 条件: seed 1, T=2, E=32, 1 op, device `504,684,960 B`, host `202,461,096 B`, charge `707,146,056 B`, worker 上限 60 秒。
  - 実行結果: launcher 1 回（exit 1）、GPU probe 2 回（両方 exit 0・所有 handle 解放）、**PP-A0 worker 1 回（exit 0, wall `548 ms`, `main_to_summary_ms` `453.9353 ms`）**、管理側最大採取間隔 `270 ms`、外側 lease 正常（最終 seq 11）。
  - **保存済み実出力のオフライン数値照合**: `51,200 / 51,200` 点一致（mismatch `0`, nonfinite `0`, max abs `0.0232696533203125`, max bound fraction `0.005754564664688727`, backend `ROCm0`）。
  - **内部 census**: 56 modules、runtime DLL 11 本と外部依存 DLL 5 本の承認済みパス一致、2 パス列挙、PID `6832`・Creation FILETIME・QPC 境界（`capture_ms` `0.081 ms`）照合、sidecar SHA-256 `09d5717f4a257f504e7c2bdb54e9182d83231d6b9c024d1c109ef93950e4ede3`。
  - **総合 HOLD 理由（`unqualified event`）**: 正式 run 内の census 監査と終端 guard 再照合には未到達（`internal_census_verified=false`、オフライン照合を正式 PASS へ昇格しない）。worker 退出後の回復中に Application `48293`–`48319`（WER 27 件）を既存ルールが `safety_hold` と分類し停止。回復成功 0 点、GPU host 終了監査成立・P-MODE 終了監査未成立、正式 `terminal-confirmation` 未成立。両 lock 保全、`recover` 2 回で 63 ファイル不変、対象残留なし、追加起動 0 回。HIP-5C-1 未開始。

---

## 3. WER 再掲の記録と次工程の未承認方針候補

- R2E の新 Application RecordID `48293`–`48331`（計 39 件、うち初回停止を発生させた応答範囲は `48293`–`48319` の 27 件、最終取得 39 件、新規 System 差分 0 件）は、保存済み R3B 旧 Application `47400`–`47438` と全 39 件で `ReportId`、`StorePath`、事象種別、P1 が一致した（内訳: `LiveKernelEvent` 33 件、`BlueScreen` 5 件、`AppTermFailureEvent` 1 件）。
- これは過去 boot に同一レポートが存在したことの裏付けであり、`Report.wer` 上の原発生 FILETIME を全件再取得したわけではない。新 RecordID の個別処置は未承認であり、R2E の `HOLD` は変更しない。
- **次工程候補（未実装・未承認の安全契約変更候補、既存 `events.py` 無変更）**:
  - 過去の照合済みレポートを固定リスト化し、`ReportId`・`StorePath`・事象種別・P1 等の厳密一致、boot 前存在根拠、新規 RecordID でも既知の同一報告であることの確認を満たす事前承認済み既知 WER 再掲を限定分類する方針（一致した再掲の生証跡を保存）。
  - 未知、欠測、不一致、矛盾、新規 GPU 障害等は従来どおり `HOLD`。`EventID 1001` や `LiveKernelEvent` の一律許容は禁止。計測中の WER 処理は性能外乱として別評価する。
  - 必要な管理者による読み取り専用 WER 確認は、既存証跡で解決できない対象に限定し、WER キュー削除や設定変更は行わない。

---

## 4. Windows Update・RAMMap 環境変化（運用者報告）

- 2026-12-09 の Windows Update 適用: `KB5135566`（Windows 累積セキュリティ更新）、`KB5137299`（.NET Framework 累積更新）、OS build `26300.10075` → `26300.10248`。
- 初回更新後再起動後、通常 `16–17%` のアイドル時メモリ使用率が `25–26%` へ増加（タスクマネージャ: 使用中 `8.2 GB`、利用可能 `23.4 GB`、コミット `9/128 GB`、キャッシュ `15.6 GB`、圧縮 `0 MB`、ページプール `1.0 GB`、非ページプール `1.2 GB`、ハードウェア予約済み `96.4 GB`、CPU 約 `1%`、GPU `0%`、検索グループ 7 プロセス計 `158.5 MB`、WebView2 5 プロセス計約 `78 MB`）。WebView2 のみでは数 GiB の増加を説明できず、特定プロセスの大規模消費もなし。
- R2A オフライン作業中の追加再起動で使用率 `18%` へ低下。RAMMap `Active` 列の減少約 `2.285 GiB`（`8,270,320 → 5,874,468 KiB`）のうち、`Metafile`（`1,438,468 → 265,704 KiB`）、`Paged Pool`（`995,032 → 336,640 KiB`）、`Nonpaged Pool`（`1,375,388 → 865,388 KiB`）の 3 項目で減少の約 `97.7%` を説明できる（`Process Private` `1,836,836 → 1,801,816 KiB`、`Driver Locked` `692,868 → 692,468 KiB`、`System PTE` `648,824 → 648,624 KiB`）。
- Windows Update 後処理の残留が原因だった可能性はあるが因果関係未確定。追加再起動後も P-MODE 取得は 1 秒程度かかっており、メモリ増加と P-MODE 遅延を同一原因とする根拠は不足（再起動後の案 A 比較診断は省略、R8 PowerShell 異常消費とは別の観測事象として記録）。

---

## 5. 固定実機成果物と次回再開情報

- **R9 保全対象**: `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`（`147,456 B`, SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`）
- **後継 EXE**: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（`162,304 B`, SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`）
- **固定 read-only GPU probe**: `200,192 B`, SHA-256 `e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49`
- **最新正式候補**: `C:\llama-build\automation\d53r11d2r2e\candidate-source`
- **R2E 正式 HOLD root**: `C:\llama-build\automation\d53r11d2r2e\small-2-valid`（両 lock と全旧 HOLD を保全）
- **最新確認済み実機情報**: OS `26300.10248` / boot RecordID `73337`（FILETIME `134413002185000000`）/ DXGI LUID `luid_0x00000000_0x0000d831` / Radeon 8060S / PCI `0000:c5:00.0` / `gfx1151` / UMA `96 GiB` / driver `32.0.32029.2010` / System カーソル `73526` / Application カーソル `48331`。次回開始時は現在値を再確認し、boot 変化時に旧 binding・カーソル・承認を無条件に流用しない。
- **次工程候補**:
  1. `R11D-2-R2F-A`: Neon Medium による既知 WER 再掲の限定分類設計・実装・オフライン検証。
  2. `R11D-2-R2F-B`: Codex による正式採用承認・Windows 確認・`small-2-valid` 再検証。
  3. `small-2-valid` 総合 PASS 後、`HIP-5C-1` 初回性能計測（参考計画: `balanced512-fixed`, T=1024, E=512, warmup 0, samples 1, 計画 2 op, device `1,186,283,776 B`, host `339,935,272 B`, charge `1,526,219,048 B`, worker 期限 60 秒仮置き, PModeTaskLimit 74/最大 96、性能実施・効果は未実証）。
