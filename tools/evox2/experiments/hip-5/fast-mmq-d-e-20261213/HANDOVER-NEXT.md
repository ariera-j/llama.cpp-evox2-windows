# HIP-5C-2C-D3 次工程引継書（PPL 検証・MTP ON・E-1 累積回帰）

- **作成日**: `2026-12-13`（`2026-12-14` `HIP-5C-2C-D3-SAVE` 更新）
- **基準 `main`**: `0129ec8e2be2eefa5dbcf36ca57fd49f8969cbbb`（本保存コミットの親）
- **製品候補ブランチ**: `candidate/hip-5c-2c-e1-product-porting-20261213`（HEAD `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`, Tree `00559ec70549ddef2bd6e30b839a05f5fc676dee`）
- **現行製品ブランチ**: `codex/vulkan-manifest-cpu-variants-20261124`（`a650d641ee99198543697e1e3913c593059721f7`、不変）
- **D3 品質判定**: Qwen3.8 MH 3 反復（`372/420 -> 375/420`）で総正答率は非劣化だが、`MH-Hard` に **再現的退行 4 件**（`MHH_20261110_A Q06`, `MHH_20261113_B Q08`, `MHH_20261114_A Q04`, `MHH_20261114_A Q06`）を確認したため、**FAST MMQ 正式採用は `HOLD`**（`Q8_1` 量子化誤差 vs 実装不具合は未確定）。

---

## 1. 次工程：PPL（Perplexity）計測計画・確認事項

1. **`w71` 固定 runtime の `llama-perplexity.exe` 有無**:
   - `C:\llama-build\automation\w71\build-r-fmmq1\bin\Release` には `llama-bench.exe`, `llama-cli.exe`, `llama-server.exe` のみが存在し、**`llama-perplexity.exe` は存在しない**（2026-12-14 実機確認済み）。
2. **最小追加ビルド方法**:
   - 既存 `w71\build-r-fmmq1` のソース・既存 EXE/DLL を変更せず、`Build-ROCm.ps1 -BuildOnly -ExtraTargets @('llama-perplexity')`（または既存 Release 構成に対する `cmake --build ... --config Release --target llama-perplexity`）で `llama-perplexity` のみを最小追加ビルドする（E-1 候補評価時は `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed` 隔離 worktree で実施）。
3. **固定評価コーパス**:
   - 固定の標準評価コーパス（例: WikiText-2 等の固定テキスト、同一ファイル・SHA-256 記録）を使用し、OFF / ON で同一入力・同一チャンク条件とする。
4. **計測条件**:
   - コンテキスト `4k`〜`32k`、`ubatch=1024`、`MTP OFF`、同一バイナリ・同一設定での `GGML_HIP_FAST_PP_MMQ=0` (OFF) vs `1` (ON) 比較。
5. **事前提案基準（`MODEL-VALIDATION-PLAN.md` §4.1）**:
   - PPL 相対増加率 **`+0.5%` 以内**（`(PPL_on - PPL_off) / PPL_off <= 0.005`）。
6. **実行時間の概算と必要反復**:
   - 1 条件あたり約 `1`〜`5` 分程度（チャンク数・コンテキスト長に依存）。`1`〜`3` 反復（PPL は生成より ROCm 非決定性の影響が小さいが、再現性確認のためペア比較を実施）。
7. **計測方式**:
   - 新規遠隔監督は開発せず、**既存のローカル手動計測方式**（正常ユーザー環境継承・ADLX/リソース監視併用）を使用する。

---

## 2. 後続工程の優先順

1. **PPL 検証**（上記 §1 計画に従い実施、`Q8_1` 誤差の定量評価と MH-Hard 再現的退行 4 件の原因切り分け）。
2. **MTP ON 実測**（Gate 3：受理率・PP/TG・`16 <= T <= 2048` fallback 挙動）。
3. **E-1 候補の Windows ビルド・Gate 0 残試験**（Windows PowerShell 5.1 で `Test-Evox2RuntimeDependencies.ps1`, `Test-Evox2VulkanCpuAllVariants.ps1`, `Test-Evox2DependencyInputs.ps1` を再試験後、`-Worktree -SourceCommit 119aeaaab1ad07490f0c1d499a34c42d2ef0bbed -PreflightOnly -Offline` → Release ビルド）。
4. **製品累積回帰（Gate 2〜Gate 5）**（移植版 DLL での正式 F1・32k 正式 6 試行 ABBA・`COMMON-001` / `ROCM-002` / Original / Gemma 4 / Vulkan 退行確認）。
5. **正式採用判定**（再現的退行 4 件の原因解明および全ゲート完了後に運用者が判断。初期採用時も `GGML_HIP_FAST_PP_MMQ` 既定 OFF 維持）。

---

## 3. 保留・後続工程（今回スコープ外）

- **TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT=1`）**: 製品採用と追加 TG 高速化は後続工程として保持（E-1 候補には 1 行も含めない）。
- **新規遠隔監督システム開発**: 通常のベンチマークは既存手動計測スクリプトを優先し、新規遠隔監督システムの開発は当面行わない。
- **GitHub push**: 運用者が別途許可したタイミングで EVO-X2 経由（bundle 方式）で実施する。
