# D5B-2B 追加 System32 DLL 照合状態（PENDING_OPERATOR_REVIEW）

- **状態**: **`PENDING_OPERATOR_REVIEW`**（D5B-2B 固有の運用者承認記録は実機上に未作成のため、推定・代行せず未承認として保全）
- **原監査保全**: 全 7 試行の `f1-official-audit.json`（`additional_dll_review_status: "PENDING_OPERATOR_REVIEW"`）および終了コードは変更しない。
- **詳細 JSON**: [additional-system32-dlls.json](additional-system32-dlls.json)
- **照合基準**: D-2F 承認済み 26 件（[OPERATOR-DLL-APPROVAL.json](../../fast-mmq-d-e-20261213/d2-f1-official/OPERATOR-DLL-APPROVAL.json)）

## 試行別照合結果

| run_id | census モジュール数 | census SHA-256 | 追加 System32 DLL 数 | D-2F 承認済み 26 件との一致 | 不一致 |
|---|---:|---|---:|---|---|
| `f1-base-001` | 56 | `d76a6bc9e3b6...` | 26 | **26 / 26 完全一致** | 0 |
| `f1-tiny-001` | 55 | `18f855520ff8...` | 25 | **25 / 25 部分集合一致** | 0 |
| `f1-tail-001` | 55 | `c3db4b136165...` | 25 | **25 / 25 部分集合一致** | 0 |
| `f1-tail-002` | 55 | `d9bf5640a32d...` | 25 | **25 / 25 部分集合一致** | 0 |
| `f1-compact-001` | 55 | `a2d48dc14df7...` | 25 | **25 / 25 部分集合一致** | 0 |
| `f1-heavy-001` | 55 | `2d6d63a0308a...` | 25 | **25 / 25 部分集合一致** | 0 |
| `f1-outlier-001` | 55 | `f157f78d3a13...` | 25 | **25 / 25 部分集合一致** | 0 |

運用者の明示承認が得られた場合、上記 `run_id`・`census_sha256`・対象 DLL 一覧・承認範囲を別ファイルへ記録する。
