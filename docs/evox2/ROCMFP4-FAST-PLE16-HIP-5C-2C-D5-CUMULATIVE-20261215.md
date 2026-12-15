# HIP-5C-2C-D5 累積記録：独立レビュー・F-A01 限定修正・実 GPU 数値回帰・32k PP 非退行（2026-12-15）

- **作成日**: `2026-12-15`
- **保存基準 `main`**: `f271c8bae3d876bd3d9682f4924a06b6e736e50f`（D4 保存後、運用者追加 Qwen4 計画 2 ファイル保全）
- **修正前実験版**: `experiment/hip-5c-2c-c3-fast-mmq-20261212`（`c161aacf586d6c122795d955f48e7211e15bff12`, Tree `971522d7522d5081dec6ebbcffef4599229b95a6` — 不変）
- **修正版実験版**: `experiment/hip-5c-2c-d5b-tiny-fix-20261215`（`b77fb184453124bb4e0d7173417548b0d70f928f`, Tree `1b44f4dd4ae7993139f4b09256db0bf0ee3acb47`, `rocmfp4-fast-mmq.cu` blob `8afcd898439d80fe1ac1507473065575e3d0da69`）
- **製品移植候補**: `candidate/hip-5c-2c-e1-product-porting-20261213`（`119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`, Tree `00559ec70549ddef2bd6e30b839a05f5fc676dee` — 不変）
- **現行製品**: `codex/vulkan-manifest-cpu-variants-20261124`（`a650d641ee99198543697e1e3913c593059721f7` — 不変）
- **実験成果物索引**: [fast-mmq-d5-20261215/README.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/README.md)
- **次工程引継**: [HANDOVER-NEXT.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/HANDOVER-NEXT.md)

---

## 1. 品質ゲートと採用判定（2026-12-15 時点）

- **FAST MMQ 正式採用**: **`HOLD`（既定 `OFF`）**。既定 OFF の実験機能として製品候補の検証を継続する方針。製品への正式統合は未完了、TG 直接 dot は未統合。
- **確認済み事項**:
  - 修正版 `b77fb184` の CPU/GPU 数値回帰（6/6 ケース、`51,942,400` finite、`3,566/3,566` Stage 1、`150/150` tiny、`448,000` tail sentinel）。
  - 修正版 `b77fb184` (`w72` `b12708`) vs 旧版 `c161aacf` (`w71` `b12707`) の 32k PP 非退行（`506.330` vs `506.337` tok/s、ペア速度比中央値 `0.999526 >= 0.98` PASS、生成本文完全一致）。
- **未完了・保留事項**:
  - `D4A02` の PPL `+0.1151%` PASS は修正前実験版 `c161aacf` の結果であり、修正版 `b77fb184` の PPL 全体を再計測したわけではない。
  - `MH-Hard` 再現的退行 4 件は未解消、`teacher-forced logits` 比較は保留。
  - `D5B-2B` 追加 System32 DLL（26 件 / 25 件）は `PENDING_OPERATOR_REVIEW`。

---

## 2. D5A 独立レビュー（Opus 5.5 Medium → Gemini 4 Neon Medium）

- **主要結論**:
  - 重み decode（UE4M3 / LUT / `v_perm_b32`）は従来経路とビット完全一致。
  - 検証条件で観測された従来 F32 経路との差の **99.997% 以上**は `Q8_1` 活性値量子化に由来。
  - **F-A01 (MEDIUM)**: 有限極小値（`0 < amax <= 3.732e-37`, IEEE 754 `0x02fe0000` 以下）で逆数 `inv` が `+Inf` となり `__trap()` による意図しない異常終了が発生し得る。
  - CPU モデル `model_full` と実機 D-2F GPU 出力ハッシュ `d5ce68deba999aa0` の全 26.2M 要素一致を確認。
  - F1 の特殊分布・境界条件（heavy-tail、外れ値、sentinel、compact pitch、端数 T）の検証不足を指摘。
  - `MH-Hard` 退行 4 件・改善 5 件の 9/9 件すべてが「部分一致ディストラクタとの混同」であり、`D4A02` 48 チャンク別 $\Delta\text{NLL}$（平均 `+0.001162`, 標準偏差 `0.005734`, 悪化 29 / 改善 19）と整合。ただし `logit margin` 未計測のため原因確定とは扱わない。
- F-A01 を除く大規模な精度改善は現段階では実施せず、`teacher-forced logits` 比較や FP16 WMMA 等の別設計は後続調査候補として保留。

---

## 3. D5B-1 限定修正と D5B-2A Windows ビルド

