# HIP-5B-3 引き継ぎ項目

以下は今回実行していない。次工程は別承認で範囲を確定する。

1. main の HIP-I3 C3 監督・live adapter と HIP-4 の読み取り probe を出発点とし、現 boot の LUID/BDF と DXGI local segment を一意に固定する。同一 adapter の budget/usage と HIP free、runtime reserve と一括確保量を R1 の契約へ入れる。必要値欠測は HOLD。synthetic qualification の結果を GPU 値の証明に使わない。 [HIP-I3 候補](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-i3/supervisor/hip-i3b1-2e-a/candidate-overlay)
2. live の固定 argv と pin 用 stage を照合。h3n の261 runtime項目、PP-A0 EXE、GGML headers/import library、検索環境、実効 module path を observed PID/Creation FILETIME を通して保全する。Read-PpPresence の cold 327–347 ms を考慮し、必要な cadence と1秒 freshness、postflight の末尾順序を持続 observer で実証する。
3. HIP-5B-1 の独立 EXE Windows ビルドと h3n 閉包の検証を個別承認に残す。最初の数値 pilot は小規模 verify 1 op。計測実行の前に safety gate、所有 PID、4 GiB、監視欠測、event、停止と回復の観測を一件の契約に固定する。GPU性能・大規模runはそれぞれ次の判定。

R1 本番監督コードはこの工程で変更していない。Windows 非GPUの成功は実効 DLL/モジュール、GPU演算・割当、GPU producer に適用しない。 [Windows 結果](WINDOWS-QUALIFICATION-RESULTS.tsv)
