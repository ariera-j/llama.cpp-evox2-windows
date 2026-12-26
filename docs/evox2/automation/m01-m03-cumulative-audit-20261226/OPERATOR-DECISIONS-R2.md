# 最終運用者判断票（R2：A0・R1・R2 統合版）

- **作成日**: `2026-12-26 JST`
- **基準 GitHub `main`**: `b4f8949635992b6d45ec50b99882c547ba86cea0`（Tree `494cb22f0158384ebfcb8fba2762f2d65bee7aaf`）
- **入力 ZIP**:
  - R1: `M-01-M-03-CUMULATIVE-AUDIT-R1-REVIEW-20261226.zip`（SHA-256 `10e7524c...` 検証済み）
  - A0: `M-01-M-03-CUMULATIVE-A0-REVIEW-20261226.zip`（SHA-256 `0d696805...` 検証済み）
- **公式イベントカーソル**: **`System 75226` / `Application 49460` 維持（未更新）**
- **R2 最終観測水位**: `System 80684`（`2026-12-26T02:07:00Z`） / `Application 55106`（`2026-12-26T02:05:51Z`）
- **総合状態**: **`M-03` は `OPEN`、正式配置・有人 GPU 検証は `HOLD` 継続。本書は運用者判断候補の提示のみであり、HOLD 解除・正式配置・正式 GPU 起動を承認済みと扱わない。**

---

## 判断における 4 つの厳密な区別

運用者決裁では以下 4 点を混同せず個別に判断すること。

1. **過去障害として認識・承認すること**（例：D-1, D-3A, C-2 の履歴承認）
2. **現在の安全条件を満たすこと**（例：空き RAM・commit・無再発・対象プロセス同一性・直前 WU/BITS/DO 点検）
3. **根本原因が解消したと判断すること**（D-1 のエミュレータ効果・D-3A の HIP 内部原因・C-1/C-2 の内部原因はいずれも **未確定**）
4. **将来の自動除外ルールに追加すること**（**今回は全項目で禁止・対象外**。`cmd.exe` / AMD / `SCM 7034` / `AppX 2562` / 本文欠落 / 既知 WER 39 組表への自動追加は不可）

全 16 項目の完全構造化一覧は [CONSOLIDATED-OPERATOR-DECISIONS.tsv](CONSOLIDATED-OPERATOR-DECISIONS.tsv) を参照。

---

## 1. D-1：2026-12-19〜20 異常終了 2 回と `atieclxx.exe` クラッシュ

- **判断 ID**: `DEC-D1`（詳細: [CRASH-CORRELATION.tsv](CRASH-CORRELATION.tsv)）
- **対象 Record ID**: `System 77498` (`6008`), `77519` (`KP 41`) / `Application 52906` (`atieclxx.exe` `1000`) / `System 77959` (`6008`), `77980` (`KP 41`)
- **確認済み事実**:
  - 2 回とも直前に `User32 1074` なし、`BugcheckCode=0`、`PowerButtonTimestamp=0`、`WHEABootErrorCount=0`。
  - **2 回目（`01:07:45 JST` 起動）の直接証跡を発見**: EVO-X2 上の `C:\llama-build\_logs\manual\qwen4-32k-20261220-005500.log` は `b13171 Vulkan llama-server.exe`（`Qwen4-35B-A3B UD-Q4_K_XL` + `mmproj-BF16.gguf`）を `00:54:58 JST` に起動し、最終ログ行（`task 7796 n_gen=146`、起動後 `5m38.7s` = **`~01:00:37 JST`**）で cleanup 行なく途絶（NTFS LWT は `00:55:06 JST` のまま未フラッシュ）。直後の `qwen4-32k-20261220-011604.log`（`01:16:13–01:35:20 JST`）は正常終了。
  - **記録時刻・6008 本文・実停止時刻の区別**: `System 77959` 本文の `0:47:50` は `atieclxx.exe`（`52906`）の起動時刻（`00:47:50.140 JST`）付近であり、実ログ継続時刻（`~01:00:37 JST`）より前で **不正確**（`RST-20261022-PM` の 6008 時刻不整合と同型）。
  - **運用記録**: `C:\evox2-llm-experiments\benchmarks\qwen4-evox2-20261213\PHOTO-CULLING-20261220.md` にて Qwen4 Vision 写真選別試験の実施を確認（12/17–20 保存）。
  - **10 月類似事象との比較**: `HNG-20261022-PM` と「低頻度・`BugcheckCode=0`・`6008` 時刻不整合・AMD 常駐停止近接」が共通。相違点は「開発中 32k ベンチ」対「写真整理 `llama-server` API（`mmproj`）」。
  - **運用変更後の再発**: `2026-12-20 01:07 JST` 以降 R2（`2026-12-26 02:15Z`）まで約 6 日間、同種異常終了・`atieclxx.exe 1000` の再発は **0 件**。
