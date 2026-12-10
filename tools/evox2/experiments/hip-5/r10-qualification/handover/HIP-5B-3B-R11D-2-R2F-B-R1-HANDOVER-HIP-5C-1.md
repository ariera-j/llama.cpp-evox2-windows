# HIP-5C-1 引き継ぎ

R2F-B-R1のsmall-2-valid正式適格化は **PASS**。引き継げる結果は、Windows正式check、現bootのB3-2、実機51,200点一致・worker exit 0、回復8.042秒・連続3点、両終了監査、オンラインcensus 55モジュール・必須16パス、terminal-confirmationと両lock解放。HIP-5C-1は成果物レビューおよび別途開始承認を得た後に開始できる。

| 対象 | 固定値 |
|---|---|
| 実機run-root | `C:\llama-build\automation\d53r11d2r2fr1\small-2-valid-c73764` |
| 候補 | `C:\llama-build\automation\d53r11d2r2fr1\candidate-source`。30ファイルのSHA-256と4つの実機import元は `evidence/remote-import-and-pins.txt`。 |
| events.py | `89644998389b4fad39dd1678d8630cb192ec86390ed547ad806b7fb1a57ac44d` |
| 後継EXE | `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`、`b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5` |
| 固定probe | `C:\llama-build\automation\d53r6c\probe\ro_gpu_qual_probe.exe`、`e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49` |
| boot/binding | 73551／134413751685000000、`luid_0x00000000_0x0000d876`／PCI 0000:c5:00.0／local／Performance、Radeon 8060S・gfx1151。 |
| 終了カーソル | System 73764、Application 48557。 |
| 終了資源 | 空きRAM 26,100,543,488 B、commit 10,144,407,552／137,060,225,024 B。最終GPU Dedicated 405,422,080 B、Shared 68,935,680 B、HIP free 115,659,599,872 B。P-MODE Performance。 |

現bootの確認を再利用できる条件は同一boot・binding・対象ハッシュ・状態、証跡の鮮度、有効期間、既存承認の適用範囲。いずれかの変化や新規未評価イベントがあれば再確認する。個別イベント処置とGPU起動承認は本runに紐づく。次工程にはこの終了カーソルから連続する差分、最新のRAM／commit／GPU占有／P-MODE／更新と競合状態、固定バイナリと出力条件を確認する。

balanced512-fixedの既存参考条件はT=1024、E=512、warmup 0、samples 1、計画2 op、device 1,186,283,776 B、host 339,935,272 B、charge 1,526,219,048 B。期限60秒は仮置きのため正式条件とPModeTaskLimitを確定する。計時境界、数値参照、監督・回復と終了監査を開始前に照合する。

- [R11〜R2E累積記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/docs/evox2/ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md)
- [BENCHMARK-RULES](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/docs/evox2/automation/BENCHMARK-RULES.md)
- [PP-A0監督・ケース契約と既存証跡](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/tools/evox2/experiments/hip-5/r10-qualification)
