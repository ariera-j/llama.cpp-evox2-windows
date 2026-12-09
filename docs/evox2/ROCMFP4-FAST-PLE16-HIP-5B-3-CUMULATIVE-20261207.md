# ROCmFP4 FAST PLE16 HIP-5B-3 累積記録（2026-12-07）

HIP-5B-3A から HIP-5B-3B-R9 までの累積成果、検証結果、失敗事例、Antigravity Opus による R3 独立調査、手動残留解消、R8 停止中の PowerShell 異常メモリ消費に関する証跡、および R9 独立 EXE の固定情報を保存する。

- **保存基準日**: `2026-12-07`（`HIP-5B-3-SAVE` 基準 `3a49cad66f5e74b0e0199a852da879e1cff8504e`、続く `HIP-5B-3-R10-SAVE` 基準 `3f935bb03cc61185d324e652bee805c72b84543c` / Tree `2ff591759a3b48270097efaad5462db2c832f97c`）
- **HIP-2/3 累積実装 SHA**: `ce6ce3646d7da98b028447b8f42697c78f26f897`
- **固定製品ブランチ SHA**: `a650d641ee99198543697e1e3913c593059721f7`
- **保存範囲**: 文書整理・ソース/スクリプト保存・整合性検証・GPU 観測設計の読み取り専用再評価のみ。新規ツール実装、実機試験、GPU 起動、性能計測は未実施。

