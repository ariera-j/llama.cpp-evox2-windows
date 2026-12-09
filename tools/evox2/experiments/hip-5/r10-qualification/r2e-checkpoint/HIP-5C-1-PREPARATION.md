# HIP-5C-1 初回PP計測の引き継ぎ

候補はbalanced512-fixed、T=1024、E=512、1プロセス、warmup 0、samples 1。保存済み allocation plan は device 1,186,283,776 B、host 339,935,272 B、charge 1,526,219,048 B。60秒を仮置きした場合、PModeTaskLimitは74、設定上限は96。

固定候補の `fixture.cpp` と `report.cpp` では計画上の2 opをcold 1回とsteady 1回として保存し、steady集計は後者だけを用いる。固定候補の `gpu.cpp` ではtimingモードで出力を初期化し、比較用の検証replayを1回追加する。replayは `validation_replay_ms` に独立記録される。計画2 opに検証replayを加え、実dispatchは合計3回。主計測境界は入力準備後からbackend stream sync復帰まで。fixture生成・upload・readback・CPU比較、replayはsteady集計の外側にある。実行期限はこれらを含むプロセス全体に適用する。

総合PASSと現bootのGPU予算・HIP free・RAM／commit、全実行条件の確認を開始条件とする。HIP-5C-1の開始承認はR2Cの承認と別であり、今回の起動回数は0。
