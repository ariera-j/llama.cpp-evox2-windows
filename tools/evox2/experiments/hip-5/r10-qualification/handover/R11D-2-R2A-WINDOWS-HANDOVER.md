# R11D-2-R2A Windows 実機引き継ぎ手順（Codex 向け）

## 1. 前提と保全対象

- 本レビュー ZIP の外側 SHA-256・CRC・内部 `SHA256SUMS` を先に照合すること。
- 固定後継 EXE は再ビルド不要（そのまま利用）：
  - `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`
  - `162,304 B` / SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`
- 既存正式候補 `C:\llama-build\automation\d53r11d1r1\candidate-source`、旧 HOLD 証跡・lock、保護済み `\Evox2\PModeProbe` タスクおよび `C:\Program Files\Evox2\PModeProbe` は一切変更しない。
- 現 boot 直近値（OS `26300.10248`、boot `73110`、FILETIME `134412887985000000`、LUID `luid_0x00000000_0x0000d704`、System `73308`、Application `48169`）は**実機で再確認するまで現在値と断定しない**。

## 2. 最小実機適格化ステップ

1. **運用者承認**：案B 観測契約（GPU `1,000 ms` 維持、P-MODE 独立 observer・周期 `1,400 ms`・応答期限 `2,500 ms`・鮮度 `4,500 ms`・最悪検出 `4,525 ms`・終了時固定監査）の承認を得る。
2. **新規隔離 stage 配置と静的検査**：
   - `C:\llama-build\automation\d53r11d2r2a\candidate-source` 等へ展開・転送し、全ファイルの SHA-256 を照合。
   - Windows PowerShell 5.1 で全 `.ps1` の UTF-8 BOM・AST 構文検査、Windows Python で全 `.py` の `py_compile` を確認。
   - 現 boot の OS / boot / FILETIME / LUID / System・Application 最新 RecordID / 空き RAM・commit・競合プロセス・更新待ちなしを確認。
3. **GPU なし独立観測診断**：
   - `diagnostic/host-ready.py` で `gpu-host` / `pmode` の起動・終了固定監査を確認。
   - `diagnostic/host-task.py <luid> <boot_filetime> <boot_record>` で 3 点連続 PASS（`gpu-host <= 1,000 ms`、`pmode <= 2,500 ms`、両終了監査 PASS、handle 解放、残留 0）を確認。
4. **無害 worker による独立 `pmode` observer 込みの停止・回復確認**：
   - 既存 R11D-1-R1 の無害 loader・終端契約の証跡を再利用しつつ、新規 `pmode` observer 追加が影響する「実 SSH 切断時の独立停止・回復 3 点・終了監査・両 lock 保全」を必要範囲で確認。
5. **現 boot の B3-2 限定観測**：
   - 個別承認後、`diagnostic/single-probe.py --repeat <luid> <boot_filetime> <boot_record>` を実施し、DXGI LOCAL 予算・HIP free・probe 実効 DLL・GPU 回復 3 点・回復後新鮮 P-MODE・両終了監査を確認。
6. **`small-2-valid` 単発**：
   - 正式 `connection.json` に `pmode_task_option_b_approved: true` と新規 `Read-PpPModeObserver.ps1` および更新ファイルの `source_pins` を反映し、`run_pp.py check` 後に単発承認を得て実行。
7. **HIP-5C-1**：
   - R11D-2 総合 PASS および別途承認の後に開始。