> **重要境界の明記**:
> - R9 の PP-A0 独立 EXE は**ビルドおよび静的検査のみ PASS**であり、**PP-A0 独立 EXE は未起動（0 回）・実効 DLL と数値照合は未実施**である。
> - R10A-R2 は GPU 観測を合成入力とした非 GPU 実機試験の **`PASS_LIMITED`**、R10B-R2 は単発 GPU probe PASS・B3-2 反復 HOLD の **総合 `HOLD`** であり、**HIP-5C 開始不可**・**PP 高速化効果は未実証**である。
> - 保存する R10B-R2 最終 `candidate-source` は **PP-A0 用 connector への最終配線が未適用** であり、適格化済み実装ではない。
> - **TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT=1`）は引き続き既定 OFF**、**製品版（`a650d641ee99198543697e1e3913c593059721f7`）への統合は未実施**である。
> - 過去の公式 `HOLD` 判定（3A/3A-R1, 3B, R1〜R8, R10A, R10A-R1, R10B, R10B-R1, R10B-R2 等）は履歴として保全し、根拠なく変更しない。
> - R8 停止中の PowerShell 異常メモリ消費（Application 47202 `RADAR_PRE_LEAK_64`）は R8 の ABI 正規表現処理が有力な原因候補だが**根本原因は未確定**である（R9 および現行 live 候補から当該処理は除外済み）。

---

## 1. 一次証跡（共有 handover ZIP 照合結果）

`/srv/evox2-handover` 上の原レビュー ZIP 12 件をワークスペースにコピーし、外側 SHA-256・権限・内部 `SHA256SUMS` の整合性を照合した（全件 PASS）。

| 工程 | 原 ZIP ファイル名 | サイズ (B) | mode | SHA-256 | 収録項目 (`SHA256SUMS`) |
|---|---|---:|---|---|---:|
| HIP-5B-3A | `HIP-5B-3A-PP-A0-LIVE-ADAPTER-REVIEW-20261206.zip` | 109,030 | 0640 | `6d04329ec83016b5c3b68c5616ae925432ebb1a3cbfe77c23f475c20ef41a697` | 40/40 OK |
| HIP-5B-3A-R1 | `HIP-5B-3A-R1-PP-A0-LIVE-ADAPTER-REVIEW-20261206.zip` | 144,056 | 0640 | `1d3a85e7767093abe79fda4df19767d0006842ef27c52ae392864d42d1c73f7e` | 47/47 OK |
| HIP-5B-3B | `HIP-5B-3B-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 38,846 | 0640 | `4e2b84d40667b8ff524a0473e5844fea381c06828ab78bc2e20351cbf2135ee7` | 54/54 OK |
| HIP-5B-3B-R1 | `HIP-5B-3B-R1-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 31,728 | 0640 | `008507222e3a42e945f45b1830aee8cff22df95e5fb6d3650b2515ebbfcecd41` | 16/16 OK |
| HIP-5B-3B-R2 | `HIP-5B-3B-R2-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 53,158 | 0640 | `15f2ee658e5e55851fee20bc5d895ccec98a876dfd692cf5960245a68d1b0b56` | 22/22 OK |
| HIP-5B-3B-R3 | `HIP-5B-3B-R3-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 99,267 | 0640 | `be6df47f49f2c540d968b4d2c8bd914cd7d78b9450356c56398ca954606a376d` | 31/31 OK |
| HIP-5B-3B-R4 | `HIP-5B-3B-R4-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 66,700 | 0640 | `f0d3777c867c8a9b84d4ef181ce66ff14bff2d443df88003d9f4536293436e1b` | 45/45 OK |
| HIP-5B-3B-R5 | `HIP-5B-3B-R5-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 75,018 | 0640 | `c8f6ca06f0be49d9409f12f31671ff9ab5e897812c33aabfa411066f2fc97353` | 89/89 OK |
| HIP-5B-3B-R6 | `HIP-5B-3B-R6-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 173,078 | 0640 | `a5d3af2f3ec0604b10902f2a17896d3ca1eeba1952c3105a50682759a230e63c` | 126/126 OK |
| HIP-5B-3B-R7 | `HIP-5B-3B-R7-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 187,517 | 0640 | `ff85af66a53ba5aea35d1f7ebbc8dd4d70f0b89e402fd8ee531145c1349b7868` | 104/104 OK |
| HIP-5B-3B-R8 | `HIP-5B-3B-R8-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip` | 403,020 | 0640 | `01d96e99b561813e295d8ed9989ecc79a5314a835cc638fe495e6949f5bc7b5d` | 233/233 OK |
| HIP-5B-3B-R9 | `HIP-5B-3B-R9-WINDOWS-BUILD-REVIEW-20261207.zip` | 368,316 | 0640 | `7cbd80a962c169deb93614641630be70cfdadcbb0c7acc05d0e06643c4692371` | 186/186 OK（`SHA256SUMS` 含め総 187 ファイル） |

---

## 2. 工程別累積結果（HIP-5B-3A 〜 HIP-5B-3B-R9）

各工程の判定は一次証跡（各レビュー ZIP 内の `*-REPORT.md` および `COMMANDS.md`）に基づく。承認回数・実行時間等で一次証跡に記載のない項目は「未確認」と区別する。

| 工程 | 公式判定 | 実施内容・変更点・根拠 | 発見した問題と対策 | 実証済み / 未実証 | 実行・承認・SSH/SCP（一次証跡確認分） |
|---|---|---|---|---|---|
| **3A** | **Windows live 採用 HOLD** | ThinkPad 上で `Observe-PpPresence.ps1`、`Read-PpGpuHost.ps1`、`adapters.py`、`connect.py`、`transport.py` を作成。R1 回帰 76 PASS / 1 SKIP（非公開 XML 依存）、補助 12 PASS、新規接続・故障注入 19 PASS。 | native RAM 採取と finish 閉鎖の間の競合余地、および run-root ロック未導入を独立レビューで指摘。 | オフライン接続 19 PASS、R1 76 PASS / 1 SKIP。Windows 実機観測・ビルド・GPU は未実施。 | SSH 0 / SCP 0。承認回数・実行時間はレポート未記載（未確認）。 |
| **3A-R1** | **Windows live 採用 HOLD**（オフライン PASS） | `r1/run_pp.py` と `live/connect.py` を修正。RAM API 取得〜公開と回復窓閉鎖を mutex 同期（容量 8 メールボックス・100 ms 同期・30 秒窓内再取得）、run-root 排他ロックを導入。R1 76 PASS / 1 SKIP、接続 19 + 追加 22 = 41 PASS、補助 12 PASS。 | 3A の RAM/finish 競合と接続排他を解消。ただし RAM 取得失敗・順序はモック。 | オフライン 41 PASS / 補助 12 PASS。Windows 実機競合・実周期・GPU・ビルドは未実証。 | SSH 0 / SCP 0。共有配置のみ sandbox 承認。 |
| **3B** | **HOLD**（B1 preflight 停止） | B0（入力照合・R1 76 PASS / 1 SKIP・接続 41 PASS 31.879 秒・補助 12 PASS）は PASS。B1 でディスプレイクラス配下の保護キー列挙にアクセス拒否（PS exit 1, stdout 0 B）。B2〜B6 は SKIP。 | レジストリ列挙のアクセス拒否。再開候補として `Win32_VideoController` 等の経路を提案。 | B0 のみ PASS。B1 以降の実機適格化は未成立。 | SSH 2 / SCP 0 / 手動承認要求 0。 |
| **3B-R1** | **B1 HOLD**（CIM タイムアウト） | `Win32_VideoController`（3,185 ms）と `Win32_Process`（3,017 ms）の CIM 照会がともに `HRESULT 0x40004` でタイムアウト（gate=false, exit 23）。boot 71899、P-MODE Performance、RAM 25.90 GiB 等は取得。 | CIM 依存のタイムアウト、および SSH 外側コマンドでの `Stop` 引用符欠落による起動時エラー 1 件。 | B0 再利用 PASS。UMA・残留プロセス確認・B2〜B6 は未完了。 | SSH 1 / SCP 0 / 共有配置承認 1（実機操作承認 0）。 |
| **3B-R2** | **B1a-2 HOLD** | 非 CIM 経路で Radeon 8060S / driver `32.0.32029.2010` / UMA 96 GiB を確認（B1a-1 PASS）。無害 CPU 試験子は exit 0・終了後不在だったが同一性判定が HOLD（process classifier オフライン 8 PASS）。 | 非 CIM による GPU・UMA 確認成功。無害 CPU 子の同一性判定失敗の原因は R2 時点では比較値未保存のため未特定。 | 非 CIM GPU/UMA 読取り実証。B1b/B1c・B2〜B6 は未実施。 | SSH 1 / SCP 0 / 共有配置承認 1。 |
| **3B-R3** | **B1a-2 HOLD**（時計再現＋SSH タイムアウト） | 診断 run で低精度時計（`GetSystemTimeAsFileTime`）が子 Creation FILETIME より `106,915 × 100 ns` 遅れ、同一性判定に失敗する機序を実機再現（exit 23）。高精度時計（`GetSystemTimePreciseAsFileTime`）へ切替えた run は外側 SSH 65 秒制限で exit 124・stdout 0 B。 | ①低精度時計の遅れ→高精度時計切替＋オフライン 16 件 PASS。②高精度 run の SSH タイムアウト→原因未確定（Antigravity Opus へ独立調査依頼）。 | 低精度時計による拒否機序を実機実証。高精度 run の実機開始・判定・解放は未確認。 | SSH 2 / SCP 0 / 共有配置承認 1。 |
| **Opus 調査** | **原因調査完了**（2026-12-06） | Antigravity（Claude Opus 5.5 Medium）が R3 ZIP を静的検証・モック実験。時計切替は原因から除外し、**最有力仮説を `[Console]::In.ReadToEnd()` の stdin EOF 待ち（H1）**と判断。1 行 base64 `ReadLine` 方式等を提案。 | R1〜R12 の指摘（EOF 依存、BOOT マーカー不在、リモート自己期限不在、git 無期限、部分出力破棄等）を文書化。 | 静的検証・Linux モックのみ。実機イベントログ・実 SSH コマンド行は未提供（後続 R4 で復元）。 | EVO-X2 SSH/SCP 0 / 共有 ZIP `cp` 承認 2（うち 1 回キャンセル・1 回承認）。 |
| **3B-R4** | **R4-D HOLD**（回復未確認） | R3 実行コマンド復元（通常ファイルリダイレクトでありローカルパイプ閉鎖漏れではないことを確認）。Opus 指摘の 1 行 base64 `ReadLine`＋`BOOT`＋C# Timer watchdog 候補を作成（オフライン 19 PASS）。しかし実機回復照会が stdout 0 B（0.467 秒, exit 0）で判定不能のため STOP。 | R4-D 回復照会の複数行引数解釈による欠測。 | オフライン 19 PASS、最小接続（0.316 秒, Windows 26300.10075）のみ。R4-E1〜E3・B1b〜B6 は SKIP。 | SSH 2 / SCP 0 / 共有配置承認 1。 |
| **3B-R5** | **B1 PASS / B2 HOLD** | 運用者による手動残留解消（20:04:54 JST）を受け、**SCP 配置＋`-File` 実行経路**を確立。回復 PASS、高精度 B1a-2 PASS（PID 12756）、非 CIM 全体 preflight PASS。B2 は 32 サンプル・欠測 0・1 秒 freshness PASS だったが、capture 間隔 p95 `252 ms`・max `262 ms`（9/31 区間が 250 ms 超）で HOLD。 | 250 ms 目標に対する 9/31 区間超過（実測 min 238 / p50 250 / p95 252 / max 262 ms）。 | SCP 経路・回復・高精度 reader・非 CIM preflight を実機実証。B3〜B6 は SKIP。 | SSH 8 / SCP 6 / 共有配置承認 1。 |
| **3B-R6** | **B2 限定 PASS / B3-1 PASS** | R5 原フレーム 32 件を新基準（300 ms 以下 / age 1,000 ms 未満）で再評価し `PASS_LIMITED`。B3-1 非 CIM preflight PASS（初回旧パス不一致 HOLD を保持後、新規 `d53r6c` で PASS）。B3-1 単発 GPU 読取り PASS（336.8494 ms, exit 0, LUID `luid_0x00000000_0x0000d86c`, 回復 3 点成立）。 | B3-1 で DXGI/WDDM/SetupAPI/HIP/PDH の同一アダプター対応を実機確認。R5 の B2 HOLD 履歴は保全。 | B2 限定 PASS、B3-1 単発 GPU 読取り PASS。B3-2 反復・B4〜B6 は未実施。 | SSH 14 / SCP 6 / 共有配置承認 1（Windows 操作承認 0）。 |
| **3B-R7** | **B3-2 HOLD** | 非 CIM preflight（`d53r7a`）PASS。B3-2 GPU probe 1 回目（PID 6712）で元 handle exit 0・Creation FILETIME 一致を確認したが、handle 閉鎖直後の `OpenProcess` ベース PID 不在チェックが `absent=false` を返し HOLD（2 回目以降は起動せず）。GPU host reader は 2 件目途中で EOF 後 1 秒待機超過により強制終了。 | handle 閉鎖直後の `OpenProcess` 戻り値・Win32 error・signal 状態が未保存で直後状態を特定不能。 | preflight PASS。B3-2 合成フレーム適格化 0 件、B4〜B6 は SKIP。 | SSH 7 / SCP 4 / 共有配置承認 1。 |
| **3B-R8** | **回復 PASS / B5 静的照合 / B6 HOLD** | 回復 PASS（初回 PID 番号衝突 `conhost` HOLD を保持し、`d53r8b` で Creation FILETIME 照合により回復 PASS）。B5 は h3n 261 ファイル・header 3・import lib 2・39 API・`ggml_backend_init` を静的照合（OpenMP DLL 実効解決先・worker module は保留）。B6 は SDK `bcrypt.lib` 絶対パス指定後に dumpbin 依存ログ保存まで進んだが、`-###` ログ作成前に **SSH 230 秒期限でタイムアウト（HOLD）**。終了後スナップショット（13:46:32Z）で `powershell.exe` PID 5404（親 10508）の生存を確認。 | ①PID 番号再利用問題→Creation FILETIME 照合。②SDK パス問題→絶対パス指定。③SSH 230 秒タイムアウト（PowerShell ABI 正規表現処理の停滞疑い）。 | 実機回復・B5 静的 ABI 照合を実証。B6 dry-run/compile/link・host timing・B3-2・B4 は未完了。 | SSH 16 / SCP 10 / 共有配置承認 1。 |
| **3B-R9** | **PP-A0 独立 EXE ビルド・静的検査 PASS** | R8 の PowerShell ABI 正規表現を削除し、R8 の静的 ABI 判定を再利用する簡素化 `build.ps1` でビルド。初回 2 回の PID 番号衝突 HOLD を保持し、`d53r9c` で preflight PASS。回復で Application 47202 を検出し HOLD 後に運用者承認を得て回復再確認 PASS。dry-run PASS（1,498.68 ms）、コンパイル・リンク PASS（6,070.79 ms）、PE32+ x64・import/dependents 14 件・直接 HIP import なしを静的確認。 | Application 47202（`RADAR_PRE_LEAK_64` / `powershell.exe`）検出→運用者による R8 履歴確定承認後に回復再確認 PASS。 | 独立 EXE ビルド・PE 静的検査 PASS。**EXE 起動・実機適格化・GPU 演算・性能計測は未実施（0 回）**。 | SSH 15 / SCP 11 / イベント処置運用者確認 1・共有配置承認 1（Windows 操作承認 0）。ビルド時間 6,070.7946 ms。 |