- **運用者の説明**: Qwen4 API 写真整理中に発生。低頻度のため深追いしない方針とし、契機としてディスプレイエミュレータ常時接続へ変更。
- **未確認事項**: 1 回目（`23:31–00:26`）の直接サーバーログ未発見。根本原因（ディスプレイ非接続・GPU ドライバ・Qwen4・ハードウェア）およびエミュレータによる解消有無はいずれも未確定（**断定禁止**）。
- **判断候補**: **対象 5 レコード限定の履歴承認候補（YES）**。承認後も正常イベントへの再分類はせず、原因未確定・エミュレータ効果未確定の留保を保持する。

---

## 2. D-2：AMD 常駐プロセス 4 PID（Boot `80475` 個体限定）

- **判断 ID**: `DEC-D2`（詳細: [PROCESS-IDENTITY-R2.tsv](PROCESS-IDENTITY-R2.tsv)）
- **対象プロセス（Session 1、`Owner=<interactive-user>`、`CreationDate=2026/12/26 09:34:13 JST`）**:
  - `PID 12084` `cmd.exe`（PPID `10956`）→ `PID 9660` `AMDRSServ.exe` → `PID 13056` `AMDRSSrcExt.exe` / `PID 13612` `amdow.exe`
- **照合結果**: R1 Toolhelp32 の親子関係・ディスク上 AMD 署名 `Valid` 3 件・低メモリ消費（`12084` Private `5.67 MiB`）と、運用者の管理者 PowerShell 確認（パス・CommandLine・Owner・CreationDate）が **完全整合**。
- **留保事項**:
  - **親 `PID 10956` は終了済み** のため同一性未確認。
  - **生成時刻精度**: 管理者表示は秒単位（`09:34:13`）であり、厳密な `Creation FILETIME` は Session 0 通常権限からは未取得（必要時は管理側で FILETIME 照合）。
  - **承認失効条件**: PID 再利用・再起動・プロセス再生成時は承認を **自動継承しない**。
  - **M-19 原判定との区別**: M-19 機械判定は **`HOLD`（exit 2）** のまま維持する。
  - **R2 新規観測 `powershell.exe` PID `14264`**: R2 事前/事後に存在（WS `109.7 MiB`, Private `85.9 MiB`）。運用者が D-2 確認に用いた管理者 PowerShell の可能性があるが未確認のため、計測開始前に確認または終了が必要。
- **判断候補**: **Boot `80475`・確認済み 4 PID 個体限定の運用者承認候補（YES）**。`cmd.exe` 全体除外・AMD 全体除外・汎用ホワイトリスト追加・停止・無効化は **禁止**。

---

## 3. D-3：`b13171` ROCm 異常終了 5 件 と `AppX 2562` 本文欠落 31 件

### 3.1 `DEC-D3A`：`b13171` ROCm `llama-cli.exe` 異常終了 5 件
- **対象 Record ID**: `Application 49654, 49726, 49730, 49732, 49794`（詳細: [ROCM-FAILURE-AND-WORKAROUND.tsv](ROCM-FAILURE-AND-WORKAROUND.tsv)）
- **確認済み事実**:
  - **5/5 全件** が `C:\llama-build\prebuilt\llama-b13171-rocm\llama-cli.exe`、`ucrtbase.dll` `0xc0000409`。
  - **`49726`（PID `9060`, 作成 `08:48:15.802 JST`）** と **`49794`（PID `9912`, 作成 `10:35:24.513 JST`）** は ChatGPT 確認済み RunId/PID と **完全一致**。
  - **残り 3 件（`49654` `02:41:15.878` Q6 32k / `49730` `09:09:01.062` Q8 32k / `49732` `09:13:10.262` Q8 8k）** も、`C:\evox2-llm-experiments\benchmarks\qwen4-evox2-20261213\RESULTS.md` §3.1 の記録時刻（`02:41:15` / `09:09:00` / `09:13:09`）と **秒単位一致**（生 ZIP/RunId は `manual` 直下に不在のため `PARTIAL_RESULTS_MD_EXACT_SECOND` 留保）。
  - **`--no-host` 回避の記録**: `RESULTS.md` §3.2 にて `10:41:19 Q8 smoke`・`10:43:00 Q6 smoke`（`ROCm_Host 21,267.73 MiB` → `CPU model buffer` 移動、commit `-51.67 GiB`）および長文 12/12 件の正常終了を確認。ただし **HIP 内部の最初の失敗 API（根本原因）は未特定**、全モデル/全構成での解消とは断定しない。また現行高速化バイナリ（`w74` 等）とは別バイナリ。
