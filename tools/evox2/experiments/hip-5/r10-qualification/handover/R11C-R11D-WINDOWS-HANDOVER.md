# R11C / R11D Windows 実機引き継ぎ手順（R11A + R11B 統合版）

本レビュー ZIP には、R11A の `pp-source/`（無変更継承）と R11B の最終 `candidate-source/`（R11A 内部DLL採取検証＋R11B 外側制御lease・独立単発起動・切断後回復継続）が一式収録されており、R11C 以降で複数旧候補から再組立する必要はない。

## 0. 現 boot・Windows Update 再確認（R11C 開始前の必須前提）

- 運用者が R11A 作業中に Windows Update 要求に伴う EVO-X2 再起動を予定していたため、再起動完了・更新結果・現 boot は未確認である。
- 前回確認済み boot（`RecordID 72414` / `FILETIME 134411983495000000` / `LUID luid_0x00000000_0x0000d836` / `System 72608` / `Application 47630`）の binding・承認・イベントカーソルを新 boot へ無条件流用してはならない。
- 後続 Codex は R11C 開始前に OS 版・ドライバ・SDK・現 boot (`Kernel-General 12`)・P-MODE・Windows Update 状態・System/Application イベント差分を確認し、GPU 観測経路が無変更の範囲で R3B の B3-2 PASS を適用する。

## 1. R11C：新規隔離 stage ビルド・静的検査・配置照合

1. R11A の [WINDOWS-BUILD-AND-STATIC-PLAN.md](WINDOWS-BUILD-AND-STATIC-PLAN.md) を継承し、新規隔離 stage（例: `C:\llama-build\automation\d53r11c\`）で `pp-source/` から後継 `evox2-pp-a0.exe` をビルドする（R9 固定 EXE `d53r9c` は無変更保全）。
2. R8 の PowerShell ABI 正規表現処理は再使用せず、R9 の `static-b5-audit.json` を再利用し、`dumpbin /headers /imports /dependents` で PE32+ x64、`K32EnumProcessModules` / QPC 系 import、直接 HIP import 不在を確認する。
3. Windows PowerShell 5.1 パーサーおよび UTF-8 BOM・`$input` 不在を `live/Invoke-PpConnection.ps1` を含む全 `.ps1` で検証する。
4. `candidate-source/` 一式（`live/external_lease.py`, `live/Invoke-PpConnection.ps1`, `live/connect.py`, `r1/supervisor.py`, `r1/run_pp.py` 等）を隔離配置し、全 SHA-256 を固定する。
5. 承認済み検索環境下で解決される MSVC CRT 3 本・UCRT 実ホスト・OpenMP (`libomp140.x86_64.dll`) の正規絶対パス・由来・版・サイズ・SHA-256 を無害検査で確定する。

## 2. R11D 前半：無害 CPU worker 単発・実 SSH 切断試験（別承認）

- **環境**: 通常権限 `evox2-runner`、隔離 `run-root`、GPU なしの無害 CPU worker、GPU 観測のみ必要範囲で合成。
- **試験 1（正常単発）**: `Invoke-PpConnection.ps1 -ExternalLease` で単発起動し、正常終了・回復 3 点・`gpu-host` 終了監査・両 lock 解放を確認。併せて `launch-isolation.json` の `launcher_in_job`, `breakaway_succeeded`, `breakaway_error` を記録する。
- **試験 2（実 SSH 切断 1 回・別承認）**:
  - 対象の単発制御 SSH 接続**だけ**を切断する（運用者管理接続・ThinkPad ネットワーク・Wi-Fi ルータ・Windows SSH サービス自体は停止禁止）。
  - Windows ローカル手動起動は切断耐性の代替証拠にしない（障害切り分けが必要な場合のみ別承認）。
  - 確認項目:
    1. 切断後も Windows 側の独立 `connect.py` / `run_pp.py` / 生存 observer が生存すること。
    2. 外側 lease 失効（`<= 5000 ms`）または EOF 通知により不可逆 stop ラッチが発火し、所有 handle（必要に応じ複製 handle）で worker が停止・退出すること。
    3. 内部観測 pipe が維持され、元の 30 秒窓内で回復 3 点・`gpu-host` 終了監査・ローカル証跡（`outcome.json`, `external-lease-summary.json`, `journal.jsonl`）が保存されること。
    4. 元 run の判定が `hold` のまま維持され、`pp-a0-admission.lock` および `pp-a0-connection.lock` が保全されること。
    5. 残留プロセスなし、失効後の新規 worker 起動なし、再接続後の `run_pp.py recover` による読取り専用回収で元 run のファイルがバイト単位で不変かつ lease 復活不可であること。
- **重要（Job Object 制約時の扱い）**: もし `sshd.exe` の Job Object が `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` かつ breakaway 不可のため `connect.py` が切断と同時に強制終了した場合は、権限変更・サービス化・常設タスク化へ独断移行せず **HOLD** として報告する。
- **R11A 未検証事項の同時確認**: 無害 Windows worker で `K32EnumProcessModules` 2回列挙・QPC 4境界・`PinnedFileGuard` (`FILE_SHARE_READ`) と Windows loader の互換性を確認する。

## 3. R11D 後半：PP-A0 最小 fixture (`small-2-valid`・別承認)

- R11D 前半・内部 DLL 採取・閉包 pin・loader 互換性・現 boot 安全条件のすべてが成立した後に限り、別承認で実施する。
- 固定条件: `small-2-valid` (`seed=1`, `T=2`, `E=32`, `1 op`, `device=504,684,960 B`, `host=202,461,096 B`, 全 51,200 点照合)。
- 新後継 EXE SHA-256・確定閉包 pin・現 boot binding で新規 capsule/config を確定し、単発実行で `module-census.json` / `census-audit.json` / `result.json` / 回復 3 点 / 終了監査を検証する。
- HIP-5C は最小 fixture 適格化 PASS 後の別工程とする。