---

## 3. Antigravity Opus による R3 独立調査の整理

- **作成者・日時**: Antigravity（Claude Opus 5.5 Medium）、2026-12-06 JST
- **保存先**: [REPORT.md](../../tools/evox2/experiments/hip-5/windows-live-build/history/antigravity-r3-investigation/REPORT.md)（原本 `/srv/evox2-handover/REPORT.md` と同一内容）
- **主要な結論**:
  1. **時計切替（coarse→precise）は SSH タイムアウトの原因ではない可能性が高い**: stdout 0 byte だった `PARSED_ASCII_BODY` は第 2 本文（Python）到達前の第 1 本文直後に出力される上、診断 run でも `GetSystemTimePreciseAsFileTime` を既に毎回呼んでいた。
  2. **最有力仮説（H1）は `[Console]::In.ReadToEnd()` による stdin EOF 待ち**: プロジェクト内の前例（HIP-2E-3A）と同様に 1 行 base64 `ReadLine` 方式で回避可能。
  3. **R3 時点では未確定**: 実 SSH コマンド行・ローカル捕捉方法・イベントログが R3 ZIP に未収録のため、H2（認証・セッション・プロセス生成停滞）、H3（PS 起動・AMSI 停滞）、H4（ローカル捕捉欠落）は当時反証未了だった（その後 R4 でローカル側が通常ファイルリダイレクトであり H1(b)/H4 は非該当と確認されたが、H1(a)/H2/H3 自体は未確定のまま SCP＋`-File` 方式へ移行）。
- **主な設計指摘（R1〜R12）**:
  - **R1（高）**: `[Console]::In.ReadToEnd()` の EOF 依存 → `ReadLine` 方式への移行。
  - **R2（高・診断性）**: stdin 読取前マーカー（`BOOT $PID` 等）と受信バイト数/SHA 出力の欠如。
  - **R3（中）**: リモート側の自己期限・watchdog の不在（外側 ssh kill 後の孤立リスク）。
  - **R4（中）**: 第 1 本文 `& git` 呼び出しの無期限待機。
  - **R5（中）**: `Read-NativeProcess` のタイムアウト/例外時に取得済み stdout/stderr を破棄する問題。
  - **R6〜R9（低）**: PS5.1 tree kill 欠如（Job Object 未使用）、`Process.Start` による pipe handle 継承、`child.wait` タイムアウト時の `original_handle.Close()` 漏れ、過去 run 自分のツール残留が `other` 分類になり HOLD にならない問題。

