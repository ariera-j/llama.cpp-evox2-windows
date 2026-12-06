# 初期 HIP-5B-2A（履歴・HOLD）

初期テストは 54 PASS / 0 FAIL / 1 SKIP。独立レビューで回復 3 連続後の RAM 低下、競合プロセス、GPU メモリ増加の誤 PASS が判明し、Windows 適格化への移行は HOLD。現在の候補は [R1](../../supervisor-r1/HIP-5B-2A-R1-REPORT.md)。 [初期実装の報告](HIP-5B-2A-REPORT.md) · [初期 3 ケースの記録](../../supervisor-r1/results/baseline-reproduction.csv)

`run_pp.py.txt` と `supervisor.py.txt` は初期 2A のバイト列を保全したテキスト。誤 PASS のオフライン再現時のみ、新規一時フォルダへ `.py` 名で復元する。

```bash
set -euo pipefail
here=$PWD
stage=$(mktemp -d)
cp run_pp.py.txt "$stage/run_pp.py"
cp supervisor.py.txt "$stage/supervisor.py"
cp ../../supervisor-r1/{events,test_recovery_r1,test_supervisor}.py "$stage/"
mkdir "$stage/pp-a0"
cp ../../supervisor-r1/pp-a0/pp_a0_io.py "$stage/pp-a0/"
cd "$stage"
python3 -B test_recovery_r1.py baseline-reproduction.csv --baseline
cmp baseline-reproduction.csv "$here/../../supervisor-r1/results/baseline-reproduction.csv"
```

初期 ZIP の R1 と同じファイルはバイト単位で照合済み。復元先が必要な場合は [原本対応表](../../SOURCE-MANIFEST.tsv) を参照する。 [R1 修正差分](../../supervisor-r1/R1.patch)
