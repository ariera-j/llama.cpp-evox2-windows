# FAST PP MMQ オフロードイメージとISA

TheRock 10.0.0付属の `llvm-objdump --offloading --section-headers` で、ホストCOFF内 `.hip_fatbin` のgfx1151 ELFコードを抽出した。 `llvm-readobj --file-headers --notes --symbols` でEF_AMDGPU_MACH_AMDGCN_GFX1151と4つのカーネルdescriptorを照合。 `llvm-objdump -d --mcpu=gfx1151` の全出力を保存。ホストCOFFのrelocationは `__hipRegisterFatBinary` 1件、`__hipRegisterFunction` 4件を参照する。 `ggml-hip.dll` には抽出済みgfx1151イメージと同一のバイト列がoffset 24,053,760に存在する。

| カーネル | wave | LDS B | private B | VGPR | SGPR | VGPR spill | SGPR spill | max workgroup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fast_mmq_group_ids_tiled | 32 | 4096 | 0 | 6 | 32 | 0 | 0 | 1024 |
| fast_mmq_zero_sentinels | 32 | 0 | 0 | 5 | 11 | 0 | 0 | 1024 |
| fast_mmq_quantize_q8_1 | 32 | 0 | 0 | 39 | 35 | 0 | 0 | 1024 |
| fast_mmq_gemm_wmma | 32 | 24192 | 16 | 256 | 29 | 3 | 0 | 128 |

- GEMMの `v_wmma_i32_16x16x16_iu8` は32/32が `neg_lo:[1,1,0] clamp`（src0、src1ともsigned INT8）。 `v_perm_b32` は6件。scratch load/store 3組をmetadataと照合した。
- 量子化内の `127.0f/a` と `1.0f/inv` はともに `v_div_scale_f32`、逆数、FMA補正、`v_div_fmas_f32`、`v_div_fixup_f32` の系列。先頭はそれぞれ0x4F34と0x5034、最終fixupは0x4FA0と0x509C。分離されたGEMMの浮動小数点乗算・加算も確認した。
- K末尾は量子化の640比較（0x4CA4）と実行マスクで読出しを抑止。GEMMでは量子化済み重みの20ブロック境界に対して0x6F30と0x7034で比較し、4バイト読出し（0x7004）と8ビットスケール読出し（0x70E0）を実行マスクでガード。範囲外に対応する読出し値は0で初期化。
- B-2通常試作に対し、GEMMはVGPR 256、LDS 24,192 B、private 16 B、VGPR spill 3、WMMA 32件、perm 6件が一致。SGPRは28→29。量子化はVGPR 16→39、SGPR 14→35、グループ化はVGPR 9→6、SGPR 26→32。sentinelはVGPR 5のままSGPR 10→11。試作HSACO 17,936 Bに対し統合は28,792 B。性能への影響は未計測。

原本は `C:/llama-build/automation/w71/build-r-fmmq1` 配下。COFF 52,333 BのSHA-256は `934ae5d82d1887829f159a7ac792afc0817424224074d0ce75492de853f3bcac`、gfx1151 ELF 28,792 Bは `23d2ca05d70c1f8a4dc04fb62b957eec77b4e8d61ed152db4502c57812a06c66`。パスと抽出時点のDLL照合は `linked-gfx1151-image.txt`。
