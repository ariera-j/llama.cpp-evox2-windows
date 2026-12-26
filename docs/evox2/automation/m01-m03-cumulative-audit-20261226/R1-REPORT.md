# M-01-M-03-CUMULATIVE-AUDIT-R1-20261226 調査報告

- **作成日**: `2026-12-26 JST`
- **基準 GitHub `main`**: `b4f8949635992b6d45ec50b99882c547ba86cea0`（ローカル参照リポジトリ `./rules-main` 一致確認）
- **入力 A0 レビュー ZIP**: `/srv/evox2-handover/M-01-M-03-CUMULATIVE-A0-REVIEW-20261226.zip`（SHA-256 `0d6968051c2870756d7cf21caaa9f73a4e042e8e4ad80d2f55052f70b71cb457` 検証済み）
- **総合判定**: **追加調査完了・正式 Run / 正式配置は `HOLD` 継続。公式イベントカーソルは `System 75226` / `Application 49460` のまま未更新。運用者確認および最終承認候補を [OPERATOR-DECISIONS-R1.md](OPERATOR-DECISIONS-R1.md) へ整理した段階で停止。**

---

## 1. エグゼクティブサマリー

A0 で残ったイベント監査および M-19 実機状態の `HOLD` について、A0 の集計結果（11,094 件）と保全済み M-03-B `RECORD-INDEX.tsv`（10,106 件）を再利用しつつ、EVO-X2 に対して読み取り専用のピンポイント原証跡確認・A0 終端以降の連続性監査・Toolhelp32 プロセス親子関係調査・時刻同期履歴調査・M-19 事前/事後独立診断を実施した。

1. **A0 終端以降のイベント連続性・新規増分（異常なし）**:
   - `System`（最古 `43744` 不変、`80680` 一致）と `Application`（最古 `38964` 不変、`55100` 一致）の両チャネルで **欠損 0・ログ消去 0・巻戻り 0** を確認。
   - A0 終端以降（`2026-12-26T01:47Z` 時点）の増分は **計 6 件**（`System 80681–80682`: `Time-Service 158` 2 件、`Application 55101–55104`: `VSS 8231/8224` 2 件 + M-02 既知無害 `Security-SPP 16394/16384` 2 件）。**Level 1/2/3 および新規 WER は 0 件**。
2. **継続 HOLD が必須の残件（3 群）**:
   - **① `2026-12-19 23:31〜12-20 01:07 JST` の未説明異常終了後起動 2 回（`System 77498/77519`, `77959/77980`）および中間の `atieclxx.exe` クラッシュ（`Application 52906`）**: GitHub `main` の障害台帳・実験記録に記載がなく、運用者による経緯確認まで HOLD 継続が必須。
   - **② M-19 Session 1 `cmd.exe`（PID `12084`）の実体確認**: Toolhelp32 により `12084 (cmd) -> 9660 (AMDRSServ) -> 13056 (AMDRSSrcExt), 13612 (amdow)` の親子関係・Session 1・低メモリ消費（Private `5.67 MiB`）・ディスク上 AMD 署名 `Valid` を確認したが、`evox2-runner` 通常権限（Session 0）からは実行パス・コマンドライン・開始時刻・所有者が `ACCESS_DENIED`。対象 4 PID に限定した運用者/管理者確認まで M-19 HOLD を維持。対話 `powershell.exe` は観測時点で 0 件。
   - **③ `AppX 2562` 本文欠落 31 件（および 12/12–13 `b13171 llama-cli` 5 件）**: AppX 31/31 全件の原 XML 一貫性（Store パッケージ更新時の既存フォルダ不在、Level 4）は確認したが、表示本文 `<NULL>` のため運用者明示決裁まで HOLD 維持。
3. **個別・範囲限定で運用者承認候補と整理できた事項**:
   - `OpenSSH SCM 7034`（`80390` および prior 16 件すべてが `User32 1074` 通常電源断の 6–10 秒後・`EventLog 6006` 直前/同秒。`7034` 全般自動除外は禁止）、`System 80096/80098`（`VMICTimeProvider 158`）、`System 80097` および **`80678`**（レジストリ照合で両件とも `evox2-runner` による **BITS COM** 拒否と特定、A0 の「差分同一組 0 件」を訂正）、新規 WER 4 件（`54766/54767`, `54941/54942` の 2 組＝起動直後の `MicrosoftEdgeUpdate.exe` `0x80070002` 2 事象）、`BitLocker 24641`（毎起動 2 件、運用者確認済み `C: ProtectionStatus Off` と整合）、`Firewall 2042`（毎起動 2 件、`mpssvc Running/Automatic`）、`Default Switch 63`（110/110 件がシャットダウン中）、`disk 11`（全 5 件 `Harddisk1\DR1`、`Veeam`/`VDS`/`VSS` と秒〜分単位で近接、12/13 以降 0 件・内蔵 `Lexar SSD NQ790 2TB Healthy/OK`、ただし当時の物理デバイス同一性未確定の留保を保持）。
