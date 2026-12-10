# HIP-5C-2 引き継ぎ

HIP-5C-1の安全、数値、初回ベースラインの採用はPASS。HIP-5C-2は今回のレビューと別途開始承認待ち。

- 固定ケース balanced512-fixed、seed 1、T=1024、E=512、全expert20列、warmup 0、samples 1、計時2 op＋検証replay 1。入力準備済みからbackend stream sync復帰までcold 187.2162 ms、steady欄46.5488 ms。replay 46.9705 msは別区間。数値1,546/1,546、非有限0。単発の初回ベースライン。
- 実機の実行ディレクトリ `C:\llama-build\automation\d53r11d2r2fr1\balanced512-fixed-c73783`、run ID `hip-5c-1-balanced512-fixed`。候補は同じ親の `candidate-source`。30件のpinと実機import元は `evidence/remote-import-and-pins.txt`。後継EXEとprobeのパス・SHA-256はMANIFEST。capsuleは `5d3b5eff628046bf739187bcc9a363d1e3d6b931a6b69bd36cafc74f3eb83a72`。
- 終了時boot 73551、FILETIME 134413751685000000、LUID `luid_0x00000000_0x0000d876`、PCI 0000:c5:00.0、local／Performance、System 73783／Application 48568。空きRAM 25,939,660,800 B、commit 10,262,499,328／137,060,225,024 B、GPU Dedicated 404,897,792 B／Shared 69,001,216 B、HIP free 115,659,599,872 B。
- 再開時は終了カーソルから継続してイベントを評価し、boot/binding、対象ハッシュ、現在のOS更新・資源・状態、証跡の鮮度と承認範囲を確認する。同一bootの資格が有効なら再利用し、既存ケース承認は対象を越えて流用しない。
- HIP-5Aの優先順位判断に必要な残件は、F32展開、SGEMM、ID/grouping、同期の内訳。同形状の数値・同期契約を保つ基準計測と、別途承認した計測用の区間観測を対応付ける。今回のop wallから各部分の寄与や高速化倍率は確定できない。

[HIP-5A次工程](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/tools/evox2/experiments/hip-5/static-pp/HIP-5A-NEXT-STEP.md)
