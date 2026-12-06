# HIP-5B-2A 作業コマンドと記録

実装・オフライン検証の手動承認要求 0 件。共有ディレクトリへの新規 ZIP 公開で 1 件を要求する。公開・照合結果は ZIP 外の最終応答に記録する。実機操作、SSH/SCP、GPU、EXE の configure/build、GitHub 書込み、権限・認証変更は各0件。

| 作業 | 実施内容 |
|---|---|
| handover | `cp`、`sha256sum`、`unzip -q` を隔離領域で実施。共有 ZIP は SHA-256 一致後に抽出し `sha256sum -c SHA256SUMS` |
| 運用正本 | `git -c credential.helper= ls-remote` の3 refs、`curl -fsSL` の固定 raw と GitHub API recursive tree、`cmp`。 `rg`、`cat`、`sed` で既存ソースと台帳を調査 |
| 監査修正 | HIP-5B-1 の Python audit を `cp` し1条件を追加。 `diff -u --label a/pp-a0/pp_a0_io.py --label b/pp-a0/pp_a0_io.py` の exit 1 は差分あり |
| Python | `python3 -B test_supervisor.py <HIP-5B-1 CPU worker> <HIP-5B-1 CPU schema test> results/fault-injection.csv`。入力は test_supervisor.py の合成 fixture。CPU EXE は既存のレビュー証跡生成用を使用 |
| 無害な子 | `python3 -B qualify_driver.py results/qualification-local`、原因修正後に新規 `results/qualification-retry` と `results/qualification-final` で再試験。最初の run の原データを隔離入力に保全し、失敗診断を収録 |
| PP-A0 回帰 | 隔離した patched audit と 5B-1 `test_offline.py`、固定 HIP2A の `fixtures.py`、既存 CPU-only worker/exe で `python3 -B -u test_offline.py ...` を再実行 |
| 静的検査 | Python 標準 `ast.parse`、PS ファイルの BOM・CRLF・予約変数を byte 照合。Windows PowerShell は ThinkPad 上で未実行 |
| 封印 | Python 標準 `hashlib`、`zipfile`、`sha256sum -c SHA256SUMS`、`unzip -t`。公開先を非上書きで作成し、mode 0640、SHA-256 とローカル版の byte 一致を確認 |

GPU、Windows、過去の非公開生 XML の再試行は0件。最初の無害なローカル実行はレコード保存後の Python shutdown failure。最終試験は正常 run exit 0、切断 HOLD exit 1 と stderr 空を検査した。 [初回障害](results/initial-failure.log) · [最終ログ](results/qualification.log)

再現では新規 `results-local/` を先に作成し、HIP-5B-1 の CPU-only worker と schema test の絶対パスを使用する。Windows 依存の手順は [非GPU 適格化](HIP-5B-2B-WINDOWS-QUALIFICATION.md)。