---

## 4. 手動による残留プロセス解消の記録（R5 開始前）

R5 報告書（[OPERATOR-RECOVERY.md](../../tools/evox2/experiments/hip-5/windows-live-build/history/R5-OPERATOR-RECOVERY.md)）に保存された一次事実：
- **確認時刻**: 2026-12-06 20:04:54 JST（運用者によるローカル PowerShell 照会、各 SessionId 0）
- **残留プロセス**:
  - `cmd.exe` (PID `9336`, PPID `3160`)
  - `conhost.exe` (PID `18256`, PPID `9336`)
  - `powershell.exe` (PID `3572`, PPID `9336`) — 起動 argv は旧 R3 の `Console.In.ReadToEnd` 方式と一致
- **解消**: 管理者が PID `3572` のみを停止し、その後 3 PID とも `Get-Process` で 0 件を確認。R5 Recovery でも boot 71899 下で旧 3 PID の不在を確認。

---

## 5. PowerShell 異常メモリ消費と未解決事項（重要）

本件は**原因未確定**の未解決事項であり、次工程 `HIP-5B-3B-R10A` における最優先の安全確認対象である。ユーザー報告とログから直接確認できる事実を厳格に区別する。

### 5.1 ログ・一次証跡から直接確認できる事実

1. **Application 47202 の原イベント（R9 `event-raw.json` / `wer-review.json`）**:
   - `Channel`: `Application` / `EventRecordID`: `47202` / `Provider`: `Windows Error Reporting` / `EventID`: `1001` / `Level`: `4`
   - `TimeCreated SystemTime`: `2026-12-06T13:42:46.6469934Z`（**2026-12-06 22:42:46.646 JST**）
   - `EventName`: `RADAR_PRE_LEAK_64`
   - `P1`: `powershell.exe` / `P2`: `10.0.26100.10068` / `P3`: `10.0.26300.2.0.0`
   - `Execution ProcessID`: `10940`, `ThreadID`: `8440`（WER 報告側の実行プロセスであり、対象 `powershell.exe` の PID ではない）
   - `Report Id`: `bacc7dbf-ba61-4761-92e8-e1bb862a9dcf` / `Fault bucket`: `2286042536997584024` (`type 5`)
   - **未記録項目**: 対象 `powershell.exe` の **PID、親子関係、Private Bytes、Working Set、Commit、プロセス数、停止時刻** は原イベント XML に記録されていない。
2. **R8 ビルド停止時の観測時刻との関係**:
   - R8 の `build-final` は SSH 230 秒タイムアウト（HOLD）となった。
   - 終了後スナップショット（`2026-12-06T13:46:32.9767390Z` = **22:46:32 JST**、`build-status.stdout`）では、`powershell.exe` PID `5404`（親 `10508`, Creation FILETIME `134410381228701617`）が生存しており、全プロセス数は 178 であった。
   - Application 47202 の記録時刻（`13:42:46Z` / `22:42:46 JST`）は R8 のビルド停止中と時間的に重なるが、**47202 が対象とした `powershell.exe` が PID 5404 と同一か別プロセスかは、原証跡からは確定できない**。
3. **R9 での扱い**:
   - R9 の初回回復監査は 47202 を既存分類で `safety_hold`（exit 23）とした。その後、運用者が「確認済みの R8 履歴」として扱うことを承認し（`wer-review.json`）、System 72159 / Application 47208 からの新規差分 0 件を確認して R9 ビルドへ進んだ（R9 時点の空き RAM は約 29.6 GiB / 33.98 GiB、Commit 約 8.25 GiB、PID 5404/10508 不在）。

### 5.2 ユーザー報告（ログ外の運用者観測）

- R8 停止中の 2026-12-06 22:42:46 JST 頃に、ユーザーがタスクマネージャ上で異常なメモリ使用状況を確認した。
- 手動による残留解消後、メモリ使用量が **13%** まで低下したことを確認した。
- 翌日 2026-12-07 朝、EVO-X2 を起動し Windows Update を確認したところ、Defender が更新された（更新 KB・定義バージョン・詳細時刻は未記録）。

### 5.3 実証済み事項と仮説の区別

- **実証済み**: R8 のビルド用スクリプトが `dumpbin` 出力に対する PowerShell 正規表現処理を含み、SSH 230 秒期限内に完了しなかったこと、および同時刻帯に `RADAR_PRE_LEAK_64`（`powershell.exe`）が記録されたこと。
- **未確定（仮説レベル）**: `RADAR_PRE_LEAK_64` は Windows のリソースリーク検出機構（RADAR）がメモリ消費増加の兆候を検知して発する事前警告イベントであり、**これ単体を根拠に PowerShell ランタイム自体のメモリリークとは断定できない**。R8 の巨大な `dumpbin` 出力・正規表現処理による一時メモリ急増、R4 以前の `ReadToEnd` 残留、または別の PowerShell プロセス・外部要因（Defender スキャン等）のいずれが主因かは未切り分けである。
- 本保存工程では、新たな Windows イベントログ収集、プロセス監視、再現試験は実施していない。

---

## 6. R9 独立 EXE の固定情報（次工程再利用対象）

| 項目 | 固定値 |
|---|---|
| 実機配置先 | `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe` |
| SHA-256 | `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758` |
| ファイルサイズ | `147,456` bytes |
| ビルド時間 | `6,070.7946 ms`（約 6.07 秒、dry-run: `1,498.6838 ms`） |
| 静的検査 | PASS（PE32+ x64、import/dependents 14 件、直接 HIP import なし、`h3n` 261 runtime 項目 pin 照合、39 API 静的照合再利用） |
| ビルド元・参照 | HIP-2/3 累積 `ce6ce3646d7da98b028447b8f42697c78f26f897`、固定製品 `a650d641ee99198543697e1e3913c593059721f7`、TheRock `10.0.0` (`clang++.exe` / `lld-link.exe`)、Windows SDK `10.0.26100.0`、VC `14.44.35207` |
| 未完了事項 | 実機実行適格化、GPU 数値検証、GPU 性能計測、製品版統合（EXE 起動回数 0 回） |

