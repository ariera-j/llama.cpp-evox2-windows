# Review A working notes (facts with source refs) — written 2026-12-15 19:26

Source: src/exp = c161aac (verified tree 971522d). rocmfp4-fast-mmq.cu blob dc0c9479 identical in exp/cand.
Line refs below are rocmfp4-fast-mmq.cu unless noted.

## OFF (conventional) path, FAST weight MUL_MAT_ID (exp ggml-cuda.cu)
- ggml_cuda_mul_mat_id L2818-2820: ROCmFP4 FAST skips mmvq/mmq/mmf; always goes to sorted path L2863-3029.
- Host-side grouping (ids D2H + sync), get_rows src1 -> F32 sorted, per-expert ggml_cuda_mul_mat_cublas_impl<F32> L3016.
- cublas impl L1921-2075: weights dequantized to F32 via convert (convert.cu L558-562 dequantize_block_cont_cuda<32,2,dequantize_rocmfp4_fast>), activations stay F32, cublasSgemm (FP32 in, FP32 out, rocBLAS internal accumulation order unknown).
- -1 sentinel: zero row (L2917-2947). So OFF = F32 activations x exact-F32 weights, FP32 GEMM. FAST adds per-32 int8 activation quantization => "additional quantization" confirmed.
- ggml_cuda_mul_mat (non-ID) for FAST weight always cublas F32 (L2692-2696); T<16 MUL_MAT_ID also stays on OFF path (FAST try returns false -> L3204 staging check -> normal compute).

## Weight decode equivalence
- dequantize.cuh L16-29: scale = e>126?0 : e<8 ? e*2^-10 : (8+e%8)*2^((e>>3)-11); value = magnitude[code&7]*scale, sign if code>8 (code 8 => +0).
- FAST: lut[16]={0,1,2,3,4,6,8,10,0,-1,..,-10} (L171), ue4m3_half[127] table (L173-190), s>126 -> 0 (L217). Low nibble = elems 0..15, high = 16..31 (L209-212) matches dequantize qr=2 (v.x elem j, v.y elem j+16).
- Products |lut|<=10 (<=4 bit) * scale (4-bit mantissa) exact in FP32 both paths => weight decode is mathematically identical (to be checked numerically: table equality, perm emulation).

## Activation quantization (L142-169)
- grid (r,2) x 128 threads; thread handles 4 consecutive elems; i=512*by+4*tx; i>=640 => v=0 (padding).
- amax over 32 elems via shfl_xor 4,2,1 within 8-lane groups (lanes 8g..8g+7 cover elems 32g..32g+31) -> correct block alignment.
- inv = __fdiv_rn(127,a) (a>0 else 0); d = __fdiv_rn(1,inv); q = int8(roundf(v*inv)) (half away from zero). |v*inv| <= 127*(1+2^-23) -> roundf<=127, no overflow, no clamp needed.
- Non-finite input -> __trap (L158) (OFF path would propagate NaN instead).
- Scale stored FP32 (struct d4 {float d[4]; int8 q[128]}) - NOT half. No sum term (weights symmetric, no zero point => sum correction not needed; D4 layout matches upstream MMQ_Q8_1_DS_LAYOUT_D4 semantics).
- d4 index (i/128)*r + col; padding blocks 5..7 written as d=0,q=0; GEMM reads indices 0..5 only.

## GEMM (L230-274)
- tile 64 rows x 32 cols, 4 waves; K loop base 0,8,16 (8 blocks of 32 each = 256), blocks >=20 zero (weight packed=0, scale 0; activation d=0,q=0).
- Per 32-block: two WMMA iu8 16x16x16 (signed A, signed B, clamp=true) accumulated in i32 -> z_b exact (|z|<=32*10*127=40640, no saturation).
- sum[h][l] += float(c)*wd*xd evaluated ((c*wd)*xd) then add; -ffp-contract=off (CMakeLists L152-156) => no FMA. c*wd exact (<=16bit*4bit mantissa), *xd one rounding, += one rounding. Sequential over 20 blocks (+4 zero blocks).
- Lane mapping: A row = wave*16 + lane%16 (mirrored lanes 16-31), B col = h*16+lane%16 (mirrored), D[v] -> row 2v+lane/16, col lane%16 (gfx11 wave32 layout). Writeback L272 uses same mapping. scale index a[wave*16+2l+lane/16].d[kb] consistent.
- CMake TU flags: -fno-fast-math -ffp-contract=off -fhip-fp32-correctly-rounded-divide-sqrt; #error if __FAST_MATH__ (L7-9).

## Numeric model
y_fast[n,m] = sum_{b=0..19} RN(RN(z_b * wd_{m,b}) * xd_{n,b}) (sequential FP32, z_b = sum_k lut*q exact; first product exact)
y_off[n,m]  = sum_k w_{m,k} * x_{n,k}  (FP32 rocBLAS, w exact)
Difference = (Q8_1 quantization error: sum_b wd_b sum_k lut_k (xd_b q_k - x_k)) + FP32 rounding (FAST ~20+20 roundings; OFF ~640 roundings in unknown order).
