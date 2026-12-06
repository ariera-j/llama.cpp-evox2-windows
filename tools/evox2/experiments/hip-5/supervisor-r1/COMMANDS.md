# HIP-5B-2A-R1 作業記録

実装・オフライン検証の手動承認要求は0件。共有 ZIP の公開で1件を要求する。実機・GPU・ビルド・GitHub 書込み各0件。

- 隔離先で `cp`、`sha256sum -c`、`unzip -q` を実行し、基準 ZIP と SHA256SUMS、43ファイルを照合。 `git -c credential.helper= ls-remote` で指定参照を再確認し、固定 SHA の公開正本を `curl -fsSL` と `cmp` で照合した。調査の出力制限用パイプで `cut: Broken pipe` が出たため、関連ソースの読み取りを分けて実施した。
- 元版で `PYTHONPATH=../input/baseline python3 -B ../input/baseline-reproducer.py results/baseline-reproduction.csv --baseline`。テストスクリプトは R1 の試験コードの隔離コピー。
- R1 で `python3 -B test_recovery_r1.py results/recovery-r1.csv`。最初は試験 helper が RAM 3 GiB による HOLD の後も GPU を送って「閉鎖済み」の例外になった。安全ケースでは異常フレームを直接投入し、以降の正常フレームの拒否を別試験で確認した。再試行は pipefail を有効にして実行した。
- `python3 -B test_supervisor.py ../../hip-5b-1-20261206/pp-a0-cpu-final ../../hip-5b-1-20261206/pp-a0-test-final results/fault-injection.csv`。既存 CPU-only 証跡バイナリを再利用し、再ビルドはしていない。既存テストと PP-A0 audit は元2Aと byte 一致。
- `python3 -B qualify_driver.py results/qualification`。正常 run と EOF による HOLD・解放を実行。Windows・GPU は起動していない。
- `ast.parse`、`cmp` で静的照合。 `diff -u` で差分を保存。Python の `zipfile` と `hashlib`、`sha256sum -c`、`unzip -t` でアーカイブを照合する。
