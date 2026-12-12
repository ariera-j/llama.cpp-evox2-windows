# HIP-5C-2C-B-3 への引継ぎ

## 1. B-2 完了状態

- 診断版（`PP_A0_FAST_MMQ_PROTO=1`, `PP_A0_MMQ_DIAG=1`）および通常試作版（`PP_A0_FAST_MMQ_PROTO=1` のみ）の Windows ビルド、静的検査（`dumpbin`, 埋込 `gfx1151` HSACO 抽出・`llvm-readobj`・`llvm-objdump`）、および 262 ファイル runtime 閉包配置が完了した。
- **EXE は未起動**（GPU probe・GPU 数値検証・A/B 計測は未実施）。
- 既存 baseline（`d53r11c`）、外部 5 DLL、製品ソース、実験 DLL、正式監督コード、旧 HOLD は無変更。

### 新規ビルド固定 pin

| 種別 | runtime EXE パス | サイズ (B) | SHA-256 | マニフェスト |
|---|---|---:|---|---|
| 診断版 | `C:\llama-build\automation\d53c2cbd\runtime\evox2-pp-a0.exe` | 224,256 | `9c822bd7389140588daa0b17aa3a3cd316e57ebdc5a992b33ffae9be03e2a31a` | `C:\llama-build\automation\d53c2cbd\build\PP-A0-BUILD-MANIFEST.json` |
| 通常試作版 | `C:\llama-build\automation\d53c2cb\runtime\evox2-pp-a0.exe` | 219,648 | `3e938a26e97a726e86c7a50d70abfb650ec814df3c6c9adb5bb73e506dffeadd` | `C:\llama-build\automation\d53c2cb\build\PP-A0-BUILD-MANIFEST.json` |
| 既存 baseline | `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe` | 162,304 | `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5` | 既存 `d53r11c`（無変更） |

- `capsule.build_pins` は既存の厳密 6 キー契約（`exe`, `ggml.lib`, `ggml-base.lib`, `ggml.h`, `ggml-backend.h`, `ggml-alloc.h`）を維持すること。`amdhip64.lib` は `PP-A0-BUILD-MANIFEST.json` にのみ記録済み。

---

## 2. B-3 開始前に運用者承認が必要な項目

1. **試作数値契約の適用承認**（`NUMERIC-CONTRACT.md`、現時点で未承認）:
   - **Stage 1**: 量子化後 FP64 参照（許容値 `1e-7 + gamma(80) * sum(|term|)`、sentinel は `+0` ビット厳密、全要素有限・mismatch=0）
   - **Stage 2**: 元 F32 参照との差分統計（絶対最大・RMS・L2 norm・cosine・p99 相対差、品質合否閾値は未設定）
   - **`mmq-numeric.json` + `verify_mmq_sidecar.py`** による補足監査（正式監督 PASS 後に必ず実行、非ゼロは試作全体 FAIL）
   - **診断版での CPU/GPU q 値・scale bits 直接照合**
   - ※ Stage 1 PASS は量子化後実装正当性に限定し、F32 製品品質 PASS と明確に区別する。
2. **GPU 実行・計測の各工程承認**（自動移行禁止）。

---

## 3. B-3 実施手順（B-1 HANDOVER 継承 + B-2 確認事項）

1. **実機最新状態の再適格化（必須）**:
   - B-2 観測時の boot `75002` / System `75225` / Application `49415` は履歴として扱い、B-3 開始時に最新の boot・LUID・カーソルを再取得する。
   - 既存 B3-2 再適格化、正式 EventAudit（前回正式 System `74533` / Application `48988` 以降の全未監査差分）、更新関連プロセス、正式 `check`、Performance / Method ID 2（`PMODE-FRESHNESS-2` 正式版）を確認する。
2. **診断版 (`d53c2cbd`) による順次 verify**:
   - `small-valid` → `small-edges` → `small-sentinel` を個別に実行（各回の終端確認・lock 解放・新規イベント 0 を確認してから次へ進む）。
   - 別承認で `balanced-fixed` (`T=1024, active=512`) の verify を実行し、26,416 件の 0.5 タイを含む CPU/GPU q 値・scale bits 直接照合を確認する。
   - 診断版の実行時間は性能値に使用しない。
3. **通常試作版 (`d53c2cb`) の再確認と初回 1+1 A/B 計測**:
   - `small` 系の順次 verify と `verify_mmq_sidecar.py` 監査を通過後、同一 boot・同一監督・同一 P-MODE・同一 fixture で baseline (`d53r11c`) 1 プロセス完了後に prototype (`d53c2cb`) 1 プロセスのみを実行する（6 件一括起動禁止）。
4. **注意すべき B-2 静的観測事項**:
   - **遅延ロード DLL と実行時 census**: 本試作は rocBLAS / hipBLASLt 演算を通らないため、実行時 census で遅延ロード DLL（`H3N_ALL 11/11`）の実ロード状況が baseline と異なる可能性がある。欠落時は停止して報告し、DLL 強制ロードや監査条件の緩和は行わない。
   - **レジスタ・spill**: `fast_mmq_gemm_wmma` は `VGPR=256`, `private_segment_fixed_size=16 B`, `vgpr_spill_count=3`, `LDS=24,192 B` である。初回 1+1 計測で性能が期待を下回る場合、B-1 実装担当（Astra）への最適化フィードバック材料として活用できる。
