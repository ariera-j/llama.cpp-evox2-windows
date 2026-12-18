# HIP-5C-2C-D5C 次工程引継（2026-12-18 中間保存）

## 1. 現在地（2026-12-18 終了時点）

- **完了**: `R3B-R4`/`RETEST4`（無人置換競合は後回し、`HOLD`）→ `D5C-2A`（有人ランチャー＋`ENV-NULL-FIX`）→ `D5C-3A`（MTP GGUF 非互換原因確定）→ `D5C-3B`（派生 QSA `ratio=4` GGUF 作成・34/34 SHA-256 一致）→ `D5C-3B-R1`（64k 900s / RAM 監視 930s 修正）→ 8k OFF/ON 短診断 PASS → 64k 正式第 1 ペア（`ON-001` PP `161.89` / `OFF-003` PP `123.94`, `+30.62%`）完了。
- **固定基準**:
  - `w72` (`b12708`, `b77fb184453124bb4e0d7173417548b0d70f928f`, Tree `1b44f4dd4ae7993139f4b09256db0bf0ee3acb47`) — 不変
  - 派生 MTP GGUF: `C:\llama-build\automation\d5c3b-derived-mtp-20261218\Qwen3.8-Flash-Next-MTP-ROCmFP4-FAST-upstream-qsa4.gguf`（SHA-256 `16dc7ce20d0d063b38dcdc0bf04401512cbac0f8a9f3fd9db00a2f2f3c6a1e4b`、**QSA `ratio=4`**）
  - 有人ランチャー: `C:\llama-build\automation\d5c3b-attended-20261218\Invoke-D5CAttended.ps1`（R1 版 SHA-256 `8b9ce5612d465f8a658aa2abc3d3674dc63ff5182b38e4a7a3a81c2b0f101bb7`）
- **維持する制約**: FAST MMQ 正式採用 `HOLD`・既定 `OFF`、無人監視 `HOLD`（置換競合修正は後回し）。

## 2. 次回作業の順序

1. **最新実機状態の再取得**: 次回起動時は新しい boot / LUID / System & Application EventRecordID / P-MODE / RAM / Commit を必ず再取得し、2026-12-18 の値（`boot 76742`, `LUID d618`, `Sys 76950`, `App 52227`）を流用しない。
2. **64k 第 2・第 3 ペア計測（有人）**:
   - `C:\llama-build\automation\d5c3b-attended-20261218\Invoke-D5CAttended.ps1` を使用し、新規 RunId（例：`d5c3b-64k-p2-off-001` / `p2-on-001` / `p3-on-001` / `p3-off-001`）で実施。
   - 毎試行後に終了監査・生成本文確認・イベント増分確認を行う。
3. **追加調査 `D5D`（Unsloth IQ3 PLE16 変換モデルでの `w72` MTP OFF/ON 各 1 回）**:
   - 同一 `w72` (`b12708`) 上で既存の Unsloth IQ3 PLE16 変換モデルを使い、64k 相当の MTP OFF / MTP ON を各 1 回計測する（MTP による大幅な PP 低下と限定的 TG 伸びが ROCmFP4 固有か `w72` ROCm MTP 経路共通かを切り分け）。
   - ※ Unsloth Q8_0 ドラフトの `compress_ratios[48]`（`0` か `4` か）は実行前に必ずヘッダ確認すること（`w72` には `ratio=0` ガードが無いため、`0` の場合は同様の事前互換確認が必要）。
4. **製品統合可否の判断**: 第 2・3 ペア＋D5D の結果を踏まえ、FAST MMQ の製品統合可否を判断する。
