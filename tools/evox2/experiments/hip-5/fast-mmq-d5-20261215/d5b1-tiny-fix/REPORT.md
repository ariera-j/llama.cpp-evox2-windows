# HIP-5C-2C-D5B-1 CPU検証記録

実験版 c161aac からローカル d5b1 に固定。完全IDは SOURCE-MANIFEST.tsv。変更は fast_mmq_quantize_q8_1 の逆数判定1か所。fix.patch と before.cu / after.cu を参照。d5b1.bundle は実験版を前提とする差分。共有公開なし。

## F-A01と方式選定

IEEE binary32 最近接偶数丸めで最大有限値と次の仮想値の中点は 2^128 − 2^103。正の a に対して a × 中点 ≤ 127 なら逆数は +Inf。boundary.py の有理数比較とD5Aの実除算探索がともに最大 0x02fe0000（31.75 FLT_MIN）、次の 0x02fe0001 で有限。32 FLT_MIN まで一律に切ると正常値も失う。

方式Aは有限入力を確認した後、inv 非有限の場合だけ a をゼロにして既存の書き込みを通す。32要素ごとの先頭が d=+0、8 lane が各4個の q=0 を書く。無効な逆数を使う乗算・変換は選択しない。入力 NaN/Inf と routing の拒否、全ゼロ、通常の除算2回と roundf、dispatch、WMMA、精度設定に変更なし。追加の除算や配列なし。分岐生成・VGPR・実性能・gfx1151のdenormal処理は未確認。

方式Bの 127×(v/a) は実数で絶対値127以下だが、a/127 は境界でも FLT_MIN/4 以下で、最小subnormalでは丸めて0。FTZや入力のゼロ扱いに依存し、比の計算とscale消失時の処理が増える。方式Aの元F32値に対する絶対誤差は各要素最大 3.732194564e-37。相対誤差は非ゼロで100%。実数内積への寄与差は該当要素の |w| の総和にこの上限を掛けた値以下。FASTの |w| ≤ 2240（224×10）なら全640要素でも約5.36e-31以下。後段やF32累積丸めの保証ではない。直後の有限invでは従来通りsubnormal scaleを許す。

## CPU結果

- tiny.cpp は旧新の関数を直接抽出。shuffleは32値の最大で代用。独立の中点積は有効桁49ビット以内でbinary64に正確。dirty出力、符号付きゼロ、subnormal、FLT_MIN、境界隣接、同一絶対値・ゼロ混在、FLT_MAX、正規・t3・100倍外れ値・ビット分布を確認。旧正常244533ブロックのdと全qがビット一致、旧逆数異常292ブロックはゼロ。全有限ケースでscale有限、qは±127以内。CPUのみでNaNと両符号Infを拒否。
- F1全204800ブロックは旧新とquant32で一致。別途C-2のCPUモデル全26214400出力ハッシュ d5ce68deba999aa0。モデル全体は参照量子化を使用し、抜粋カーネルも部分照合。Stage 1はQ8_1参照1066点で不一致0。Stage 2は元F32参照との観測値 RMS 0.282059、cosine 0.999993283（合否閾値なし）。F2〜F4もPASS。C-2の模擬ベクトルで既知のGCC ABI警告あり。GPUの再試験結果ではない。
- PPL +0.1151% PASSは既存判定。MH-Hard再現的退行4件は未解消。Q8_1起因は仮説。teacher-forced logits比較は後続候補。正式採用HOLD、既定OFF。

## 再現

このoutディレクトリで以下を実行。../work は固定後ソース、../proto は保存mainの tools/evox2/experiments/hip-5/fast-mmq-proto-2c/proto。c2 は既存 controller の c2mmq/out/tests からコピー。D5A再実行は旧式の独立観測用。

    python3 boundary.py
    bash run.sh
    bash c2/run.sh ../work ../proto
    g++ -O2 -ffp-contract=off -fno-fast-math verify_review_a.cpp -o ../review
    ../review
