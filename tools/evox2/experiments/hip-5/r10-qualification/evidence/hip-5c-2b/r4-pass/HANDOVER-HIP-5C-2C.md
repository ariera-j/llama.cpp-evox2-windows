# HIP-5C-2Cへの引き継ぎ

HIP-5C-2BはR3の正式1プロセスとR4の正式2プロセスでPASS。定常60点を保全済み。後続A/Bに用いる代表値は、プロセス中央値の中央値46.4916 ms。比較時は同形状、同seed、同じ計時境界、同監督版・同bootのペアを揃える。R3/R4の監督版と観測タイミング差はREPORT.mdを参照。

2Aの最有力候補はFAST MMQ（既存MXFP4骨格＋Q8_1＋RDNA3.5 WMMA＋GPU grouping）。代替はF16展開＋混合精度hipblasGemmEx、低リスクの先行候補はCPU groupingのO(E+R)化。区間計測を承認する場合は最小限のinstrumentationを専用DLL・専用出力に適用し、clean基準とは別に評価する。区間計測準備が長期化する場合は、運用者判断により限定FAST MMQと同形状の直接A/Bを先行する選択肢がある。いずれも既存の安全契約と数値検証を適用する。
