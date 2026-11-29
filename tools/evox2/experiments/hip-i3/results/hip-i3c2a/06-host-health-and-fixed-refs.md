# 6. 実機健全性と固定情報の確認結果

## 6.1 Git ref・worktree・固定ビルドマニフェスト

- **GitHub `refs/heads/main`**: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`（`rules-main` と一致）
- **製品ref (`codex/vulkan-manifest-cpu-variants-20261124`)**: `a650d641ee99198543697e1e3913c593059721f7`
- **実験ref (`codex/b12651-rocmfp4-hip3a-20261129`)**: `ce6ce3646d7da98b028447b8f42697c78f26f897`
- **実機 clone (`C:\llama-build\automation\llama.cpp-evox2-windows`)**: HEAD `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`、clean
- **既存 worktree (`C:\llama-build\automation\w68`)**: HEAD `ce6ce3646d7da98b028447b8f42697c78f26f897`、clean
- **通常版 (`build-h3n\bin\Release\evox2-build.json`)**:
  - SHA-256: `259ec11f5b4be34218b6737a2b14f7a71dd2f83f5d04d66f79e42cda88478824`
  - Commit: `ce6ce3646d7da98b028447b8f42697c78f26f897`、`Dirty=false`
- **テスト版 (`build-h3t\bin\Release\evox2-build.json`)**:
  - SHA-256: `76b71bee23c3a806ae51bd61a86460aecc5a2d1d009b4163bebaa30d7c3eac59`
  - Commit: `ce6ce3646d7da98b028447b8f42697c78f26f897`、`Dirty=false`

## 6.2 OS・メモリ・P-MODE・プロセス健全性

- **OS起動時刻（Kernel-General 12）**: `2026-11-28T11:39:40.0575102+09:00`（確認時刻 `2026-11-29T22:48:11.4680800+09:00`）
- **P-MODE**: `Performance`（`RawValue=1`、`Source=IP3-WMI-method2`、`Transport=ScheduledTask`、`ProbeSucceeded=true`）
- **物理RAM / コミット（`GetPerformanceInfo`）**:
  - PhysicalTotal: `33,981,009,920 B`（31.647 GiB）
  - PhysicalAvailable: `26,778,312,704 B`（24.939 GiB）
  - PhysicalUsed: `7,202,697,216 B`（6.708 GiB）
  - CommitTotal: `9,660,702,720 B`（8.997 GiB）
  - CommitLimit: `137,060,225,024 B`（127.647 GiB、7.05%）
- **競合プロセス**: `llama*`, `cmake`, `ninja`, `clang*`, `python*`, `evox2*`, `adlx*` の稼働なし（SSHセッション由来の `powershell` のみ）。
- **GPU割当・初期化**: 未実施。
