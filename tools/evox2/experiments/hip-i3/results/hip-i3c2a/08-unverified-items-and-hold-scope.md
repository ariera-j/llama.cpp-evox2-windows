# 8. 未確認事項およびHOLD範囲

## 8.1 今回のGO範囲

- レビュー済み成果物（B2-1 ZIP 27ファイル、B1-1 ZIP 21ファイル）の完全性
- Linux側オフラインmock（57 PASS / 1 SKIP、model入口exit 3拒否）
- Windows実行環境（CPython 3.14.9、PowerShell 5.1、SID、staging/出力先ACL・reparse、実機健全性）の確認
- 固定ツール14ファイルの安全な配置および転送前後SHA-256一致

## 8.2 未検証として残す事項（非モデル実機試験のPASSとは扱わない）

- Windowsネイティブイベント（`Local\Evox2I3Load-*` のWin32作成・DACL・auto/manual-reset・衝突）
- `Popen._handle` によるPID / creation FILETIME照合と `TerminateProcess`
- OpenSSH + PowerShell 5.1 経由の標準入出力・EOF伝達・終了コード・切断挙動
- 通常dummy起動および故障注入（C2-D1〜D4）
- 実資源監視（`Monitor-LlamaProcess.ps1`, `Monitor-Evox2RamDetail.ps1`, `evox2-adlx-gpu-monitor.exe` のライブ接続、非モデル経路はすべて `monitor_source=synthetic`）
- 実モデルロード（**HOLD維持**）
