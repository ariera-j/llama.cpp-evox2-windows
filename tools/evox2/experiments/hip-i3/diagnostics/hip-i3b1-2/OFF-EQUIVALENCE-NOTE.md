# OFF-EQUIVALENCE-NOTE（`LLAMA_EVOX2_LOAD_DIAG=OFF` 等価性根拠）

1. **既存 OFF 基準バイナリの非改変保全**
   - `C:\llama-build\automation\w68`（`ce6ce3646d7da98b028447b8f42697c78f26f897`）および既設 OFF ビルド `w68\build-h3n`・`w68\build-h3t` は一切変更していない（`post-build-host-preservation.json` にて `w68.clean == true` および `build_h3n_exe == true`, `build_h3t_exists == true` を確認済み）。

2. **B1-1 から B1-2 への差分範囲**
   - `hip-i3b1-2.patch` は B1-1 の `hip-i3b1.patch` に対し、`tools/evox2/hip-i3b1/model-load-diag.cpp` のみ変更している。
   - `CMakeLists.txt`, `ggml/include/ggml-evox2-diag.h`, `ggml/src/ggml-backend.cpp`, `include/llama-evox2-diag.h`, `src/CMakeLists.txt`, `src/llama-evox2-diag.cpp`, `src/llama-evox2-diag.h`, `src/llama-model-loader.cpp`, `src/llama-model.cpp`, `src/llama.cpp`, `tools/evox2/hip-i3b1/CMakeLists.txt` の 11 ファイルは B1-1 承認版と完全同一である。
   - `tools/evox2/hip-i3b1/` は `CMakeLists.txt` 内で `if (LLAMA_EVOX2_LOAD_DIAG)` ガード下にのみ存在するため、`LLAMA_EVOX2_LOAD_DIAG=OFF` の構成では一切コンパイル・リンク対象にならない。

3. **結論**
   - `LLAMA_EVOX2_LOAD_DIAG=OFF` 時のビルド結果・ランタイム挙動は B1-1 承認済みの等価性証明を 100% 継承しており、本番推論バイナリ（`build-h3n` / `build-h3t`）への影響はゼロである。
