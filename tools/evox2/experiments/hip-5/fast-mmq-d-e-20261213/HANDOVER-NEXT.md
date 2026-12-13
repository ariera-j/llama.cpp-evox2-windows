# HIP-5C-2C-D/E 次工程引継書（2026-12-13 夜間 44 run 〜 翌日再開）

- **作成日**: `2026-12-13`
- **基準 `main`**: `7c78766d708a57a5067298755237df86b663bd30`（本保存準備コミットの親）
- **製品候補ブランチ**: `candidate/hip-5c-2c-e1-product-porting-20261213`（HEAD `119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`, Tree `00559ec70549ddef2bd6e30b839a05f5fc676dee`）
- **現行製品ブランチ**: `codex/vulkan-manifest-cpu-variants-20261124`（`a650d641ee99198543697e1e3913c593059721f7`、不変）

---

## 1. 2026-12-13 夜間計測予定（EVO-X2）

- **Qwen3.8 MH-128k・MH-Hard 残り 2 セット**: `40 run`
- **日本語要約 64k OFF/ON**: `2 run`
- **日本語要約 128k OFF/ON**: `2 run`
- **合計**: `44 run`
- **運用予定**: 翌朝、運用者が正常終了を確認後に EVO-X2 をシャットダウンする。夜間計測中は EVO-X2 への SSH/SCP・状態確認・ビルド・GPU 起動・push を行わない。

---

## 2. 翌日夜の再開手順（優先順）

1. **夜間 44 run の結果回収・独立採点**
   - 先行 50 run（うち Qwen3.8 20 run）の原ログと合わせて EVO-X2 から回収・照合し、非公開実験リポジトリ `https://github.com/ariera-j/evox2-llm-experiments/` へ保存する（全モデル比較、入力別・設問別正答率、PP/TG・全体時間、メモリ・温度・電力、採点条件、制約）。
2. **MH 各 3 反復の品質評価**
   - OFF 同士・ON 同士の反復差と OFF/ON 差を分離し、ROCm 非決定性（`temperature=0`）の影響を切り分ける。
3. **日本語要約の品質評価**
   - 64k / 128k OFF/ON の出力品質・要約精度を確認する。
4. **PPL 検証**
   - `CUMULATIVE-REGRESSION-PLAN.md` Gate 3（G3-4）に従い、FAST MMQ OFF vs ON の PPL 比較を実施する。
5. **MTP ON 実測**
   - Gate 3（G3-2）に従い、MTP ON 時の受理率・PP/TG・`16 <= T <= 2048` fallback 挙動を確認する。
6. **E-1 候補の Windows ビルド・Gate 0 残試験**
   - `candidate/hip-5c-2c-e1-product-porting-20261213`（`119aeaaab1ad07490f0c1d499a34c42d2ef0bbed`）について、Windows PowerShell 5.1 で Gate 0 残 2 試験（`Test-Evox2RuntimeDependencies.ps1`, `Test-Evox2VulkanCpuAllVariants.ps1`）および `Test-Evox2DependencyInputs.ps1` を再試験する。
   - `Invoke-CodexBuild.ps1 -Worktree -SourceCommit 119aeaaab1ad07490f0c1d499a34c42d2ef0bbed -PreflightOnly -Offline` 後に Vulkan / ROCm Release ビルドを実施する（Gate 1）。
7. **製品累積回帰（Gate 2〜Gate 5）**
   - 移植版 DLL での正式 F1 数値検証・OFF/ON 発火/fallback・32k 正式 6 試行（同生成長 ABBA）・`COMMON-001` / `ROCM-002` / Original / Gemma 4 / Vulkan 退行確認・メモリ/回復/イベント監査を実施する。
8. **正式採用判定**
   - 全ゲート結果を踏まえて運用者が製品採用を判断する（採用時も初期は `GGML_HIP_FAST_PP_MMQ` 既定 OFF を維持）。

---

## 3. 保留・後続工程（今回スコープ外）

- **TG 直接 dot（`GGML_HIP_FAST_TG_DIRECT_DOT=1`）**: 製品採用と追加 TG 高速化は後続工程として保持（E-1 候補には 1 行も含めない）。
- **新規遠隔監督システム開発**: 通常のベンチマークは既存手動計測スクリプトを優先し、新規遠隔監督システムの開発は当面行わない。
- **GitHub push**: 運用者が別途許可したタイミングで EVO-X2 経由（bundle 方式）で実施する。
