# Windows 実行入口の記録

未承認の `capsule.UNAPPROVED.json` と `connection.BLOCKED.json` はレビュー用。以下は再開条件を満たし、最新のカーソルと承認ハッシュを確定した後の入口。予定rootは `C:\llama-build\automation\d53r10br4-c01`。提案環境の各値はプロセススコープに限る。SSH切断から独立したWindows側の実行・回復構成を先に承認する。

```powershell
$stage = 'C:\llama-build\automation\d53r10br3b-c01\retry-ready\candidate-source'
$root = 'C:\llama-build\automation\d53r10br4-c01'
$python = 'C:\Python314\python.exe'
$pythonHash = 'e67f33a86fc64a07798a136af126f38a8e0d3c0a25787c635fb1678c2b66b12a'

& $python -B (Join-Path $stage 'r1\run_pp.py') check $root $approvedCapsule --approval-sha256 $approvedCapsuleHash
& (Join-Path $stage 'live\Invoke-PpConnection.ps1') -Python $python -PythonSha256 $pythonHash -Root $root -Capsule $approvedCapsule -Config $approvedConfig -ApprovalSha256 $approvedCapsuleHash -ConnectionSha256 $approvedConfigHash
```

run IDに対応する監督outcomeは `<root>\<run-id>\outcome.json`。接続outcomeは `<root>\<run-id>.connection\outcome.json`。中断時は `run_pp.py recover <root> <run-id>` と実機ログを照合する。終了確認と新規承認を優先し、既存のlockを自動解除しない。
