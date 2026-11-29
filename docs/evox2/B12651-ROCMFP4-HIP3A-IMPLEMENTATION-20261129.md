# HIP-3A Windows HIP FP3 GET_ROWS 実装記録

| 項目 | 固定値 |
|---|---|
| 文書基準 | `6e3c20e8673acd3d08483296278ab59f06584727` |
| HIP-2最終検証済み基準 | `04962bb45a0a933245404ae76311e7e4ee11e67d` |
| HIP-3A実装 | `3febb7e8929c60703a839a5f38aece85250a560d` |
| 製品 | `a650d641ee99198543697e1e3913c593059721f7` |
| 実験ブランチ | `codex/b12651-rocmfp4-hip3a-20261129` |
| 実機worktree | `C:\llama-build\automation\w66` |

[実装コミット](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/3febb7e8929c60703a839a5f38aece85250a560d) は9ファイル、817追加・3削除。decoder、GET_ROWS分岐、支持・実行時の共通predicate、既存テスト条件に隔離した9ケースのハーネスを追加した。

Windows HIPの単一gfx1151でtype 104、K=32/160、一次元I32 index、連続F32出力を支持する。K=288ではgeneric kernelの書込みが重なるため、他の未対応幅とともに選択・実行入口で拒否する。親の行内block境界から始まるFP3 view、stride 73の行padding、非ゼロoffsetのI32 viewを許可する。実行時は3 tensorとも同一deviceの通常実割当を要求する。候補照会は未割当と同一deviceのloader dummyを扱い、CPU・pinned indexのschedulerコピー候補を許す。FP3 decoderはCPU正本と同じ24-bit group・倍率・符号付きゼロを使用する。scale 127～255はゼロ倍率でデコードされ、GGUF validatorでは拒否される。ROCM-002、FAST、CPU/Vulkan codec、loader、汎用schedulerとgeneric kernelを維持した。

| 数値ケース | CPU正本のF32参照SHA-256 |
|---|---|
| 3 | `0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a` |
| 3-X | `07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26` |
| 4、4-V、S-FP3-ID-CPU、S-FP3-ID-PIN | `6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df` |

controllerでは数値6件の参照を生成し、256 scale×8 codeを含むホストdecoder比較で8,192出力がbitwise一致した。既存HIP-2E-4監督ツールmockは13/13。Windows HIPコンパイル、実機GPU数値、配置負例、DLL export、モデル検証は未実施。

Sol HighのCodex表示作業時間は13分33秒、作業報告は12分30秒。週間枠59%→56%、Context 185K used / 475K、実機SSH14回、追加承認0回。controllerの一時mockはヘッダー不足で初回コンパイルに失敗し、修正後に成功した。実機SSH・push失敗は0回。[評価記録](AI-AGENT-EVALUATION-20261127.md)
