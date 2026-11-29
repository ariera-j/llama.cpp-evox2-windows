# HIP-I1/I2 累積回帰検証監督ツール（検証時固定成果物）

> [!WARNING]
> 本ディレクトリに収録されている `run_hip_i_suite.py`（修正版）および `hip-i-handoff-20261129.json` は、**HIP-I1-D / HIP-I2 検証時の `main` SHA（`bfa34ee6d1a46a1ac193a09b68ea445d96132ccb`）・累積検証対象 SHA（`ce6ce3646d7da98b028447b8f42697c78f26f897`）・製品 SHA（`a650d641ee99198543697e1e3913c593059721f7`）・worktree（`C:\llama-build\automation\w68`）を含む歴史的な検証成果物**です。`main` 更新後も固定成果物内の SHA は書き換えていません。`main` 更新後に再実行する場合は、新しい固定情報の再確認と別途承認が必要です。

## 1. 収録ファイル（HIP-I1-C-1 修正版・検証成果物）

| ファイル / ディレクトリ | SHA-256 | 説明 |
|---|---|---|
| `run_hip_i_suite.py` | `324d0300b2eab84fb55bae899da478f6b1b67ab8d48bf5bd11e674b3bb1814e8` | 独立レビュー指摘対応済み・実機検証済み固定版監督ツール |
| `test_run_hip_i_suite.py` | `f52ae64dcae1363186fdd337108a6a10b50426dc3acf78bd6836e95a070cbe69` | オフライン mock 単体テスト（24 テストグループ） |
| `hip-i-handoff-20261129.json` | `e8480a1fd4022cf07ec8ce85ed20a698a4633e453ba59e7ba55318b9d9f406bb` | 固定引き継ぎ JSON（`main` / ビルド / 成果物 / 参照 hash） |
| `HIP-I1-C1-REVIEW-RESPONSE-20261129.md` | `d68b1bd457a3ff50fd926c8b91b0cfdbee3e4f94f264fc996c6b72f2b82cb21d` | HIP-I1-C 独立レビュー指摘 5 件への対応記録 |
| `SHA256SUMS` | `ef31e1e073afe2802bab600458d431cc726f9be7bf93fdc98edeeb711bf89e1a` | 上記 4 ファイルの `SHA256SUMS` |
| `results/hip-i1-d-preaudit-20261129/` | `SHA256SUMS`: `804d169a33ea723ad0b9a9af3e62458fd2643913767fe0d5d04036998abe11b1` | HIP-I1-D 実機 `pre-audit-only` 出力一式（6 ファイル、`PRE_AUDIT_PASS`） |
| `results/hip-i2-cumulative-20261129/` | `SHA256SUMS`: `6773d638b3fe70ee6fd5a0d9502246b5849eb1fd85ba44fc9d599a4f8d330b21` | HIP-I2 全 23 ケース実機直列検証出力一式（121 ファイル、うち原ログ 92 ファイル、`PASS`） |

### 未保存事項

- **HIP-I1-A/B 初版成果物**（ZIP: `HIP-I1-REVIEW-20261129.zip`, SHA-256: `594ec42abf19464948801db6f5e3c06883f3191f7e1899fc23f8cb988a76d4ae`）は Codex 側作業領域（`/home/agent/codex-evox2-controller/...`）に保存されており、Antigravity 側の既存権限からは参照できないため、権限変更を行わず未保存項目として明記しています。

## 2. 固定値の意味

- `main`: `bfa34ee6d1a46a1ac193a09b68ea445d96132ccb` — 検証開始時点の `main` 正本 SHA
- `HIP-2 最終限定検証済み SHA`: `04962bb45a0a933245404ae76311e7e4ee11e67d` — 累積対象 SHA の祖先として照合
- `HIP-2/3 累積検証済み SHA`: `ce6ce3646d7da98b028447b8f42697c78f26f897` — `codex/b12651-rocmfp4-hip3a-20261129`、実機 `w68` の HEAD
- `製品 SHA（変更禁止）`: `a650d641ee99198543697e1e3913c593059721f7` — `codex/vulkan-manifest-cpu-variants-20261124`

## 3. 復元方法とオフライン mock 実行方法

本ディレクトリは独立して `run_hip_i_suite.py` と同一階層に `hip-i-handoff-20261129.json` を配置する構成のため、そのまま、あるいは一時ディレクトリへコピーしてオフライン mock を実行できます。

```bash
# 例: 一時ディレクトリに復元してハッシュ照合・オフライン mock を実行
mkdir -p /tmp/hip-i-verify
cp tools/evox2/experiments/hip-i/run_hip_i_suite.py \
   tools/evox2/experiments/hip-i/test_run_hip_i_suite.py \
   tools/evox2/experiments/hip-i/hip-i-handoff-20261129.json \
   tools/evox2/experiments/hip-i/HIP-I1-C1-REVIEW-RESPONSE-20261129.md \
   tools/evox2/experiments/hip-i/SHA256SUMS \
   /tmp/hip-i-verify/
(cd /tmp/hip-i-verify && sha256sum -c SHA256SUMS)
python3 -m unittest discover -s /tmp/hip-i-verify -p "test_run_hip_i_suite.py" -v
```

PowerShell (`pwsh`) が環境にない場合、24 グループ中 2 グループ（`test_generated_case_with_local_dummy_child`, `test_generated_gpu_environment_guard_keeps_audited_values`）は `SKIP` となり、残り 22 グループが `PASS` となります（`SKIP` は `PASS` に含めません）。

## 4. 関連文書

- [HIP-I1/I2 累積回帰検証完了記録](../../../../docs/evox2/B12651-ROCMFP4-HIP-I1-I2-CUMULATIVE-VALIDATION-20261129.md)
- [HIP-3D/E 監督ツール](../hip3d/README.md)
- [HIP-2E-4 監督ツール](../hip2e4/README.md)
