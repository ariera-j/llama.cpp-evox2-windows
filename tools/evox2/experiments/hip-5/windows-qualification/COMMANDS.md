# 実行コマンドと失敗・再試行

SSH 17、SCP 2。SSH はすべて `-F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes -o ConnectTimeout=10`。公開・回収とも既存の認証を使用した。実機操作の手動承認要求は0、共有公開の要求は1。SSH の既存 transport 警告は stderr に保持。鍵・認証・システム実行ポリシーの変更は0。プロセス限定の `-ExecutionPolicy RemoteSigned` は RUNBOOK の実行形を使用。

| 段階 | コマンドと結果 |
|---|---|
| B0 | `cp`、`sha256sum -c`、`unzip`、`git -c credential.helper= ls-remote`、`curl -fsSL`、`cmp`、Python AST/BOM 検証。 `python3 -B test_recovery_r1.py …` と `python3 -B qualify_windows.py gate` をローカル実行。固定 stage は `make_stage.py` で ZIP 化 |
| B1 読取1–3 | 初回 `powershell … -Command -` の exit 0 に stdout 証跡がなく HOLD。2回目は平文 scriptblock stdin で既定ポリシー下の Import-Module 拒否。3回目は既存運用のプロセス限定 RemoteSigned を適用し、同一の読み取り preflight を完了。続く試験は gate 成立後に初めて起動 |
| B1 stage | `New-Item` で未使用 専用一時ステージ を作成、`scp` で stage.zip を一括送信。 `Get-FileHash`、`Expand-Archive`、manifest の12ファイルを検証。ThinkPad 正規化 diff の初回は先頭 `./` の除去を誤り、修正した照合で一致。初回 diff の時点では B2 未起動 |
| B2 | `Run-B2B.ps1 -Phase B2` が PS5.1 parser と `<固定 Python 3.14.9> -B qualify_driver.py evidence-B2\qualify-runs` を実行。子2件、当初の回復、ファイル記録 PASS |
| B2 post | PID/FILETIME 照合、HOLD lock、両イベントの JSON を取得。in-process collector 終了後に未設定の `LASTEXITCODE` を比較した外側 wrapper が exit 1。保存済み2件の release と両チャネル count=0 をローカル JSON で照合し、別の読み取り preflight で RAM/commit、boot、P-MODE、両カーソルを再確認。B2 子の再実行は0 |
| B3 | `Run-B2B.ps1 -Phase B3`、R1 22 と helper 12（合成11、無害な実子1）。後続前に preflight 読み取りを再実行 |
| B4 | `Run-B2B.ps1 -Phase B4` が `qualify_windows.py ram` と `Get-Evox2SystemMemory` を取得。別 SSH で原記録を読み、`analyze_ram.py` で比較。後続前に preflight 読み取りを再実行 |
| B5 | 元 collector をネイティブ Windows PowerShell `-File` で一度起動して fixture 不在確認後、`Run-B2B.ps1 -Phase B5`。有限イベント差分、controlled PID/FILETIME、named event の出現・解放を記録 |
| B6 | preflight 読取り、冷間 presence 3回・空イベント1回を QPC 計時。 `Get-FileHash` と `Compress-Archive` で42 raw を収集し `scp` で回収。Linux unzip の Windows パス区切り警告で停止した抽出は保存し、別の隔離フォルダで区切り検査付き Python ZIP 読取・全 SHA-256 を照合。実機の追加動作は0 |
| 公開 | ローカルで source manifest と checksum、review ZIP を生成し整合性を確認。共有側に mode 0640 で排他公開・配置後照合 |

[実機 helper（原版）](../SOURCE-MANIFEST.tsv) · [preflight body（原版）](../SOURCE-MANIFEST.tsv) · [SSH/SCP（原版）](../SOURCE-MANIFEST.tsv) · [最終評価](HIP-5B-2B-REPORT.md)