4. **Windows 時刻同期の分離解明（[TIME-SYNC-FINDINGS.md](TIME-SYNC-FINDINGS.md)）**:
   - `VMICTimeProvider 158`（非 Hyper-V ゲストの仕様停止）と NTP 同期未完了（`Local CMOS Clock` 滞留）を分離。
   - レジストリ（`SpecialPollInterval = 16384` 秒＝4 時間 33 分 4 秒、`LastKnownGoodTime = 2026-12-21T11:06:45Z`）と `Time-Service 37/35`・`Kernel-General 1` 履歴から、**`NtpClient` は `time.windows.com` に到達しているが、1 回目 Event 37 から 4 時間 33 分経過する前に電源断された日（12/22〜12/25）は Event 35 同期が完了せず、EVO-X2 CMOS の進みドリフト（実績 `+2.87〜+6.05 秒/日`）が蓄積する**構図を特定。現在、対 ThinkPad 相対差は約 **`+10.5〜+11.3 秒`（EVO-X2 進み）**。改善案（`BL-TIME-01〜03`）はバックログへ送付し、設定変更・強制同期は未実施。

---

## 2. 入力・制約・実施境界

- **再利用元**: A0 レビューアーカイブ（`OPERATOR-DECISIONS.md`, `EVENT-REVIEW.md`, `FINDINGS.tsv`, `EVENT-PAGES.tsv`, `EVENT-AUDIT-SUMMARY.tsv`）およびローカル保全済み M-03-B `RECORD-INDEX.tsv`（`System 75227–80098` / `Application 49461–54694`、10,106 件）。11,094 件の全件再取得は実施していない。Codex の作業ディレクトリ・非公開原証跡（`<codex-workspace>/...`）へは一切アクセス・変更していない。
- **実機固定基準（R1 確認）**:
  - 接続先: `evox2-runner@192.168.240.38`（SSH Session 0、通常権限、規定 SSH オプション厳守）
  - リポジトリ: `C:/llama-build/automation/llama.cpp-evox2-windows`、`HEAD = a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`、`git status --porcelain` 開始前 `0` 件・終了後 `0` 件（clean 維持）
  - OS Boot: `System 80475`（`2026-12-25T22:58:26.940Z` / `2026-12-26 07:58:26 JST`、A0 と同一ブート）
- **禁止事項の遵守（すべて 0 件）**: 正式配置、GPU 計測、ビルド、推論、プロセス停止、サービス停止、Windows 設定変更、ACL 変更、強制時刻同期、公式カーソル更新、過去 HOLD 再分類、イベント一括除外、GitHub push、実機ファイル書込み、Codex 成果物変更、公開成果物への個別 WER 原本・機微情報混入。

---

## 3. 主要調査結果の要約（詳細表・別紙参照）

全 15 区分（対象 Record ID と範囲、判断根拠、現在状態、個別承認可否、継続 HOLD 要否、計測開始との関連、将来監視改善候補）は [EVENT-REVIEW-R1.tsv](EVENT-REVIEW-R1.tsv) および [OPERATOR-DECISIONS-R1.md](OPERATOR-DECISIONS-R1.md) に網羅記載している。

### 3.1 A0 との重要な差分・独立検証所見

1. **`System 80678`（DCOM 10016）の訂正**: A0 `OPERATOR-DECISIONS.md` は追加 15 件に `System 80097` と同一の CLSID/APPID 組は見つからないとしたが、R1 の原 XML 照合により A0 追加末尾の `System 80678`（`2026-12-26T00:56:17Z`）も `80097` と完全同一の `CLSID {4991D34B-80A1-4291-83B6-3328366B9097}` / `APPID {69AD4AEE-51BE-439B-A92C-86AE490E8B30}`（BITS、`evox2-runner`）であることを確認した。
2. **OpenSSH `SCM 7034` の全履歴照合**: A0 差分の `80390` のみならず、prior の `SCM 7034` 16 件（`75306`〜`79869`）および 11/22 `68378` も 100% `OpenSSH SSH Server` であり、全件が `User32 1074` 電源断の 6–10 秒後・`EventLog 6006` 直前/同秒に発生していた。ただし方針に従い `80390` 等の個別承認候補に留め、サービス異常終了全般の自動除外は禁止する。
3. **`disk 11` と Veeam/VDS/VSS の時刻相関**: 全 5 件（11/23 `68373`, 11/24 `68851`, 12/12 `75271`, 12/13 `75279`, `75301`）が `\Device\Harddisk1\DR1`。特に `68373` の 3 分 39 秒前に `Veeam.EndPoint.Manager.exe`（`68372`）、`75271` の 3 分前に `VeeamEndpointBackupSvc` 開始（`49590`）・VDS/VSS、`75279` の 0.404 秒前に `VeeamEndpointBackupSvc` 停止（`49604`）、`75301` の 14 分前に VSS（`49808/49809`）が一致。当時のデバイス同一性自体は未確定（推定留保）とし、内蔵 `Lexar SSD NQ790 2TB Healthy/OK`（運用者確認）と 12/13 以降 0 件の事実を併記した。
4. **旧重大イベント履歴の切り分け**:
   - `49966, 49970`: `D-2B`/`D-2D` 既知記録済みの `f1-host` / `f1-host-diag` クラッシュ（`amdhip64_7.dll + 0x472fd0`）と完全一致。
   - `49654, 49726, 49730, 49732, 49794`: `2026-12-12〜13` の公式プレビルド `llama-b13171-rocm\llama-cli.exe`（`ucrtbase.dll` `0xc0000409`）。比較文書にクラッシュ記述がないため運用者確認候補。
   - `54044`: `2026-12-22 11:51:35Z` シャットダウン中の `VSS 13`（`0x8007045b`）。
   - `77498/77519`, `77959/77980`, `52906`: `2026-12-19 23:31〜12-20 01:07 JST` の未説明異常終了後起動 2 回＋`atieclxx.exe` クラッシュ。**継続 HOLD 必須**。
