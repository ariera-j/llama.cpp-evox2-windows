# HIP-5B-3B-R11C-R1 から R11D への引き継ぎ手順

## 1. 固定基準と再利用対象（再ビルド禁止）

- GitHub `main`: `a111fd7d32ad23ac30c894899e129a31c4744535`（Tree: `76b7231717e4db91ef59f39fce01cf3a322cc2ae`）
- 基準 R11C レビュー ZIP: `HIP-5B-3B-R11C-REVIEW-20261209.zip`（SHA-256 `d97024b2ba91d116c7d14c7b267c1247d275f0065d686da17a721301aae9cd03`）
- **固定後継 EXE（再ビルド・起動・再配置不要）**:
  - Windows 配置先: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`
  - サイズ: `162,304 B`
  - SHA-256: `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`
  - 静的検査結果: PE32+ x64、直接 HIP import なし、Delay Import Directory 空、直接依存 DLL 14 本は R9 と一致、h3n runtime 261 件配置済み。
- **保護対象 R9 固定 EXE**:
  - `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`（`147,456 B`、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`）は引き続き無変更保全する。

## 2. 最新確認済み実機情報と未承認イベント引き継ぎ

- OS build: `26300.10248`（26H2）
- boot RecordID: `73110` / boot FILETIME: `134412887985000000`
- GPU / LUID: Radeon 8060S / driver `32.0.32029.2010` / `luid_0x00000000_0x0000d704` / UMA `96 GiB`
- イベントカーソル: System `73288` / Application `48118`
- **未承認・引き継ぎ対象**:
  - 旧 System `72606`〜`72608`（BITS 開始種別往復・Amcache hive access history）の個別処置は未承認。
  - 現 boot（`73110`）の WER 再掲・その他イベントの個別処置は未承認。
  - Application `47474` の原発生 FILETIME は依然未取得。
  - R11D 開始前に最新 boot・イベント差分を再確認し、必要な個別処置承認を取得する。

## 3. Windows 実機での未実証事項（オフライン試験で代替不可）

以下は R11C-R1 オフライン検証では実証されておらず、R11D の Windows 実機試験で順次確認する。

1. 実効 DLL（MSVC CRT 3 本・UCRT 実ホスト・OpenMP・COMGR 遅延依存）のロード結果と閉包確定。
2. `PinnedFileGuard`（`FILE_SHARE_READ`）と Windows loader の共有モード互換性。
3. `internal-census-v1`（`K32EnumProcessModules` 2 回列挙・QPC 4 境界・sidecar 整合）の実機動作。
4. 実 SSH 切断時の Windows OpenSSH Job Object 挙動・`Invoke-PpConnection.ps1` の寿命・独立 `connect.py` / `run_pp.py` / observer の生存性（`CreateProcessW` breakaway 成功だけでは切断耐性の証拠としない）。
5. `Evox2BoundedStdinReader` と ThinkPad 側 `ssh_control_driver.py` の実 SSH パイプ越し 1:1 チャレンジ・ACK 動作および半開き/切断時の停止・回復。

## 4. R11D 実行順序（順序厳守・各段階個別承認）

### Step 1: 修正版配置・構文検査
1. 新規候補 stage（例: `C:\llama-build\automation\d53r11c-r1\candidate-source\`）を作成し、本 ZIP の `candidate-source/`（29 ファイル）のみを配置して SHA-256 を全件照合する。R11C の `d53r11c\runtime\`（後継 EXE＋261 件）はそのまま再利用し、上書きしない。
2. Windows 実機で以下を検証する（`-ExecutionPolicy RemoteSigned` を明示）：
   - PowerShell 5.1 AST 構文検査（全 `.ps1` / `.psm1`）、UTF-8 BOM、`$`+`input` 不在確認。
   - `Invoke-PpConnection.ps1` 内 C# (`Evox2DetachedLauncher`, `Evox2BoundedStdinReader`) および `PpGpuPdh.cs` の `Add-Type` コンパイル検査。
   - Windows Python (`python.exe -B -m py_compile`) による全 `.py` 構文検査（`run_pp.py`, `connect.py`, `external_lease.py`, `ssh_control_driver.py` 等）。

### Step 2: 通常権限による無害 CPU worker の正常単発
1. 通常権限 `evox2-runner`、隔離 `run-root`、無害 CPU worker（PP-A0 EXE は使用しない）、合成 GPU 観測を用意する。
2. ThinkPad 側から `python3 ssh_control_driver.py -- ssh <所定オプション> evox2-runner@192.168.240.38 powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File <stage>\live\Invoke-PpConnection.ps1 -ExternalLease ...` で単発起動する。
3. 確認項目：
   - `launch-isolation.json` の `heartbeat_mode = stdin_challenge`, `launcher_in_job`, `breakaway_succeeded`, `breakaway_error`。
   - R1 の `run_dir/outcome.json` が `state = candidate_pass` かつ `admission_lock_deferred = true` であること。
   - connector の `conn_dir/outcome.json` が `state = pass`, `terminal_commit_point = connector_outcome_publish` であること。
   - 元の回復窓内 3 点、`gpu-host` 終了監査、両 lock（`pp-a0-admission.lock`, `pp-a0-connection.lock`）の正常解放、`run_pp.py recover` の `pass` 応答。

### Step 3: 内部 DLL 採取・loader 互換性
1. 無害 Windows EXE/DLL で `PinnedFileGuard` (`FILE_SHARE_READ`) と Windows loader の互換性を確認する。
2. `K32EnumProcessModules` 2 回列挙、QPC 4 境界（`validate < begin <= end < teardown`）、`module-census.json` と `census-audit.json` の相互 SHA-256、短命退出・sidecar 欠測・`.tmp` のみの異常系を確認する。

### Step 4: 別承認による実 SSH 切断
1. 対象の単発制御 SSH 接続（または ThinkPad 側 `ssh_control_driver.py`）**だけ**を切断する（管理接続・ネットワーク・Windows OpenSSH サービスには触れない）。
2. 観測項目：
   - Windows launcher が生き残った場合でも ACK 欠測により `lease.json` 更新が即座に停止し、`<= 5,000 ms` 以内に `connect.py` の単調時計で失効すること。
   - 独立 `connect.py` / `run_pp.py` / observer が生存すること（もし `sshd.exe` Job 制約で道連れ終了した場合は権限変更・サービス化へ進まず HOLD）。

### Step 5: 停止・回復・最終判定・lock 保全確認
1. 所有 handle で無害 worker が停止・退出すること。
2. 元の 30 秒窓内で回復 3 点、`gpu-host` 終了監査、`outcome.json`, `external-lease-summary.json`, `journal.jsonl` が保存されること。
3. 元 run の正式判定が `hold` であり、`pp-a0-admission.lock` と `pp-a0-connection.lock` の両方が保全されること。
4. 再接続後の `run_pp.py recover` で元 run のファイルが 1 バイトも変化せず `hold` が返ること、次回起動が拒否されること、失効後の lease 復活が拒否されること。

### Step 6: 現 boot の GPU 適格化
- 現 boot（`73110` または最新 boot）のイベント個別処置承認、画面・Windows Update・P-MODE・idle PDH・実効 DLL 閉包 pin を確定する。

### Step 7: 別承認による `small-2-valid`
- Step 1〜6 がすべて PASS した後に限り、別承認で固定 R11C 後継 EXE（`d53r11c\runtime\evox2-pp-a0.exe`）による `small-2-valid` 単発（`seed=1, T=2, E=32, 1 op, device=504,684,960 B, host=202,461,096 B`）を実施する。
- HIP-5C は本工程とは別工程とする。
