# 2. D4全切断試験結果およびD4-B引き継ぎ情報

## 2.1 Controller実行コマンドと結果

```bash
PYTHONDONTWRITEBYTECODE=1 python3 review/hip-i3b2-1/windows_dummy_fault_harness.py controller \
  --capsule review/hip-i3c2d4/capsules/1e10aae80eec46278a9e30f5a979251c.json \
  --approval-sha 2ae7b80b1098ab32e27acceef629e4879a644368ff2a4c19fd69585afb95d307 \
  --python-exe 'C:\Python314\python.exe' \
  --out-root review/hip-i3c2d4/runs
```

- **開始時刻**: `2026-11-30T00:29:53,192626995+09:00`
- **終了時刻**: `2026-11-30T00:29:55,080022565+09:00`（約1.89秒）
- **標準出力**: `UNCONFIRMED monitor_source=synthetic review/hip-i3c2d4/runs/1e10aae80eec46278a9e30f5a979251c`
- **実終了コード**: `1`
- **`result.json`**:
  ```json
  {"status":"UNCONFIRMED","reason":"requested local SSH disconnect; remote exit requires recovered evidence"}
  ```
- **生成ファイル**: `fault-capsule.json` (2,210 B), `result.json` (108 B), `ssh.stderr.log` (222 B), `raw/` (空ディレクトリ；切断前に回収を行わない仕様のため)

## 2.2 未確認事項（D4-A時点では確認不能）

- 実機supervisorの終了・終了コード
- 対象dummyの終了・終了コード（期待: 協調終了コード `2`、grace内、terminateなし）
- 実際の停止理由（`upstream disconnected` または `upstream lease expired`）
- PID / creation FILETIME
- namedイベントの解放
- 原ログ5ファイルおよび `.raw-manifest.json` の完全保存
- 実機資源回復・残留プロセスなし

## 2.3 D4-Bへの引き継ぎ情報

- **run_id**: `1e10aae80eec46278a9e30f5a979251c`
- **capsule絶対パス（controller側）**: `/home/antigravity/workspaces/evox2-controller/review/hip-i3c2d4/capsules/1e10aae80eec46278a9e30f5a979251c.json`
- **capsule SHA-256**: `2ae7b80b1098ab32e27acceef629e4879a644368ff2a4c19fd69585afb95d307`
- **ローカルrunディレクトリ**: `/home/antigravity/workspaces/evox2-controller/review/hip-i3c2d4/runs/1e10aae80eec46278a9e30f5a979251c`
- **実機runディレクトリ**: `C:\llama-build\_logs\codex\hip-i3b2\1e10aae80eec46278a9e30f5a979251c`
- **実機側期待manifestパス**: `C:\llama-build\_logs\codex\hip-i3b2\1e10aae80eec46278a9e30f5a979251c.raw-manifest.json`
- **実機側期待原ログ**: `supervisor.jsonl`, `driver.jsonl`, `driver-config.json`, `child.stdout.log`, `child.stderr.log`
