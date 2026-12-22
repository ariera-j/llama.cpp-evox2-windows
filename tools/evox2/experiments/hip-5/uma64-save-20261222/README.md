# HIP-5C-UMA64-SAVE-20261222 保存索引

- **保存日**: `2026-12-22` JST（計測日: `2026-12-21` JST）
- **実行バイナリ**: `C:\llama-build\automation\w74\build-rm\bin\Release\llama-cli.exe`（Build `12700`, Commit `4a71c0f10`, `ROCm0`）
- **確定報告書**: [ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md)

## 収録ファイル

- `uma64-runs-summary.tsv`: 2026-12-21 の UMA64 6 run（B08 初回/再計測、B04-off/on、B05-off/on）の生ログ再集計
- `uma64-vs-uma96-comparison.tsv`: B04/B05 についての UMA64 (2026-12-21) vs E2C2 UMA96 (2026-12-20) 比較集計
- `HANDOVER-NEXT.md`: 次工程への引き継ぎ（`M-19` -> `M-01` -> `M-02` -> `M-03`）
- `SHA256SUMS`: 本ディレクトリ収録ファイルおよび実機原 ZIP 6 件の SHA-256

## 原始ログ所在（EVO-X2 実機）

実機ログルート: `C:\llama-build\_logs\codex`

1. `20261221-220458-282-cli-rocm-b12700-ctx4096-35a32d943eeb`（B08 Original 初回・PID 7448 競合あり参考）
   - ZIP SHA-256: `28503ad76a4d63344cf7a98102b38640e0d5f3b490207d1bc83003f244e3b7ea`
2. `20261221-222130-293-cli-rocm-b12700-ctx4096-35a32d943eeb`（B08 Original 再計測・競合終了後）
   - ZIP SHA-256: `9145e550912ec4dd7f4daef9bf9895088478243094fb0a7f1e4cf59091e9a123`
3. `20261221-223557-361-cli-rocm-b12700-ctx65536-707f1c6045a5`（B04-off UMA64）
   - ZIP SHA-256: `cfb2bba885730ef7d6a7a1f22875a4d9b8412402d42424173e91a661df77c124`
4. `20261221-224935-768-cli-rocm-b12700-ctx65536-3e9bcf9f980e`（B04-on UMA64）
   - ZIP SHA-256: `3d5002251a9b45c30b78e654f6ee12c264954a380d9cbf4ab687a02cad9322b6`
5. `20261221-230109-503-cli-rocm-b12700-ctx65536-a9769c2d524b`（B05-off UMA64）
   - ZIP SHA-256: `45eed2d4b20d074990021a5dd5df86f786a90848168d28509972ae9567d23f25`
6. `20261221-231656-513-cli-rocm-b12700-ctx65536-bc1049605c9a`（B05-on UMA64）
   - ZIP SHA-256: `9776c29c2aeef91d6cf64126846ad7c9bb73a07a91bb1d0260b0a357153c6789`
