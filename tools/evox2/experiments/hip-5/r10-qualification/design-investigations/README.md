# HIP-5B-3B-R10B-R4 限定設計調査（2026-12-08）

本ディレクトリは、`HIP-5B-3B-R10B-R4` の HOLD 後に実施した 4 件の限定設計調査の報告書、オフライン試験コード、合成 fixture、現行判定ログ、設計比較ログを保存する。

> **重要な境界**:
> - 4 件とも**オフラインの設計調査のみ**であり、後継 EXE の実装・ビルド、切断対策の製品/候補実装、Windows 実機試験、GPU/PP-A0 起動は実施していない。
> - `dll-design/` と `recovery-design/` の報告書・試験コード・JSONL は共有原本から無変更で保存している（リンクや `REVIEW` パスは当時の作業レイアウト `../hip-5b-3b-r10b-r4-20261208/verified-review/` を指す）。

## 収録構成

| ディレクトリ | 調査 | 収録内容 | 原本由来 |
|---|---|---|---|
| `r4-audit/` | `R4-AUDIT` | `HIP-5B-3B-R10B-R4-AUDIT-REPORT-20261208.md`（正式規則と R4 追加要件の区別、切断/EOF/消失の整理、DLL 採取問題、最小再開計画） | `/srv/evox2-handover/HIP-5B-3B-R10B-R4-AUDIT-REPORT-20261208.md`（23,010 B, SHA-256 `24140c870fdff5e1efe5301775bfdb43c4688ed0c1f69e4a30290ab17c602ac3`） |
| `dll-design/` | `DLL-DESIGN` | `REPORT.md`, `test_census.py`（17 件）, `fixtures.json`, `current-results.jsonl`, `design-comparison.jsonl`, `SHA256SUMS` | `HIP-5B-3B-R10B-R4-DLL-DESIGN-20261208.zip`（11,855 B, SHA-256 `bfde6f25cb76da78fc36fcbbaee2cd31116f8f6539ffe7a16ae11f9b80307946`, 5/5 OK） |
| `recovery-design/` | `RECOVERY-DESIGN` | `REPORT.md`, `test_recovery.py`（15 件）, `fixtures.json`, `current-results.jsonl`, `design-comparison.jsonl`, `SHA256SUMS` | `HIP-5B-3B-R10B-R4-RECOVERY-DESIGN-20261208.zip`（16,486 B, SHA-256 `eb12d36fab450bb286a177a68a69ef21961d7af42c01ac328dd3b373e1428512`, 5/5 OK） |
| `internal-census-design/` | `INTERNAL-CENSUS-DESIGN` | `REPORT.md`（R9 後継 EXE によるプロセス内 DLL 採取・ACK なし設計）, `SHA256SUMS` | `HIP-5B-3B-R10B-R4-INTERNAL-CENSUS-DESIGN-20261208.zip`（8,288 B, SHA-256 `87d571771f384f954feb7078c92562541b8e9cc7f2a663c64527a9d9d002ee13`, 1/1 OK） |

## オフライン試験 32 件の依存元と再現手順

- **依存する候補ソース**: `../candidate-source/`（R4 最終候補、R3B 最終候補と 0 差分。基準 `main` `36183c2d5f2a368735282699fd9947bc354f57f4` に対する R3A/R3B/R4 変更を適用済み）。
- **既存ソース・試験を変更せずに再現する方法**（一時ディレクトリに R4 調査時の相対レイアウトを構成して実行）:

```bash
set -euo pipefail
r10q=$(realpath tools/evox2/experiments/hip-5/r10-qualification)
tmp=$(mktemp -d)
trap "rm -rf $tmp" EXIT

mkdir -p "$tmp/hip-5b-3b-r10b-r4-20261208/verified-review"
ln -s "$r10q/candidate-source" "$tmp/hip-5b-3b-r10b-r4-20261208/verified-review/candidate-source"
cp -r "$r10q/design-investigations/dll-design" "$tmp/dll-design"
cp -r "$r10q/design-investigations/recovery-design" "$tmp/recovery-design"

# 1. DLL-DESIGN (17件): 現行判定は終了 0、--check-design は設計差 9 件で終了 1
(cd "$tmp/dll-design" && python3 -B test_census.py)
(cd "$tmp/dll-design" && python3 -B test_census.py --check-design || true)

# 2. RECOVERY-DESIGN (15件): 現行判定は終了 0、--check-design は設計差 1 件で終了 1
(cd "$tmp/recovery-design" && python3 -B test_recovery.py)
(cd "$tmp/recovery-design" && python3 -B test_recovery.py --check-design || true)
```

### 期待判定と現行判定の要約

- **DLL-DESIGN（17 件）**:
  - 現行判定（`python3 -B test_census.py`）: 終了コード `0`（事前期待との不一致 `0/17`）。
  - 将来設計比較（`python3 -B test_census.py --check-design`）: 終了コード `1`（設計との差 `9/17`: 受理すべきでない証跡の受理 7 件、採取済み完備応答と worker 退出記録の競合による拒否 2 件）。※module evidence の採否試験であり、run 全体の誤 PASS を実証したものではない。
- **RECOVERY-DESIGN（15 件）**:
  - 現行判定（`python3 -B test_recovery.py`）: 終了コード `0`（事前期待との不一致 `0/15`）。
  - 将来設計比較（`python3 -B test_recovery.py --check-design`）: 終了コード `1`（設計との差 `1/15`: `cut_with_three_available_points` — 制御 EOF 後に観測源が利用可能であっても回復観測 0 点で HOLD へ遷移する点）。