- **F-A01 修正（方式 A）**: 有限入力確認後、`inv` が非有限の場合のみ `a = 0` として既存のゼロブロック処理を使用する最小修正を `ggml/src/ggml-cuda/rocmfp4-fast-mmq.cu`（`b77fb184`）に適用。通常経路、NaN/Inf 拒否、routing error 処理、WMMA、dispatch 条件、コンパイル精度設定、既定 OFF を維持。
- **CPU 検証結果**: IEEE 754 境界 `0x02fe0000`、通常入力 244,533 ブロックビット一致、極小入力 292 ブロック全件ゼロ化、CPU 拒否試験 PASS、CPU F1〜F4 PASS（F1 期待ハッシュ `d5ce68deba999aa0`）。
- **D5B-2A Windows ビルド**: worktree `C:\llama-build\automation\w72`、runtime `C:\llama-build\automation\w72\build-r-d5b2\bin\Release`、`b12708`、`b77fb184`、所要 453.746 秒、`BuildIdentity=Verified`、runtime 照合 274/274 PASS、F1 ホスト再ビルド PASS。
- **静的 ISA 比較 (`w71` → `w72`)**: 量子化 VGPR `39 → 39`、静的命令数 `648 → 631`、分岐命令数 `43 → 40`、`s_trap` `3 → 2`、GEMM WMMA 命令 `32 → 32`、GEMM VGPR `256 → 256`、spill `3 → 3`、LDS `24,192 B` 不変。

---

## 4. D5B-2B 実 GPU 数値回帰・安全監査・DLL 状態

- **合格 6/6 ケース集計（独立再計算）**: 全出力 finite **`51,942,400` 点**（非有限 `0`）、Stage 1 **`3,566 / 3,566` 点**（不一致 `0`）、`tiny` 専用照合 `150 / 150`、`tail` sentinel ゼロ出力 `448,000` 点（不一致 `0`）。詳細は [GPU-REGRESSION-SUMMARY.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/d5b2b-gpu-regression/GPU-REGRESSION-SUMMARY.md)。
- **`f1-tail-001` 安全 HOLD の別保存**: 数値 PASS・安全 HOLD（実行中 `TiWorker.exe` / `TrustedInstaller.exe` 起動、System `RecordId 76074` `Kernel-General Event ID 16`、WDDM 回復正常）。更新終了後にカーソル `System=76074, Application=50776` として `f1-tail-002` を再計測し数値一致・安全 PASS。`tail-001` HOLD は重複集計せず、遡及的に PASS へ変更しない。
- **追加 System32 DLL**: `f1-base-001` は 26 件、他 6 試行は各 25 件。すべて `D-2F` 承認済み 26 件とパス・SHA-256 完全一致（不一致 0）。ただし D5B-2B 固有の承認記録は未作成のため `PENDING_OPERATOR_REVIEW` のまま保全（[DLL-APPROVAL-STATUS.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/d5b2b-gpu-regression/DLL-APPROVAL-STATUS.md)）。

---

## 5. D5B-2B-R1 修正と 32k PP 性能回帰

- **`Invoke-PP.ps1` 修正 (`D5B-2B-R1`)**: `SystemBefore` / `ApplicationBefore` を追加し内部 Preflight へ伝播（既定値 `76073` / `50772` 維持、最新カーソルへの自動更新なし）。PowerShell 5.1 構文・UTF-8 BOM・引数伝播試験 PASS。
- **32k PP 性能回帰（`w71` `b12707` vs `w72` `b12708`, FAST MMQ ON, MTP OFF, ctx32768, 29,557 tokens, 生成 567 tokens, 6 試行）**:
  - Old PP 平均 **`506.330` tok/s**、Fixed PP 平均 **`506.337` tok/s**、ペア速度比中央値 **`0.999526`**（事前基準 `>= 0.98` **`PASS`**）。
  - `build` 行除外後の生成本文は全 6 試行で完全一致、RAM/GPU メモリ回復正常、全 6 試行 `exit 0`。詳細は [PP-REGRESSION-SUMMARY.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/d5b2b-pp-regression/PP-REGRESSION-SUMMARY.md)。

---

## 6. 次工程（D5C MTP ON 検証）

- 修正版 `b77fb184` (`w72`, `C:\llama-build\automation\w72\build-r-d5b2\bin\Release`) を用いて `MODEL-VALIDATION-PLAN.md` Gate 3（64k, `MTP ON`, `DraftMax=2`, FAST MMQ OFF/ON 比較）を実施する。
- 明日は新しい boot・LUID・イベントカーソル・更新/転送状況を確認し、今日の値を流用しない。詳細は [HANDOVER-NEXT.md](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/HANDOVER-NEXT.md)。
