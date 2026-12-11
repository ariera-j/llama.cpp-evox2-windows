# HIP-5C-2Cへの引き継ぎ

HIP-5C-2BはPhase AでHOLD。着手条件はHIP-5C-2Bの正式PASSと定常60サンプルの保全。再開時はWER原報告とその他の実験間イベントの個別評価・承認、未読の後続差分、更新静止、現bootの安全条件を確定する。現bootのB3-2をレビュー済み手順の3起動で取得し、現在のbindingと承認済みカーソルを使って正式checkを行う。第1プロセスの全監査PASS後に第2、第3を順次実施する。

HIP-5C-2Bで採用値が確定した後に、2Aで調査した最有力候補のFAST MMQ（MXFP4骨格、Q8_1、RDNA3.5 WMMA、GPU grouping）を進める。代替はF16展開＋混合精度hipblasGemmEx。CPU groupingのO(E+R)化は低リスクの先行候補。区間別計測では最小限のinstrumentationを専用DLLと専用出力に適用し、clean条件の基準値を保持する。区間別計測の準備が長期化する場合は、運用者判断により限定FAST MMQと同形状の直接A/Bを先行できる。安全契約と数値検証を適用する。
