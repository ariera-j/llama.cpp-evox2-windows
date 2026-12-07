# HIP-5B-3B Windows live 適格化・独立 EXE ビルド

**全体 HOLD。B1 の読み取り preflight で停止。** ディスプレイクラス配下の保護キー列挙を runner が拒否された。PowerShell は終了値1、判定 stdout 0 bytes。boot、RAM/commit、P-MODE、イベントカーソルの合格判定は未成立。実機 stage は未作成。 [原 stderr](evidence/preflight.stderr)

| 工程 | 判定 | 今回の証拠 |
|---|---|---|
| B0 | PASS | 固定3 ref、ZIP・SHA256SUMS・47/47、元3Aとの差分2ファイル。Python 構文と PS 単一 BOM・予約変数を検査。R1 76 PASS / 1 SKIP。元3A 19＋追加22 PASS、全41件31.879秒。補助 gate 12 PASS |
| B1 | HOLD | 固定文書15 blob、origin/main 一致、作業ツリー clean。preflight の driver 読取りで停止。転送・実機 parser 未実施 |
| B2 | SKIP | 常駐 presence、周期、age、observer 解放未測定 |
| B3 | SKIP | 単発0回、反復0回。現 boot binding、所要時間、負荷、回復未測定 |
| B4 | SKIP | Windows native RAM/finish・lock・解放未検証。ThinkPad 正常子171 ms・exit 0、EOF ラッチから exit 30 ms・exit -15。両子解放。RAM競合はモック |
| B5 | SKIP | 参照は DLL 11＋data 250、固定ヘッダ3。実機 runtime pin、import lib 2、ABI・module census 未確認 |
| B6 | SKIP | dry-run、compile/link、PE 検査は未実施。Windows EXE なし |

既存 SKIP 1件は非公開イベント原本依存。元3Aから変更された既存実行コードは r1/run_pp.py と live/connect.py。 [来歴](SOURCE-MANIFEST.tsv)

SSH 2件、SCP 0件、実機操作・GPU反復の手動承認要求 各0件、実機同一条件再試行0件。最初の SSH の BOM エラーと preflight 拒否の原ログを保全した。既存 HIP-5B-2B の公式 14 PASS / 0 FAIL / 1 HOLD / 5 SKIP を履歴として維持する。PP-A0 GPU 実行、明示 GPU 割当、GitHub 書き込みは各0件。 [操作記録](COMMANDS.md)

再開時の限定修正候補は driver を既存 Get-Evox2SystemMetadata の Win32_VideoController 読取りで取得し、Radeon 8060S の一意性と版・日付を検査すること。UMA は既存の別経路で確認する。今回この候補の実機取得可否は未検証。 [B1 原スクリプト](evidence/preflight.ps1)