- 次工程ではこの配置済み EXE の再利用を基本方針とし、本保存工程では再ビルド・再配置・起動を行っていない。

---

## 7. 次工程への引き継ぎと BACKLOG 移管

### 次工程の暫定計画（R10A 以降は別工程として開始）

1. **`HIP-5B-3B-R10A`（安全確認・切り分け）**:
   - PowerShell 異常メモリ消費の切り分けと、今回使用する計測経路の安全確認。
   - 再起動後の非 CIM preflight、既存ログの確認、最小限のメモリ観測、必要な場合のみ限定修正と再現確認を実施予定。
2. **`HIP-5B-3B-R10B`（最小限の実機適格化）**:
   - R9 独立 EXE（`evox2-pp-a0.exe`）を使用した最小限の実機適格化。既存の安全条件・停止条件・回復判定を維持する。
3. **`HIP-5C-1`（初回 PP 性能計測）**:
   - 実機適格化 PASS 後の初回 PP 性能計測。詳細条件は次工程開始時に確定する。

### BACKLOG へ移管する作業（今回の計測に直接不要）

- 汎用監視基盤の全面改修
- CIM/WMI の恒久対策
- 計測ツールの共通化
- 今回の実行経路に無関係な追加機能
- その他、既存安全条件を維持したまま延期可能な作業

---

## 8. 保存ファイル一覧

- 3A/3A-R1 live 接続コード・設計・テスト: [tools/evox2/experiments/hip-5/live-adapter/](../../tools/evox2/experiments/hip-5/live-adapter/HIP-5B-3A-R1-REPORT.md)
- 3B〜R9 ビルド・回復・preflight スクリプト・履歴・Opus 調査: [tools/evox2/experiments/hip-5/windows-live-build/](../../tools/evox2/experiments/hip-5/windows-live-build/HIP-5B-3B-R9-REPORT.md)
- R9 公式ビルドマニフェスト: [PP-A0-BUILD-MANIFEST.json](../../tools/evox2/experiments/hip-5/windows-live-build/PP-A0-BUILD-MANIFEST.json)
- Antigravity Opus 独立調査報告: [REPORT.md](../../tools/evox2/experiments/hip-5/windows-live-build/history/antigravity-r3-investigation/REPORT.md)
- R10A〜R10B-R2 報告書・差分・主要証跡・最終 candidate-source（未配線）: [tools/evox2/experiments/hip-5/r10-qualification/](../../tools/evox2/experiments/hip-5/r10-qualification/README.md)
- GPU 観測設計の読み取り専用再評価: [ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md](ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md)

---

## 9. HIP-5B-3B-R10A 〜 R10B-R2 累積結果（2026-12-07 追記）

### 9.1 一次証跡（共有 handover ZIP 6 件の照合結果）

`/srv/evox2-handover` 上の R10 系レビュー ZIP 6 件をワークスペースへ複写し、外側 SHA-256、権限（mode `0640`）、内部 `MANIFEST.json`、および内部 `SHA256SUMS` の全収録項目を照合した（6/6 全件一致、不一致 0 件）。

| 工程 | 原 ZIP ファイル名 | サイズ (B) | mode | SHA-256 | 収録項目 (`SHA256SUMS`) | 公式判定 |
|---|---|---:|---|---|---:|---|
| R10A | `HIP-5B-3B-R10A-REVIEW-20261207.zip` | 136,153 | 0640 | `b0b7def4b0297ff6993d1c700489189352c0cdabe7f4545620c9376ab6c5738d` | 108/108 OK | **HOLD** |
| R10A-R1 | `HIP-5B-3B-R10A-R1-REVIEW-20261207.zip` | 137,588 | 0640 | `2a7802646561ad00d2207d41a72086281e5ef5dbd5065a6dcb81da84f8e410f6` | 77/77 OK | **HOLD** |
| R10A-R2 | `HIP-5B-3B-R10A-R2-REVIEW-20261207.zip` | 212,622 | 0640 | `e46f1558c7bab6a3cf7b0a9f2ee1cd1f87b18d2691aae6bb8b88c703b49c2af7` | 308/308 OK | **PASS_LIMITED**（非 GPU） |
| R10B | `HIP-5B-3B-R10B-REVIEW-20261207.zip` | 92,050 | 0640 | `3cd57850cb00307619431c89ef84cc3240e200aa51649754e78906ae0b9ca066` | 36/36 OK | **HOLD** |
| R10B-R1 | `HIP-5B-3B-R10B-R1-REVIEW-20261207.zip` | 139,476 | 0640 | `fcaae7238e7974f6c82a427b1d84c09d37c346e79645ea57175b44665113328d` | 119/119 OK | **HOLD** |
| R10B-R2 | `HIP-5B-3B-R10B-R2-REVIEW-20261207.zip` | 261,350 | 0640 | `886d65dc95914e659ddcce894221afe1d24d5562c472a355ef233acc11beb6fd` | 211/211 OK | **HOLD**（総合） |

### 9.2 R10A 系（R10A / R10A-R1 / R10A-R2）の整理

- **R8 異常消費の切り分け**: R8 `build-final.ps1` の ABI 正規表現処理（39 API × 最大 2 所有元での `Get-Content -Raw` 再読込と複数行 `\s+`/`\s*` 走査）が異常 CPU・メモリ消費の**有力な原因候補**であるが、**根本原因は未確定**。R9 ビルドおよび現行 live 候補から当該処理は除外されている。
- **現 boot（System 72183, 2026-12-07 20:32:30.500 JST）のイベント監査と個別処置**:
  - 現 boot の PowerShell RADAR は 0 件。代わりに `TiWorker.exe` の `RADAR_PRE_LEAK_64`（Application `47376`, 20:47:45.123 JST）を 1 件検出し、運用者の Windows Update 画面確認後に個別処置（過去警告）を承認・記録。
  - `AppTermFailureEvent`（Application `47220`・`47274`・`47314`・`47401`、同一 `ReportId` `6261dfe5-2eff-488d-9c53-fd1358f38323`）は通常権限で `Report.wer` 読取り拒否となったため、運用者が管理者 PowerShell で対象ファイルを限定して読み取り専用確認を実施。内部 `EventTime` が `2026-05-28 22:48:36.0016884 JST`（現 boot より前）、対象が Windows Explorer の過去障害再掲であることを照合し個別処置。
