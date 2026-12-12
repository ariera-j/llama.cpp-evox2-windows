# 試作数値契約案（運用者未承認）

適用対象は PP_A0_FAST_MMQ_PROTO=1 の pin 済み EXE に限定。正式適用には明示承認が必要。無指定・0 は既存 dot / compare と F32 境界 1e-7 + γ(1280) Σ|wx| を維持。γ(n)=n·2^-24/(1−n·2^-24)。

## Stage 1 実装照合

入力は固定 fixture の有限 F32。連続32要素ごとに a=max|x|、a>0 の場合 FP32 正確丸め除算 inv=127/a、d=1/inv、q=roundf(x·inv)（最近整数、ちょうど半分はゼロから遠い方）。ゼロブロックは d=q=0。GPU は4要素ずつ、XOR 4,2,1 の8 lane 群で縮約。CPU/GPU 一致は診断版で要確認。

17 B の先頭16 Bは低 nibble 16個、高 nibble 16個の順、末尾1 B は UE4M3 half-scale。符号付き LUT と q の32項 int32 内積 z は絶対値40640以下。CPU は term=double(z)·double(weight_scale)·double(d) の20項を FP64 で累積。GPU は符号付き16項 WMMA 2回後に FP32 スケール乗算・累積。許容値は 1e-7 + γ(80) Σ|term| 固定。sentinel は全行 +0 ビット厳密。全出力有限、mismatch、nonfinite、sentinel_mismatch がすべて0、max_bound_fraction ≤ 1、既存比較点すべての一致を要求。small は全点、balanced は1,546点、全有限検査は26,214,400要素。result.json.numeric はこの段階のみ。出力 hash は全要素から計算。

## Stage 2 元 F32 参照との差

同じ比較位置で既存 dot の FP64 値と出力を比較。絶対最大、RMS、両 L2 norm、cosine を全比較点で算出。相対値は参照非ゼロのみ、p99 は昇順 ceil(0.99 N) 番。N=0 は最大相対値0、p99=null。片側でもノルム0なら cosine=null。非有限出力は Stage 1 で失格となり統計対象外。非有限統計は書込拒否。品質合否閾値は未設定。

file_output 後、同じ run ディレクトリで mmq-numeric.json.tmp を close 後 rename、続いて既存 result.json を発行。capsule と result と sidecar の3件を既存監督 PASS 後に必ず照合。監査非ゼロは試作全体 FAIL。監査は対応関係と統計形式を検査し、生出力から Stage 2 を再計算する機能や署名認証は持たない。Stage 1 PASS は量子化後の実装正当性に限定し、F32 品質・製品採用を承認しない。
