# ThinkPad上の実行記録

- 公開GitHub読取りは `git ls-remote`。指定3 refを確認。既存の固定main cloneからAGENT-RULESと関連runbookを読み取り、変更なし。
- 元ZIPを新規隔離ルート `hip-5b-3a-r1-20261206` に `cp` し、ZIPと内部マニフェストSHA-256、CRC、列挙40件を確認後にbaselineへ展開。baselineと別の `review` を作業先とした。元3A成果物・既存worktreeへの書込みなし。
- 回帰入力のCPU専用バイナリ2件は先行工程からコピーし、元マニフェスト照合後に使用。今回はビルドなし。

```bash
# 隔離ルートをカレントにする。比較元はマニフェスト照合済みの baseline。
base=$PWD
cd review/r1
python3 -B test_supervisor.py "$base/pp-a0-cpu" "$base/pp-a0-test" "$base/replay-baseline.csv"
python3 -B test_recovery_r1.py "$base/replay-recovery.csv"
cmp "$base/replay-recovery.csv" "$base/baseline/results/r1-recovery.csv"
python3 -B qualify_driver.py "$base/replay-qualification"
cd ..
python3 -B -m unittest discover -v -s tests
```

固定mainの `windows-qualification/helpers/qualify_windows.py gate` も `PYTHONPATH` に修正後R1を指定してローカル実行した。 `diff -u` で変更内容、Python `compile` とBOM検査で静的確認。ZIPをローカルで排他作成し、内部SHA-256、CRC、順序・メンバーを照合した。共有配置は新規名へ排他的に公開し、配置後にハッシュと0640を照合した。配置実績は最終報告に記載。

失敗・再試行は実機0件。3Aの既存試験と追加試験を個別実行し、差分確定後に同一テスト入口で再実行。テスト中のHOLD、EOF、queue・lockの失敗は故障注入の期待結果。EVO-X2、GPU、ビルド、GitHub書込みは各0。
