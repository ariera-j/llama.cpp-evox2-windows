# HIP-5C-2C-A → HIP-5C-2C-B 引き継ぎ文書（HANDOVER）

次工程（`HIP-5C-2C-B`）の実装担当者が再調査を最小限にして FAST MMQ 限定試作の実装・検証に着手できるよう、確定事項・実装手順・落とし穴・承認待ち事項をまとめる。

---

## 1. 固定基準と確定ベースライン

- **固定 `main` SHA**: `1918224594fa7478199f06d6bbf11ab48f117905`（Tree: `ed18ba32768c62c119537a7c6f70d50dc15ef5bd`）
- **確定ベースライン（`HIP-5C-2B` PASS）**:
  - `balanced512-fixed` (`seed=1`, `T=1024, E=512, K=640, M=2560, slots=10`, `cold=1, warmup=5, steady=20, replay=1`, 独立 3 プロセス steady 60 点)
  - 代表値: **`46.4916 ms`**（`721.73 GFLOP/s`, `220,255 routed slots/s`, CV `1.081%`, FP64 `1,546/1,546`, output hash `1cf617311d189595`）
  - 既存 EXE: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`（無変更維持）
- **既存監督正本**: `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/`（`PMODE-FRESHNESS-2` 採用済み、`connect.py` `7143dc7a...`、`PModeTaskObservation.ps1` `8b21eb37...`）。

---

## 2. 実装方針（最短経路）

1. **`ggml-hip.dll` と製品コードは初回試作では変更しない。**
2. 新規隔離ステージ（例: `C:\llama-build\automation\d53c2cb\`）へ `pp-source/` を複製し、`fast_mmq_proto.h` / `fast_mmq_proto.hip` を追加して、既存と同じ TheRock 10.0.0 `clang++.exe` で `runtime\evox2-pp-a0.exe`（`-DPP_A0_FAST_MMQ_PROTO=1`）をビルドする。
3. 既存 `g.w->data`, `g.x->data`, `g.y->data`, `g.ids->data`（`ROCm0` デバイスポインタ）を直接入力として、4 カーネル（`fast_mmq_group_ids` → `fast_mmq_zero_sentinels` → `fast_mmq_quantize_q8_1` → `fast_mmq_gemm_wmma`）を専用 `proto_stream` で実行し、`hipStreamSynchronize(proto_stream)` で同期する。
4. 詳細は同封の `IMPLEMENTATION-PLAN.md`・`SOURCE-REFERENCES.md`・`VALIDATION-PLAN.md` を直接参照すること。

---

## 3. 実装時の重要落とし穴 5 選（再調査不要）

1. **`block_rocmfp4_fast` は `block_mxfp4` とフィールド順が逆**:
   - FAST: `{ uint8_t qs[16]; uint8_t e; }`（`e` が byte 16）。MXFP4 は `e` が byte 0。
2. **LUT とスケールが異なる**:
   - LUT は `kvalues_rocmfp4 = {0,1,2,3,4,6,8,10, 0,-1,-2,-3,-4,-6,-8,-10}`（`12` ではない）。
   - スケールは UE4M3 half-scale（`e <= 0x7e` 有限、`e >= 0x7f` は `0.0f`）。E8M0 ではない。
   - Nibble 順は下位 nibble = `0..15`、上位 nibble = `16..31` で `get_int_from_table_16`（`ggml_hip_perm`）と完全一致。
3. **既存 `mm_ids_helper` (`mmid.cu`) はそのまま使わない**:
   - `-1` sentinel で `expert_used < expert` が誤加算され、さらに `small-edges` の同一 token 内重複 expert でデータ競合・欠落が起きる。設計どおり `O(E+R)` LDS histogram/scan/scatter（`fast_mmq_group_ids`）＋`fast_mmq_zero_sentinels` を実装すること。
4. **`quantize_mmq_q8_1` の `amax == 0` ガード必須**:
   - `K=640` を `1024` にパディングするため `i0 >= 640` は全ゼロブロックになる。上流 `127.0f / amax` だと `0 * Inf = NaN` になるため、`amax > 0.0f` ガードを必ず入れること。
5. **既存監督との契約維持**:
   - EXE 名は隔離ステージ内でも **`evox2-pp-a0.exe`**（`Observe-PpPresence.ps1:76`）、CLI は固定 18 引数（`run_pp.py:423`）、`result.json` は厳密 14 キーの `numeric`（`pp_a0_io.py:260`）。Stage 2（元 F32 参照との量子化誤差統計）は別ファイル `mmq-numeric.json` へ出すこと。

---

## 4. 次工程着手前の承認・確認事項

1. **運用者承認（数値検証契約）**:
   - FAST MMQ 試作 EXE（`-DPP_A0_FAST_MMQ_PROTO=1`）に限り、`result.json` の `numeric` 欄へ Stage 1（`dot_q8_1_ref`）照合結果を出力し、元 F32 参照との誤差統計を `mmq-numeric.json` へ分離保全することの承認（既存 baseline EXE の F32 契約は無変更）。
2. **実機工程の開始ゲート（2026-12-12 11:20 JST 手動点検は正式 clearance ではない）**:
   - 実機は `KB5143899` 適用で boot `75002`（OS `26300.10253`, LUID 末尾 `d86a`）へ更新済み。
   - 実機ビルド・GPU 実行の前に、現 boot `75002` での B3-2 再適格化、正式 `EventAudit`（前回正式カーソル System `74533` / Application `48988` からの差分）、および更新関連プロセスの最新確認を必ず実施すること。
3. **実機 build preflight で最初に確認する 2 点**:
   - TheRock 10.0.0（`_rocm_sdk_devel`）内の `amdhip64.lib` と HIP ヘッダの正確なパス。
   - `clang++.exe -x hip --offload-arch=gfx1151` で `__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32` と `__builtin_amdgcn_perm` が警告・エラーなくリンクできること。

---

## 5. 禁止事項（継続）

- `d53r11c`（確定ベースライン）および `w68/build-h3n` の上書き・変更禁止。
- `ggml/` 製品ソースの無承認変更、自動 `test-backend-ops.exe` 実行、安全監督契約・P-MODE 保護タスク/ACL の変更禁止。
- 監督ツールや起動時点検ツールへの不要な機能追加禁止。
