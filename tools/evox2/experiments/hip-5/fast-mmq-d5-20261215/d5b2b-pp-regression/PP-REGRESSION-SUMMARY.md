# D5B-2B-R1 32k PP 性能回帰 独立集計（2026-12-15）

原ログ回収元: `C:\llama-build\_logs\codex\d5b2a-pp\`（全 6 試行）

## 1. 計測条件

- **比較対象**: 旧版 `w71` (`b12707`, `c161aacf5`) vs 修正版 `w72` (`b12708`, `b77fb1844`)、いずれも `FAST MMQ ON`
- **共通条件**: `MTP OFF`, `ctx32768`, 実入力 `29,557` tokens, `batch=2048`, `ubatch=1024`, `seed=42`, `temperature=0.2`, 生成 `567` tokens

## 2. 試行別結果

| ペア | 順 | 構成 | run_id | Exit | PP (tok/s) | TG (tok/s) | P-MODE | RAM 回復 |
|---|---|---|---|---:|---:|---:|---|---|
| 1 | 1 | Old (`b12707`) | `20261215-212248-703-cli-rocm-b12707-ctx32768-9d8e0e28c27e` | 0 | 506.33 | 10.80 | Performance | WithinTolerance |
| 1 | 2 | Fixed (`b12708`) | `20261215-212644-203-cli-rocm-b12708-ctx32768-f6702df6630a` | 0 | 506.09 | 10.82 | Performance | WithinTolerance |
| 2 | 3 | Fixed (`b12708`) | `20261215-213538-157-cli-rocm-b12708-ctx32768-f6702df6630a` | 0 | 506.89 | 10.84 | Performance | WithinTolerance |
| 2 | 4 | Old (`b12707`) | `20261215-213917-589-cli-rocm-b12707-ctx32768-9d8e0e28c27e` | 0 | 506.32 | 10.80 | Performance | WithinTolerance |
| 3 | 5 | Old (`b12707`) | `20261215-214316-437-cli-rocm-b12707-ctx32768-9d8e0e28c27e` | 0 | 506.34 | 10.83 | Performance | WithinTolerance |
| 3 | 6 | Fixed (`b12708`) | `20261215-214700-734-cli-rocm-b12708-ctx32768-f6702df6630a` | 0 | 506.03 | 10.83 | Performance | WithinTolerance |

## 3. 集計・判定

- **Old PP 平均**: **`506.330` tok/s**
- **Fixed PP 平均**: **`506.337` tok/s**（微小差であり追加高速化の証拠とはしない）
- **ペア速度比 (Fixed / Old)**: ペア 1 `0.999526`, ペア 2 `1.001126`, ペア 3 `0.999388` → **中央値 `0.999526`**（事前基準 `>= 0.98` **`PASS`**）
- **生成本文一致**: `build      :` 行を除外した `stdout.normalized.log` は全 6 試行でバイト完全一致（SHA-256 `3d4631af4368008b...`）。
- **回復・終了コード**: 全 6 試行 `exit 0`、RAM・GPU メモリ回復正常。

## 4. 観測制約

- モデルのフル SHA-256 は実行サマリーに未記録。
- PID 別 GPU 監視は一部 `Partial`（`ResourceMonitorStatus: Partial`）。
- PP 計測の正式な各試行前後 `EventAudit` は未収録（`Invoke-PP.ps1` の事前 Preflight のみ）。
- dispatch ログは計画どおり OFF。
- GPU 数値試験と PP 試験の安全停止機能は異なる。
