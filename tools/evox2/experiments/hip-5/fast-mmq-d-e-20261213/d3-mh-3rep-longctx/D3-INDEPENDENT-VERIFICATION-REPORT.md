# HIP-5C-2C-D3 独立検証・品質判定報告書（2026-12-14）

- **対象バッチ**:
  - 初回 50 run: `/srv/evox2-handover/qwen4-qwen38-mh-128k-mk-hard-20261213.zip`（SHA-256 `f3b5831a025a64bed96858ccb03b4e5b67ab2ec316b35f61805a5abecf6edc04`）
  - 夜間 46 run: `/srv/evox2-handover/qwen38-20261213-night.zip`（SHA-256 `9b2904b68f87ce2d0f17fa87e53482a1c0f7baf5a86657a04ee8a9b692459cb6`）
  - 合計: **96 run**（重複 0、欠落 0、全 run `Status=OK`, `ExitCode=0`）
- **事前判定基準**: [MODEL-VALIDATION-PLAN.md](../../fast-mmq-product-2c-c/c1-design/MODEL-VALIDATION-PLAN.md) §4（評価前固定基準・実測後変更禁止）

---

## 1. 独立検証サマリ（構成・整合性・環境）

- **ZIP 整合性・入力照合**: 両 ZIP とも `unzip -tq` CRC エラー 0。全 96 run の `matrix-plan.json`, `matrix-result.json`, `matrix-runs.csv`, `matrix-results.csv`, 各 `conditions.json`, `result.json` が 1:1 で一致。全 96 run の入力ファイル SHA-256 が `/srv/evox2-handover/test_input/` の原本と一致。
- **実行バイナリ・ランタイム**:
  - `TempQwen38_ROCmFP4_FAST_v2_PLE16`（66 run）: `c161aacf5`, EXE SHA-256 `de31896a16d42e4ddd849449c4ed2af980774fa5cd2183f3b42ea3de12bad79d`, `RuntimeArtifactStatus=Verified`, `RuntimeArtifactDigest=d83e023107d9f1f0f023c558cd8aa83d8f0d0e67d555e2e7ed05e9a8374b8ba8`。
  - `TempQwen4_*`（30 run）: `88405c1af` (`b13171` Vulkan), EXE SHA-256 `7b7ff8359bb3aeea7e49c35a1a9fc6d28ee377e0c445d34021690434aa53efd4`, `RuntimeArtifactStatus=MissingManifest`。
- **モデル SHA-256**: 全 96 run とも `conditions.json` / `result.json` に `ModelFileSha256` が未記録（`0/96`）のため、**モデルファイル SHA-256 は未確認**として記録する。
- **安定性・監視品質**:
  - Qwen3.8 全 66 run 正常終了（夜間 46/46 正常終了）、残留 PID `0` 件、`PModeChanged=False`（`Performance` 維持）、最大 GPU 温度 `86.0 ℃`。
  - Qwen3.8 256k 最小空き物理 RAM: OFF `23.012 GiB` / ON `23.105 GiB`、最小 commit 余裕: OFF `20.053 GiB` / ON `20.152 GiB`。
  - ADLX 観測最大 VRAM: `97,370 MB`。
  - `MonitoringQuality`: Qwen3.8 66 run のうち ADLX `Complete 62/66`, `Partial 4/66`（全 96 run では `Complete 91/96`, `Partial 5/96`）。Resource は全 96 run で `Partial`（正式 `EventAudit` 未確認、監視品質 `Partial` を無条件 `PASS` に変更しない）。

---

## 2. Qwen3.8 MH 3 反復 独立採点結果（60 run）

各入力 14 問、正解原本 `.answers.txt` との厳密一致で独立採点した（欠落回答 `0` 件、重複回答 `0` 件）。

| 区分 | OFF 正答 | ON 正答 | OFF PP 平均 (tok/s) | ON PP 平均 (tok/s) | OFF TG 平均 (tok/s) | ON TG 平均 (tok/s) |
|---|---:|---:|---:|---:|---:|---:|
| **MH-128k**（4 入力 × 3 反復） | `168 / 168` (`100.00%`) | `168 / 168` (`100.00%`) | `165.424` | `295.174` | `9.138` | `9.126` |
| **MH-Hard**（6 入力 × 3 反復） | `204 / 252` (`80.95%`) | `207 / 252` (`82.14%`) | `163.574` | `296.193` | `9.157` | `9.158` |
| **全入力合計**（10 入力 × 3 反復） | `372 / 420` (`88.57%`) | `375 / 420` (`89.29%`) | `164.314` | `295.785`（**約 `1.800` 倍**） | `9.150` | `9.145` |

- **R1 / R2 / R3 反復一致**: 全 10 入力 × OFF/ON すべてで 3 反復の `OutputFingerprintSha256` が完全一致（不一致 `0` 件）、設問別正誤パターンも完全一致（不一致 `0` 件）。
- **再現的改善（5 件, OFF 0/3 → ON 3/3）**: `MHH_20261113_A` (`Q06`, `Q07`, `Q13`), `MHH_20261113_B` (`Q05`, `Q06`)。
- **再現的退行（4 件, OFF 3/3 → ON 0/3）**: `MHH_20261110_A Q06`, `MHH_20261113_B Q08`, `MHH_20261114_A Q04`, `MHH_20261114_A Q06`。

---

## 3. 日本語論文 長コンテキスト要約（`ubatch=1024`, 6 run）

| 長さ | 実入力 tokens | OFF PP / TG (tok/s) | ON PP / TG (tok/s) | PP 時間短縮 (s) | 最小空き RAM OFF / ON (GiB) | 最小 commit 余裕 OFF / ON (GiB) |
|---|---:|---:|---:|---:|---:|---:|
| **64k** | `61,789` | `236.39 / 10.04` | `413.92 / 10.04` | `112.111` | `24.602 / 24.716` | `26.659 / 26.739` |
| **128k** | `126,253` | `195.67 / 8.92` | `306.21 / 8.91` | `232.917` | `24.617 / 24.568` | `24.520 / 24.494` |
| **256k** | `255,181` | `107.45 / 3.95` | `152.55 / 3.95` | **`702.126`** | `23.012 / 23.105` | `20.053 / 20.152` |

- 全 6 run の出力を原文と照合し、ON 固有の重大な事実誤認・破綻・文字化けがないことを確認。ただし入力は同一論文抜粋の反復であり、256k の独立情報理解を証明しない。

---

## 4. 品質判定

1. **総正答率の非劣化**: 全体 `372/420 (88.57%) → 375/420 (89.29%)`（非劣化）。
2. **再現的退行の有無**: **4 件の再現的退行（OFF 3/3 → ON 0/3）を確認**。`MODEL-VALIDATION-PLAN.md` §4.2 の事前固定基準「再現的退行 0 件」に違反するため、**FAST MMQ 正式採用は `HOLD`** とする。
3. **原因切り分け**: `Q8_1` 追加量子化による精度差の可能性と実装不具合の可能性を区別し、原因は未確定とする。
4. **未完了項目**: PPL 検証、MTP ON 実測、製品累積回帰（Gate 0〜5）は未完了。