- **管理側メモリ監視・出力上限・入力長上限の追加**:
  - 起動 PowerShell・connector・監督 Python・observer・PP 子の Private Bytes / Working Set / handle 監視（250 ms 目標、64 MiB 増加・1 秒欠測・system commit 512 MiB 増加で停止）、stdout/stderr 各 stream 1 MiB 保存上限、GPU host 入力 4,096 文字途中打ち切り上限、および PowerShell observer コールド起動時の限定条件（ready まで最大 750 ms かつ Private/WS 各 128 MiB 絶対上限）を実装・検証。
- **Windows 実機非 GPU 4 試験（R10A-R2, `PASS_LIMITED`）**:
  - ①無害 CPU 正常終了（PID 2872, 1,590 ms, exit 0, 回復 1,430 / 3,998 / 6,554 ms）、②合成メモリ異常（1 B 閾値で発火、元 handle 停止 46 ms, 回復 20,521 / 23,083 / 25,612 ms）、③出力超過（stderr 1,048,576 B で停止、元 handle 停止 13 ms, 回復 1,889 / 4,443 / 6,980 ms）、④監督遅延・欠測（5.5 秒遅延に対し複製 handle で PID/Creation FILETIME/親照合後に独立強制停止、回復 1,855 / 4,410 / 6,937 ms）の 4 試験を実施し、いずれも停止・残留不在・30 秒窓内 2.5 秒以上間隔の 3 点回復を確認。
  - **制約**: GPU 観測は合成入力であり、GPU probe・PP-A0 EXE は各 0 回。判定は **`PASS_LIMITED`**（R10B 開始可）。

### 9.3 R10B 系（R10B / R10B-R1 / R10B-R2）の整理

- **P-MODE 取得経路**:
  - 通常権限（`evox2-runner`）での ACPI-WMI Method 2 直接取得（`-DirectOnly`）は既知の `WmiOpenBlock` Win32 error 5（アクセス拒否）で HOLD（R10B-R1）。
  - 既設 `\Evox2\PModeProbe` タスク経由の取得は単発・定常 2 回の計 3 点すべて PASS（`ProbeSucceeded=True`, `Transport=ScheduledTask`, `MethodId=2`, `Elevated=True`, `Mode=Performance`, `RawValue=1`、全体 715.7 / 444.1 / 448.7 ms、タスク要求〜受理 575.4 / 438.0 / 445.0 ms）。
- **GPU メモリ観測（Get-Counter vs native PDH）**:
  - `Get-Counter`（既定 1,153.2 ms、`-SampleInterval 2` で 1,995.4 ms）に対し、native PDH（`PpGpuPdh.cs`）は初回 3.442 ms・定常 0.117〜0.265 ms で取得でき、Dedicated `399,491,072 B`・Shared `55,787,520 B`・`CStatus 0` が完全一致。
- **閾値分離と終了個体識別**:
  - GPU worker 用予算（device `504,684,960 B` + host `202,461,096 B` = 保守的合計 charge `707,146,056 B`）と CPU 試験用閾値（64 MiB / 512 MiB）を分離。
  - handle 閉鎖直後の `OpenProcess` 照合で、不存在・PID 再利用・同一 FILETIME の signal 済み終了オブジェクト・同一生存個体を区別（DXGI 列挙子と無害 sleep 子 1,000 ms 期限停止で実証）。
- **現 boot（72183）の GPU binding と単発 GPU probe（PASS）**:
  - DXGI LUID `luid_0x00000000_0x0000d853`、SetupAPI / WDDM PCI `197/0/0`、HIP `0000:c5:00.0`、`gfx1151`、D3D12 node 1、WDDM 物理 adapter 1 が一致。
  - 単発 GPU probe は合成幅 **572 ms**、受理時 age **578 ms**。DXGI LOCAL 予算 `119,080,601,600 B`（使用 `158,273,536 B`）、HIP free `115,659,599,872 B`、実効モジュール集合が pin と一致。終了後 **3,116 / 6,217 / 9,332 ms** で回復 3 点成立（Dedicated `405,712,896 B` / Shared `66,650,112 B`、基準 +128 MiB 以内）。
- **B3-2 限定反復（HOLD）**:
  - 初回: 1 点目は合成幅 592 ms / age 598 ms。2 回目は probe exit 0・P-MODE 鮮度成功後にスケジューラが一瞬 `Running` かつ `0 instance` を返して停止（HOLD）。
  - 修正後: `Ready` かつ `0 instance` 両方を最大 600 ms 待つ修正により、GPU なし再診断 3 点は age 871 / 541 / 557 ms で成立。
  - 再試験: 初期 `gpu-host` フレームが host 内部 `capture -> end` **995 ms**（うち P-MODE 720.8 ms、Ready 確認 18.7 ms、PDH 3 ms、前後 boot/admission ~251 ms）となり、`gpu-host: unsolicited or delayed response` で拒否され GPU 起動 0 回で停止（HOLD）。発行・受信 QPC が未保存のため、1,000 ms 応答期限か `WRITE_AGE` 250 ms かの個別分岐は未確定。
- **未完了事項と最終判定**:
  - PP-A0 独立 EXE（`evox2-pp-a0.exe`）は未起動（0 回）、実効 DLL・数値照合は未実施。
  - **R10B-R2 総合判定は `HOLD`、HIP-5C 開始不可**。R10B-R2 最終 `candidate-source` は `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/` に保存したが、**PP-A0 用 connector（`connect.py`）へのタスク経路最終配線は未適用**である。

### 9.4 次工程への引き継ぎ（固定入力・カーソル・順序）

- **R9 固定 EXE（再利用対象）**:
  - パス: `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`
  - SHA-256: `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`（`147,456 B`）
- **最新イベントカーソル（boot `72183`）**:
  - `boot`: System `72183`（`2026-12-07 20:32:30.500 JST`, FILETIME `134411167505000000`）
  - `System`: `72389` / `Application`: `47443`
- **同 boot の処置済みイベント一覧**:
  - Application `47376`: `TiWorker.exe` `RADAR_PRE_LEAK_64`（運用者確認後・個別処置済み）
  - Application `47220` / `47274` / `47314` / `47401`: Windows Explorer 過去障害再掲（`EventTime` `2026-05-28 22:48:36 JST`、運用者 `Report.wer` 確認後・個別処置済み）
  - Application `47439` / `47440` / `47441` / `47442` / `47443`: `Security-SPP` 16384 / 16394（`allowed_info` / 個別処置済み）
  - System `72388` / `72389`: `IsolatedUserMode` Secure Trustlet 起動成功（Level 4, `STATUS_SUCCESS`、運用者確認後・個別処置済み）