5. **M-19 と AMD 常駐プロセス（[PROCESS-IDENTITY.tsv](PROCESS-IDENTITY.tsv)）**:
   - CIM を使用せず、軽量非 CIM の `CreateToolhelp32Snapshot` で親子関係・SessionId・メモリを 1 秒未満で取得（タイムアウト 0）。
   - `PID 12084 (cmd.exe, Session 1)` -> `9660 (AMDRSServ.exe)` -> `13056 (AMDRSSrcExt.exe)`・`13612 (amdow.exe)` の系譜を確定。
   - 通常権限では Session 1 プロセスの `ExecutablePath`/`CommandLine`/`CreationDate`/所有者が `ACCESS_DENIED` のため、必要最小限の対象 4 PID の管理者確認依頼を [OPERATOR-DECISIONS-R1.md](OPERATOR-DECISIONS-R1.md) §D-2 に提示。
6. **Windows Update・転送状態**:
   - 本日起動後の運用者点検（WU 更新なし、BITS 0、DO 0/0、更新プロセスなし）は先行観測として保持しつつ、現在値と同一とは仮定しない。
   - R1 通常権限確認（`01:42–01:43Z`）では `wuauserv Stopped/Manual`、`dosvc Running/Automatic`、`mpssvc Running/Automatic`、更新関連プロセス 5 種すべて `0` 件。`bits` サービスおよび全ユーザー BITS/DO 統計は通常権限から取得不能のため `UNKNOWN` を維持。

---

## 4. M-19 独立診断・操作台帳・資源回復確認

- **M-19 スクリプト照合**: `rules-main` (`b4f89496...`) の `Read-Evox2InvestigationState.ps1`（blob `19f56798...`, SHA-256 `d5aee8c9...`）および `Evox2.Memory.psm1`（blob `e390a19d...`, SHA-256 `3ff38634...`）を EVO-X2 側 git object store から SHA-256 照合した上でメモリ内実行（実機ファイル書込み 0、Top 10、出力上限 16,384 bytes）。

| 時点 | UTC | 終了 | `memory_observation` | 空き物理 RAM | commit 使用量 | commit 余裕 | 候補 PID | 総合 |
|---|---|---:|---|---:|---:|---:|---|---|
| R1 事前 | `2026-12-26T01:41:12Z` | 2 | `complete` | `25.1616 GiB` | `8.5646 GiB` | `119.0827 GiB` | `12084` (`cmd`, Session 1) + 自 SSH `13592` | `HOLD` |
| R1 事後 | `2026-12-26T01:46:44Z` | 2 | `complete` | `25.1872 GiB` | `8.5592 GiB` | `119.0881 GiB` | `12084` (`cmd`, Session 1) + 自 SSH `12332` | `HOLD` |

- **回復確認**: 空き RAM `+26.19 MiB` 回復、commit `-5.52 MiB` 減少、事前の一時 `cmd`（`13592`）および Toolhelp32 用 `cmd`/`powershell`（`11664`/`6576`）は事後スナップショットで完全不在。残留調査プロセス **0 件**。
- **実機操作台帳**: 合計 **SSH 16 回、SCP 0 回、SSH タイムアウト 0 回、実機ファイル作成・変更 0 件、リポジトリ clean 維持**。
  - 正常終了（rc 0）: 8 回（基準/連続性、Toolhelp32、差分＋優先 XML、W32Time レジストリ/履歴、差分その他/WER 4、prior SCM 7034/11 月/12/19 周辺、AppX 31/VmSwitch 分布/水位、最終時刻/clean 確認）
  - M-19 仕様終了（rc 2 = HOLD）: 2 回（事前・事後スナップショット）
  - 構文・権限拒否終了（副作用 0、rc 1/2）: 6 回（M-19 メモリ読込の初期構文調整 2 回、Toolhelp32 C# 引用符調整 2 回、`w32tm /query` 権限拒否＋XPath 引用符 1 回、`Get-Disk` CIM アクセス拒否 1 回＝17 秒完了・タイムアウトなし）
