# 2. Python構文検査およびオフラインテスト結果

## 2.1 Python構文検査

```sh
python3 -m py_compile review/hip-i3b2-1/*.py
```

- 終了コード: `0`（全Pythonファイルの構文検査通過）

## 2.2 B2 ユニットテスト（58件）

```sh
HIP_I3_B1_DIR=/home/antigravity/workspaces/evox2-controller/review/hip-i3b1-1 \
PYTHONDONTWRITEBYTECODE=1 \
python3 -m unittest discover -s review/hip-i3b2-1 -p 'test_run_hip_i3_load.py' -v
```

- 実行結果: `Ran 58 tests in 13.788s` -> `OK (skipped=1)`
- 内訳: **57 PASS / 1 SKIP**
  - `ModelReplay` 群: 全件PASS（`HIP_I3_B1_DIR` によりB1-1展開先を参照）
  - `WindowsNative.test_native_manual_auto_and_collision`: `skipped 'requires separately approved Windows native non-model test'`

## 2.3 controller `model` 入口の拒否確認（SSH未起動）

```sh
PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/run_hip_i3_load.py model \
  --approval /nonexistent \
  --approval-sha 0000000000000000000000000000000000000000000000000000000000000000 \
  --out-root /tmp/nonexistent
```

- 標準出力/エラー出力: `HOLD: executable model mode is disabled in B2 review`
- 終了コード: `3`
- SSHは起動せず即座に拒否された。