- **boot 変化時の制約**: 次回起動時に boot（`72183`）が変わった場合、同 boot 限定の承認・GPU binding・観測結果・イベントカーソルを無条件に流用しない。
- **次工程の厳守順序**:
  1. GPU 観測設計方針の運用者決定（[GPU 観測設計再評価](ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md) 参照、推奨: 案 A、フォールバック: 案 B）
  2. 必要な限定修正とオフライン／構文検証
  3. B3-2 成立
  4. `small-2-valid` による PP-A0 実機適格化（実効 DLL・数値・回復確認）
  5. 別途承認後の HIP-5C

---

## 10. HIP-5B-3B-R10B-R3A〜R4 および限定設計調査 4 件の累積成果（2026-12-08 追記）

2026-12-08 に実施した `R3A`、`R3B`、`R4`、および R4 後の限定設計調査 4 件（`R4-AUDIT`、`DLL-DESIGN`、`RECOVERY-DESIGN`、`INTERNAL-CENSUS-DESIGN`）の累積成果を保存する（基準 `main`: `36183c2d5f2a368735282699fd9947bc354f57f4` / Tree: `a578136729691cd46feee96705f27ceb93dd08f5`）。

### 10.1 一次証跡（共有 handover 原本照合結果）

`/srv/evox2-handover` 上の前回チェックポイント 1 件および本日分 7 件（ZIP 6 件 + Markdown 1 件）をワークスペースに複写し、外側 SHA-256、サイズ、CRC、内部 `SHA256SUMS`（本日 ZIP 6 件の計 332 件全一致）、実測モード、所有グループを独立照合した。設計調査 ZIP 3 件には `MANIFEST.json` が存在しないが、実際の収録形式に従って検証し一致を確認した。

| 対象 | ファイル名 | サイズ (B) | mode / group | SHA-256 | 収録照合 | 判定 |
|---|---|---:|---|---|---|---|
| R10-SAVE *(前回)* | `HIP-5B-3-R10-SAVE-REVIEW-20261207.zip` | 357,784 | `0640` / `evox2-handover` | `471c9d351d530cc98d831252f9ed96949aba28e1d9d9bdbfd8e46f33fc7046ef` | 71/71 OK (`MANIFEST.json` あり) | PASS（重複コミット不要） |
| R3A | `HIP-5B-3B-R10B-R3A-REVIEW-20261208.zip` | 135,848 | `0644` / `antigravity` *(注1)* | `dc54fe0cfd1ab614367dd77af20913761bd11249476f28fb3ad2ea1bf95d96cb` | 37/37 OK (`MANIFEST.json` あり) | **PASS**（オフライン） |
| R3B | `HIP-5B-3B-R10B-R3B-REVIEW-20261208.zip` | 392,241 | `0640` / `evox2-handover` | `1ba5615a2d3670e7889cb30f2c778960d29af692207ae5471f38f84ad301bf21` | 212/212 OK (`MANIFEST.json` あり) | **PASS**（Windows 実機 B3-2） |
| R4 | `HIP-5B-3B-R10B-R4-REVIEW-20261208.zip` | 188,297 | `0640` / `evox2-handover` | `ad0a7ca9c24b11c8994d224ff6074b8cc674b46fd52ea4707823e8d010ceef71` | 72/72 OK (`MANIFEST.json` あり) | **HOLD**（PP-A0 起動 0 回） |
| R4-AUDIT | `HIP-5B-3B-R10B-R4-AUDIT-REPORT-20261208.md` | 23,010 | `0640` / `evox2-handover` | `24140c870fdff5e1efe5301775bfdb43c4688ed0c1f69e4a30290ab17c602ac3` | 原本一致 | 調査完了 |
| DLL-DESIGN | `HIP-5B-3B-R10B-R4-DLL-DESIGN-20261208.zip` | 11,855 | `0640` / `evox2-handover` | `bfde6f25cb76da78fc36fcbbaee2cd31116f8f6539ffe7a16ae11f9b80307946` | 5/5 OK (`MANIFEST.json` なし) | 調査完了（17 件） |
| RECOVERY-DESIGN | `HIP-5B-3B-R10B-R4-RECOVERY-DESIGN-20261208.zip` | 16,486 | `0640` / `evox2-handover` | `eb12d36fab450bb286a177a68a69ef21961d7af42c01ac328dd3b373e1428512` | 5/5 OK (`MANIFEST.json` なし) | 調査完了（15 件） |
| INTERNAL-CENSUS-DESIGN | `HIP-5B-3B-R10B-R4-INTERNAL-CENSUS-DESIGN-20261208.zip` | 8,288 | `0640` / `evox2-handover` | `87d571771f384f954feb7078c92562541b8e9cc7f2a663c64527a9d9d002ee13` | 1/1 OK (`MANIFEST.json` なし) | 調査完了 |

*(注1)* R3A ZIP は Neon 配置時にモード `0640`・所有グループ `antigravity`（期待 `evox2-handover`）であったため `pochi` から読取りできず、運用者が手動で `0644` へ変更した（ZIP 内 SHA-256 は一致）。

### 10.2 R3A（案 A 限定実装・オフライン PASS）

- Antigravity Neon Medium により候補 27 ファイル中 8 ファイルを変更（`supervisor.py`、`adapters.py` は無変更）。
- 固定情報監査（GPU host 起動時・終了時）と毎観測の動的確認を分離し、通常権限の直接 ACPI-WMI Method 2 を初回確認のみに限定、定常時は `-ScheduledTaskOnly` を使用、毎 GPU 観測での新鮮な P-MODE 取得を維持。
- `transport.py` の有界 QPC 診断記録、PP-A0 connector（`connect.py`）への配線、終了時監査不成立時の成功拒否を実装。
- 既存回帰 41 件（うち 1 件は一時テストステージ上の互換シム）+ 新規 17 件 = **58/58 PASS**（Linux オフライン環境・一部模擬状態機械であり Windows 実機適格化 PASS とは区別）。

### 10.3 R3B（案 A Windows 実機適格化 PASS）