- **判断候補**: **5 件限定の既知実験失敗履歴承認候補（YES）**。

### 3.2 `DEC-D3B`：`AppXDeploymentServer/Operational 2562` 本文欠落 31 件
- **対象 Record ID**: `Application 50822, 50823, 51879–51886, 52173–52184, 52698, 53209, 53222, 53225–53227, 54351, 54413, 54635`
- **確認済み事実**: R1 で 31/31 全件の原 XML 一貫（`MSIXDeployment` / `windows.applicationData` / `DeleteMachineFolder` / 既存フォルダ不在、Level 4、本文 NULL）を確認済み。12/24 `11:33Z` 以降 R2 終端まで再発 0 件。
- **判断候補**: **対象 31 件限定の履歴承認候補（YES）**。表示本文欠落全般・AppX 全般・Level 4 全般の自動除外は **禁止**。

---

## 4. R1 統合候補（`DEC-C1〜DEC-C10`, `DEC-TIME`, `DEC-WU`）

| 判断 ID | 対象 | 承認候補 | 重要留保 |
|---|---|---|---|
| `DEC-C1` | OpenSSH `SCM 7034`（`80390` + prior 16） | YES（範囲限定） | 通常電源断（`1074`）後。`7034` 全般自動除外禁止 |
| `DEC-C2` | Disk ID 11（`75271, 75279, 75301` + 11 月 2） | YES（留保付き） | Veeam/VDS/VSS 相関・内蔵 SSD 健全。当時デバイス同一性未確定 |
| `DEC-C3` | `Time-Service 158`（`80096/80098` 等 + R2 `80683/80684`） | YES（範囲限定） | `VMICTimeProvider` 仕様停止。NTP 未同期とは別問題 |
| `DEC-C4` | `DCOM 10016` BITS COM（`80097, 80678`） | YES（2 件限定） | `evox2-runner` 権限保護。ACL 緩和禁止 |
| `DEC-C5` | `DCOM 10016` 起動時定型 14 件 | YES（14 件限定） | 起動境界限定 |
| `DEC-C6` | 新規 WER 4 件（`54766/54767, 54941/54942`） | YES（4 件限定） | `EdgeUpdate 0x80070002` 2 事象。既知 39 組自動編入禁止 |
| `DEC-C7` | `BitLocker 24641`（差分 4 + prior 38） | YES（範囲限定） | `C: ProtectionStatus Off` と整合。設定変更禁止 |
| `DEC-C8` | `Firewall 2042`（差分 4 + prior 38） | YES（範囲限定） | `mpssvc Running/Automatic`。設定変更禁止 |
| `DEC-C9` | `Default Switch 63` ほか起動/停止境界 122 件 | YES（122 件限定） | 停止/起動境界限定。自動除外禁止 |
| `DEC-C10` | 旧 F1 2 件 / `VSS 13` / R1 増分 6 / R2 増分 4 | YES（範囲限定） | R2 増分は `158` 2 件＋M-02 `SPP` 2 件のみ |
| `DEC-TIME` | 時刻同期未完了（約 +11 秒進み） | バックログ管理 | 計測前再確認必須（次期ポーリング推定 `14:31 JST`、不確定） |
| `DEC-WU` | WU / BITS / DO 状態 | 開始前再確認 | 全ユーザー BITS/DO は通常権限 `UNKNOWN` 維持 |

---

## 5. 運用者への最終決裁事項

1. `DEC-D1`〜`DEC-D3B` および `DEC-C1`〜`DEC-C10` の個別承認可否（対象範囲限定・4 つの区別を明示）。
2. R2 時点で存在した `powershell.exe` PID `14264` の確認または終了（計測開始前）。
3. 別決裁事項：公式イベントカーソル更新可否、Codex A1 完了後の累積非 GPU 検証（B）・有人 GPU 検証（C1/C2）着手承認、計測直前の管理者 WU/BITS/DO/時刻同期再点検。
