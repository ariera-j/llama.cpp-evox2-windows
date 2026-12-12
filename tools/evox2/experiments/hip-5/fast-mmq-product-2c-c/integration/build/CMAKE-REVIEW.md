# CMake blob個別レビュー

`cmake-review.diff` は固定統合コミットとそのparentの差分。C-2 `integration.patch` の対応部分とバイト単位で一致した。対象は `ggml/src/ggml-hip/CMakeLists.txt` のみ。旧blob `aa9d2956cee703af4e7821532a1055f396b3d0ff`、新blob `9a308d9276d1661d61402dd3afeef936f690a416`。追加6行、削除0行。

`if (WIN32)` 内の `set_property(SOURCE ... APPEND PROPERTY COMPILE_OPTIONS ...)` は、既存のHIP GLOB対象に含まれる `rocmfp4-fast-mmq.cu` だけに `-fno-fast-math -ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt` を付与する。依存先・バージョン・キャッシュ設定、新規外部依存、FetchContent・ExternalProject、ネットワーク取得制御の変更0件。

HIP-3の先例 `ce6ce3646d7da98b028447b8f42697c78f26f897` と同じ方式を採用。 `Assert-Evox2DependencyInputs` の固定比較先 `f5e6915c28f10330885fcb9243a93ae98d3115ab`、パスと完全blobの照合、既存例外、未追跡・無視ファイル・package/submodule監査に変更なし。キャッシュ検証とOffline条件も同じ。監査モジュールは説明コメントと新blobの1件、テストは既存fixtureを再利用した回帰のみ。
