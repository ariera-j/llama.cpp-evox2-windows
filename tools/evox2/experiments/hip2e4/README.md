# HIP-2E-4 実験用直列監督ツール（検証時固定成果物）

> [!WARNING]
> 本ディレクトリに収録されている `run_hip2e4_suite.py`（固定版）は、**HIP-2E-4 検証時の `main` SHA（`d0bf0911c135594e19038488613f9211a1dd5a3e`）・ビルド元 SHA（`04962bb45a0a933245404ae76311e7e4ee11e67d`）・worktree（`C:\llama-build\automation\w65`）を含む検証時の固定成果物**です。`main` 更新後はそのまま再実行するためのものではなく、**固定版を書き換えて最新 `main` に合わせないこと**。汎用製品ツールではありません。

## 収録ファイル

| ファイル | SHA-256 | 説明 |
|---|---|---|
| `run_hip2e4_suite.unpinned.py` | `eca7a2401d6139c770dd25de8dd2c1715ca99b7918811d4a369d886931797ad4` | 未固定監督ツール（Git blob `d4c2cf3544b6e99e59691393f260afd0cc354e94`） |
| `test_run_hip2e4_suite.py` | `4c9bdf3c7c2ee30524ed1f1fb03f4c474f5c0c1e456fbe646fd22971aecc4a2c` | 対応 mock テスト（13 グループ、Git blob `0d6afba50b30edc72cf80bcccc44309ea4810e24`） |
| `run_hip2e4_suite.py` | `174e37ee58b2a1d30c3246a45cc21349956bf317798fe40baa7db559f6a68a12` | 実機検証済み PINNED 固定版 |
| `run_hip2e4_suite.pinned.diff` | — | 未固定版からの PINNED 差分（9 項目のみ） |
| `results/hip2e4-preaudit-20261129-summary.json` | — | pre-audit-only summary（`overall_status=PASS`） |
| `results/hip2e4-full-20261129-summary.json` | — | 全 14 件直列検証 summary（数値 13/13 PASS、配置負例 1/1 PASS） |
| `results/hip2e4-full-20261129-logs.SHA256SUMS` | — | 回収原ログ 56 ファイルの `SHA256SUMS` |
| `results/evox2-build.json` | `c5a578cfabe7d420e89a1d29f70862e91fc96e85e1657c5c48431693b41f2422` | ビルド manifest（`w65\build-h2e4\bin\Release`） |
| （参考）最終検証 ZIP | `cb1fd3fde872bd473b7eb4782402179faf0b2527ecca73dba2dd643e5cccd15e` | `review/hip2e4d/hip2e4d-review.zip`（controller workspace に保全） |
