# D5B-2B 実 GPU 数値回帰 独立集計（2026-12-15）

原ログ回収元: `C:\llama-build\automation\d5b2a\runs\`（読み取り専用回収・全 7 試行の原 ZIP SHA-256 一致確認済み）

## 1. 合格 6 試行の独立再計算結果

| ケース | run_id | T | 全出力 finite 検査 | Stage 1 照合 | Sentinel ゼロ出力 | 出力ハッシュ | Stage 2 RMS | Cosine | 数値/安全判定 |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| base | `f1-base-001` | 1024 | 26,214,400 | 1,066 | 0 | `d5ce68deba999aa0` | 0.282059 | 0.999993283 | PASS / PASS |
| tiny | `f1-tiny-001` | 16 | 409,600 | 810 | 0 | `b1abf3082298dbbd` | 0.110848 | 0.999994066 | PASS / PASS |
| tail | `f1-tail-002` | 349 | 8,934,400 | 648 | 448,000 | `f926fa3e1632245e` | 0.269393 | 0.999993522 | PASS / PASS |
| compact | `f1-compact-001` | 64 | 1,638,400 | 78 | 40,960 | `3d251ed433f6ce14` | 0.271085 | 0.999992680 | PASS / PASS |
| heavy | `f1-heavy-001` | 512 | 13,107,200 | 886 | 0 | `37c9961b3e65ab02` | 1.788505 | 0.999955340 | PASS / PASS |
| outlier | `f1-outlier-001` | 64 | 1,638,400 | 78 | 40,960 | `1870a93d083778a9` | 25.645513 | 0.999928028 | PASS / PASS |

- **合格 6/6 ケース合計**:
  - 全出力 finite: **`51,942,400` 点**（非有限値 `0` 件。計画段階の `51,937,280` 点は誤記）
  - Stage 1 照合: **`3,566 / 3,566` 点**（不一致 `0` 件）
  - `tiny` 専用照合 (`D5B_TINY matched`): **`150 / 150`**（`zero_near_boundary=0`）
  - `tail` sentinel ゼロ出力: **`448,000` 点**（不一致 `0` 件、`compact` / `outlier` も各 `40,960` 点不一致 `0`）
- **注記**:
  - `heavy` / `outlier` の Stage 2 誤差増大（`RMS 1.7885` / `25.6455`）は入力スケール差と `Q8_1` 固有の量子化誤差を区別して記録する。
  - `tiny` では GPU 内部 scale・量子化値を直接取得していないため、厳密な FTZ 境界の確定とは扱わない。

## 2. 安全 HOLD 試行の別保存（重複集計しない）

- **`f1-tail-001`**: 数値 **`PASS`**（`T=349`, `8,934,400` finite, `648` Stage 1, `448,000` sentinel, `f926fa3e1632245e`）、安全 **`HOLD`**（`exit 0`）。
  - 実行中に `TiWorker.exe` / `TrustedInstaller.exe` 起動、System `RecordId 76074`（`Kernel-General Event ID 16`, `Level 4`, `DesktopAppInstaller` 設定ハイブ関連情報イベント）。
  - WDDM 回復は正常（`wddm_recovery_ok: true`）。
  - 更新終了後、確認済みイベントカーソルを `System=76074`, `Application=50776` として `f1-tail-002` を再計測し、数値完全一致・安全 PASS を確認。**`f1-tail-001` の HOLD は遡及的に PASS へ変更しない。**