- 現 boot `72414`（FILETIME `134411983495000000`、LUID `luid_0x00000000_0x0000d836`）で **B3-2 連続 3 点 PASS**。
- Windows PowerShell 5.1 構文・BOM・`$input` 検査 `12/12 PASS`。StrictMode 下の未初期化トレース変数 `$global:R10BR2Trace` を実機で発見し初期化 1 行を追加。boot/LUID 等の試験期待値を現 boot に更新。
- 起動時監査、初回 WMI error 5、定常 `ScheduledTaskOnly`、終了時監査を実機確認。
  - **GPU なし 3 点**: P-MODE タスク要求→新規結果 `576.4 / 439.6 / 436.4 ms`、host 内部 `639 / 487 / 508 ms`、要求→受信 `643 / 489 / 509 ms`、受信後滞留 `6 / 9 / 8 ms`。
  - **B3-2 実 GPU 3 点**: GPU 合成幅 `590 / 516 / 459 ms`、GPU 鮮度 `604 / 527 / 462 ms`、host 応答/滞留 `562/10`, `514/10`, `455/2 ms`、QPC 違反 `0 件`、DXGI/WDDM/SetupAPI/HIP binding 成立、実効 probe モジュール 7 点一致、所有 handle 解放・残留 0、回復 3 点 `2.968 / 5.943 / 8.983 秒`（GPU メモリ基準比最大増分 4 MiB）、試験前後新規イベント 0 件。
  - **管理プロセス監視**: GPU host Private/WS ピーク `110.06 / 133.20 MiB`、presence `93.47 / 112.28 MiB`（Python 監督の時系列は未取得）。複製 handle 独立停止は R10A-R2 の無害 CPU 証跡を再利用。実 GPU 強制停止・複製前の監督消失・多重障害は未実証。
- 案 A で連続観測が成立したため、旧案 B への移行は現時点で不要。
- **WER / イベント処置**: 現 boot の WER 再掲 117 レコード（39 組）を前 boot の `ReportId`・`StorePath`・事象種別と個別照合し運用者承認を取得。Application `47474`（LiveKernelEvent 141）は管理者 PS 読取り 2 回でメタデータ未取得（2 回目でサイズ `37,392 B` のみ確認、原発生 FILETIME 未取得）。

### 10.4 R4（PP-A0 起動前確認・総合 HOLD）

- **総合 `HOLD`（PP-A0 起動 0 回・HIP-5C 開始不可）**。Windows 正式 `run_pp.py check` は終了コード 0、R9 固定 EXE・runtime 261 件・R3B 最終候補を照合し、同 boot の R3B B3-2 証跡を再利用、`small-2-valid` の正式 argv/fixture 指紋/allocation plan と未承認 capsule / 起動不可 config ドラフトを保存。
- **直接の HOLD 理由**: ①現行制御 EOF 経路で worker 停止後に回復観測 0 点で HOLD へ遷移、②実 SSH 切断後も Windows 側だけで停止・回復・証跡保存を完了できる構成が未実証、③短命 worker の実効 DLL 採取と必要閉包照合が未適格化。R4 で新たに確認された System `72606` / `72607` / `72608` は次回実行前の個別処置対象。

### 10.5 限定設計調査 4 件の保存と次工程方針

詳細は [design-investigations/README.md](../../tools/evox2/experiments/hip-5/r10-qualification/design-investigations/README.md) を参照。

- **R4-AUDIT**: 正式規則と R4 追加要件の区別、外側 SSH 切断/制御 EOF/connector・supervisor・observer 消失の整理、単発監督・有界 postflight 候補、DLL 観測窓と最小再開試験計画を保存。
- **DLL-DESIGN**: 現行 connector を用いたオフライン試験 17 件（終了 0）と将来設計との差 9 件（受理すべきでない証跡の受理 7 件、採取済み完備応答と worker 退出記録の競合拒否 2 件）を整理・保存。
- **RECOVERY-DESIGN**: オフライン試験 15 件（終了 0）と将来設計との差 1 件（制御 EOF 後に観測源が利用可能でも 0 点 HOLD に遷移する点）を整理・保存。
- **INTERNAL-CENSUS-DESIGN**: R9 後継 EXE（別隔離 stage に作成予定、R9 固定 EXE は変更・上書きしない）の `gpu.cpp` `measure()`（CPU 照合直後・teardown 直前）でのプロセス内 DLL 採取・ACK なし方式を設計・保存（未実装・未ビルド）。
- **次工程方針**: 切断対策は「SSH 経由自動起動＋Windows 側単発監督・観測・停止・回復・証跡保存（SSH 切断は有界な制御失効として停止ラッチ通知、異常時 HOLD・lock 保全、自動再接続/再実行なし）」を第一候補、DLL 採取は「後継 EXE による内部 DLL 採取・ACK なし」を第一候補とする。
- **再開時の固定情報（現 boot `72414`）**:
  - R9 固定 EXE: `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`（`147,456 B`, SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`, 未起動）
  - boot: `72414` / FILETIME `134411983495000000` / LUID `luid_0x00000000_0x0000d836` / PCI `0000:c5:00.0` / Radeon 8060S `1002:1586` / `gfx1151` / UMA `96 GiB`
  - 最新確定イベントカーソル（R4 `events.jsonl` / `preflight.json`）: `System` `72608` / `Application` `47630`（boot 変化時は無条件流用禁止）
  - `small-2-valid`: seed 1, T=2, E=32, 1 op, device `504,684,960 B`, host `202,461,096 B`, 全 51,200 点照合

---

## 11. HIP-5B-3B-R11A〜R11D-2-R2E 累積成果（2026-12-10 追記）

2026-12-09〜2026-12-10 未明に実施した `R11A`〜`R11D-2-R2E`（13 工程、共有 handover ZIP 13 件・payload 計 1,909 件）の累積成果は、専用の正本記録 **[ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md](ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md)** に保存した。

- **到達点**: 後継 EXE（`162,304 B`, `b7f6ccbc...`）ビルド・実 SSH 切断 PASS・案 B（GPU/P-MODE 独立観測）移行・R2B B3-2 実機 PASS・**R2E `small-2-valid` 初回 PP-A0 実 GPU 演算 exit 0（`548 ms`）**、保存済み実出力のオフライン `51,200/51,200` 点一致および 56 module 内部 census 照合。
- **総合判定**: **HOLD（`unqualified event`）**。回復中の既知 WER 再掲 27 件（`48293`–`48319`）により停止し、正式 run 内 census 監査・回復 3 点・P-MODE 終了監査・`terminal-confirmation` は未成立。**HIP-5C-1 未開始、PP 高速化効果未実証**。
