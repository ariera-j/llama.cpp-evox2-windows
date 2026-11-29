# 1. 実機読み取り専用監査・原ログ回収・SHA-256照合

## 1.1 実機読み取り専用監査結果（EVO-X2）

- **対象runディレクトリ**: `C:\llama-build\_logs\codex\hip-i3b2\1e10aae80eec46278a9e30f5a979251c`（`RUNDIR_EXISTS=True`, `REPARSE=False`）
- **実機manifest**: `C:\llama-build\_logs\codex\hip-i3b2\1e10aae80eec46278a9e30f5a979251c.raw-manifest.json`
  - `RM_EXISTS=True`, `RM_SIZE=543`, `RM_SHA=4612cf19c68d99c2ea293743d669c96e0954f6685637987b3d03ace255e56017`
- **実機capsule SHA-256**: `2ae7b80b1098ab32e27acceef629e4879a644368ff2a4c19fd69585afb95d307`（D4-A原本一致）
- **残留プロセス**: `POST_PROCS=0`（`python|llama|evox2|dummy|cmake|ninja|clang|adlx|test-backend-ops` なし）
- **OS起動時刻**: `2026-11-28T11:39:40.0575102+09:00`（D4-A事前と同一起動期間）
- **P-MODE**: `Performance`（`RawValue=1`、`ProbeSucceeded=true`）
- **実機資源回復（実測値；合成監視値とは別）**:
  - 事前空きRAM `24.871 GiB` -> 事後空きRAM `24.894 GiB`（`26,730,049,536 B`）
  - 事前Commit `9.021 GiB` -> 事後Commit `8.980 GiB`（`9,642,455,040 B` / 上限 `137,060,225,024 B`, `7.04%`）
- **Namedイベント確認（`OpenEventW`）**:
  - 確認プロセスは Windows Session `0`。
  - インラインプローブ文字列の二重バックスラッシュにより `start`, `stop`, `heartbeat` すべて `OpenEventW` が `0`（`GetLastError=123` `ERROR_INVALID_NAME`）を返したため、namedイベント残存は **未確認** とする（`POST_PROCS=0` により全保持プロセスの終了は確認済み）。

## 1.2 原ログ回収およびSHA-256照合

`scp -B` により実機manifestおよび原ログ5ファイルを明示指定で回収し、改行変換・再エンコード・追記なしで保存した。

| ファイル | サイズ (B) | 実機実測 / manifest SHA-256 | 回収側ローカル SHA-256 | 判定 |
|---|---:|---|---|---|
| `remote-manifest.json` | `543` | `4612cf19c68d99c2ea293743d669c96e0954f6685637987b3d03ace255e56017` | `4612cf19c68d99c2ea293743d669c96e0954f6685637987b3d03ace255e56017` | 一致 |
| `child.stderr.log` | `0` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 一致 |
| `child.stdout.log` | `13` | `d76cde68e03f8b4dc69ba6c8454746edadafe7ecd7513621b1b7218dc3473ac5` | `d76cde68e03f8b4dc69ba6c8454746edadafe7ecd7513621b1b7218dc3473ac5` | 一致 |
| `driver-config.json` | `498` | `1a47076d049e267492b969c92647173a90754b3d15e88e61f434a53d9dce87ca` | `1a47076d049e267492b969c92647173a90754b3d15e88e61f434a53d9dce87ca` | 一致 |
| `driver.jsonl` | `104` | `d9352dec712cd9257ee1ae246070eaa18369b6096f0dbbe5f08e60c56ab6846c` | `d9352dec712cd9257ee1ae246070eaa18369b60c56ab6846c` | 一致 |
| `supervisor.jsonl` | `3033` | `f660d3a8f6fa9beaefce8ed14b8407bd6c100d07148b6d0da49af5543fd80bb6` | `f660d3a8f6fa9beaefce8ed14b8407bd6c100d07148b6d0da49af5543fd80bb6` | 一致 |
