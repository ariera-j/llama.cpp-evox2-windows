# HIP-3D FP3 GET_ROWS 限定直列監督ツール（検証時固定成果物）

> [!WARNING]
> 本ディレクトリに収録されている `run_hip3d_suite.py`（固定版）は、**HIP-3D/E 検証時の `main` SHA（`bed600b820ab6b14ba074a3e876985b8993fc3ae`）・ビルド SHA（`ce6ce3646d7da98b028447b8f42697c78f26f897`）・worktree（`C:\llama-build\automation\w68`）を含む歴史的な検証成果物**です。`main` 更新後も固定版の `main_sha` を書き換えていません。再実行には新しい固定情報の確認と別途承認が必要です。

## 1. 収録ファイル

| ファイル | SHA-256 | 説明 |
|---|---|---|
| `run_hip3d_suite.py` | `7c30403e85d921c41e833f2236c5bd937de4cb3e129e441ffffe776350b44cc6` | HIP-3D/E 実機検証済み固定版監督ツール |
| `test_run_hip3d_suite.py` | `6e9d10b8186049ee6ea9484fd515573906a07102f31aff9d63ca52ece32c1bca` | オフライン mock 単体テスト（16 テストグループ） |
| `hip3d-handoff-20261129.json` | `001434e66865ff1064bdc11b43bdcd3e083361b115ce1f9e875e689285dbf253` | HIP-3C 引き継ぎ固定情報 JSON |
| `HIP-3D-1-SELF-REVIEW-20261129.md` | `ac7e9e76bede78f6d8c8bd4172e69e5f2f07bf832e1b9a54577d545788313c10` | HIP-3D-1 / 1A / 1B 自己レビュー報告書 |
| `hip3c-preflight-stop-20261129.md` | — | controller 側 HIP-3C-1 初回停止記録 |
| `hip3c-build-and-verify-20261129.md` | — | controller 側 HIP-3C-2〜4 ビルド検証記録 |
| `results/hip3d-preaudit-20261129-summary.json` | `d22a5d81834f72e76aa1e3f8d29659a2038a1952401358a210ddc7de778420ce` | HIP-3D-2 pre-audit summary（`overall_status=PRE_AUDIT_PASS`） |
| `results/hip3d-full-20261129-summary.json` | `e39f599d7e112eefc68a9a25e348b3d71842834c50b39907a481d84a335fd2c0` | HIP-3E 全 9 ケース直列検証 summary（`overall_status=PASS`） |
| `results/hip3d-full-20261129-logs/SHA256SUMS` | `069c39185c4c66d18fff8a3e772eb288a118f2708f084fc1c44f96e46857b868` | 回収原ログ 36 ファイルの `SHA256SUMS` |

## 2. 復元方法と実行時のディレクトリ構成

`run_hip3d_suite.py` は実行時のコントローラー側配置（`review/hip3d/run_hip3d_suite.py`）を前提としており、デフォルトで相対パス `../hip3c/hip3d-handoff-20261129.json` を参照します。

本ディレクトリからローカル mock テストを再実行する場合は、以下のように `hip3c/` を復元して実行するか、`run_suite(..., handoff_path=...)` で明示指定してください。

```bash
# 例: 一時ディレクトリに controller 実行時の配置を復元して mock テストを実行
mkdir -p /tmp/hip3d-verify/hip3c /tmp/hip3d-verify/hip3d
cp tools/evox2/experiments/hip3d/hip3d-handoff-20261129.json /tmp/hip3d-verify/hip3c/
cp tools/evox2/experiments/hip3d/run_hip3d_suite.py /tmp/hip3d-verify/hip3d/
cp tools/evox2/experiments/hip3d/test_run_hip3d_suite.py /tmp/hip3d-verify/hip3d/
PYTHONPATH=/tmp/hip3d-verify/hip3d python3 -m unittest discover -s /tmp/hip3d-verify/hip3d -p "test_run_hip3d_suite.py" -v
```
