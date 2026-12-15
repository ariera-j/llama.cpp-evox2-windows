# D5B-2A 数値判定（実機計測前に固定）

|RunId の第2成分|T|ID pitch B|sentinel行|finite必須|Stage 1/2点数|
|---|---:|---:|---:|---:|---:|
|base|1024|2048|0|26214400|1066|
|tiny|16|40|0|409600|810|
|tail|349|2048|175|8934400|648|
|compact|64|40|16|1638400|78|
|heavy|512|2048|0|13107200|886|
|outlier|64|40|16|1638400|78|

各回1グラフ、seed 1、512 experts、K640、M2560、10 slots。fixtures.txt は名前、T、pitch、sentinel行、点数、重み・活性値・IDハッシュ。baseはD-2Fと同一、出力 d5ce68deba999aa0 が必須。他の出力ハッシュは記録用。CPUモデル結果 cpu-model.log の列は名前、出力ハッシュ、有限検査数、比較点数、最大境界比、Stage 2 RMS、最大絶対誤差、cosine、非ゼロ参照p99相対誤差。GPU測定値ではない。

共通条件は exit 0、ROCm0、eligible dispatch 1件、終了マーカー、fixture一致、0xffで事前充填した全出力が有限、sentinel全要素がビット+0、mismatch 0。Stage 1 は各32値のQ8整数積をFP64でscale適用、絶対差 ≤ 1e-7 + ν/(1−ν) Σ|term|、ν=80×2^-24、最大境界比≤1。Stage 2 は原F32値のFP64内積と比較。統計値の有限性・整合性以外に採否閾値なし。安全・DLL監査は別途必須。

tinyのtoken 0..9 は順に ±0、最小・最大subnormal、FLT_MIN、直後、0x02fdffff、0x02fe0000、0x02fe0001、0x03000000、0x0d800000。各ブロックは正負とゼロを含む。10..15 は偶数ブロックに上記系列、奇数に通常入力。各slotの先頭・末尾等5点以上を照合。CPUは正の絶対値ビット≤0x02fe0000をゼロとする独立判定。token 0..6は全出力ゼロ必須、7,8は全出力絶対値≤6e-31（640×2240×入力最大を上回る保守上限）。7,8の照合点はFTZでゼロ、またはCPUとの差≤1e-36（subnormalの積・部分和消失を考慮）、9は差≤1e-32。D5B_TINY行の2数合計150を確認。ゼロ数だけでFTZを断定しない。混在行は通常境界。出力観測から内部q/dや厳密なGPU切替点を直接証明できない。

tailはF3、compactはF4、heavyはF2のroutingに打ち切り離散べき分布の倍率1..128、outlierはF4の各32値の先頭を±100に置換。旧版への極小値入力、非有限入力、不正routing試験は行わない。

CPU再現はsrcで g++ -std=c++17 -O2 -DPP_A0_FAST_MMQ_PROTO=1 -ffp-contract=off -fno-fast-math fixture.cpp model.cpp -o model の後 ./model。model.cppをcheck.cppに替えると入力照合。test_audit.py はCPUデータによるパーサ単体試験。
