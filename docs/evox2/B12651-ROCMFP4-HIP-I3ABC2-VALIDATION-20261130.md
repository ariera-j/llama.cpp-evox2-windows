# HIP-I3-A〜C2：実モデル診断設計・外部安全監督・Windows非モデル検証 確定記録

- **記録日**: 2026-11-30
- **対象リポジトリ**: `ariera-j/llama.cpp-evox2-windows`
- **基準SHA**:
  - 更新前 `main`: `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`
  - HIP-2/3 累積検証済みSHA（`codex/b12651-rocmfp4-hip3a-20261129` / `w68`）: `ce6ce3646d7da98b028447b8f42697c78f26f897`
  - 製品SHA（`codex/vulkan-manifest-cpu-variants-20261124`、変更禁止）: `a650d641ee99198543697e1e3913c593059721f7`
- **現在ステータス区分**:
  - HIP-2/3 累積 23 ケース回帰: **PASS**
  - HIP-I3 診断機能（B1/B1-1）: **ソース実装・オフライン検証済み、未ビルド**
  - Windows 非モデル監督（C2-B・C2-C・C2-D1〜D4）: **PASS**（`monitor_source=synthetic`）
  - ライブ監視・モデル用監督配線: **未実装**
  - 実モデルロード: **HOLD**
  - 製品採用: **未実施**

---

## 1. HIP-I3-A：FAST PLE16 ロード・配置検証設計

- **成果物**: `tools/evox2/experiments/hip-i3/design/hip-i3a/`（`HIP-I3A-REVIEW-20261129.zip`, SHA-256 `611cb91452b2f5fdf6557145aef996711b6c312da41d3772cfbbe87f50ede16e`）
- **監査対象**: FAST `50` tensor、FP3 `16` head、全 `1,239` tensor（`Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf`, `93,484,237,760 B`, payload `93,473,212,260 B`）。
- **GPU静的割当見積り**: `token_embd.weight`（`521,472,000 B`）を host、残りを 128 B 切上げした ROCm0 静的合計は **`92,951,820,544 B`（`88,645.764 MiB`）**。
- **通常版 DLL の export 調査と診断版が必要となった理由**: `build-h3n` の `llama.dll`（SHA-256 `b99f49a2263a4d81098f5d0c3bcd94ec30623042a0a3ccabdb96fefa8b4be636`）を `dumpbin` で調査した結果、`llama_internal_get_tensor_map` および `get_tensor` は `LLAMA_API` として export されておらず、通常ログ（`49/49` やバッファ合計）と公開 API だけでは個別 tensor 配置と実割当を証明できないため、別ビルドの最小読み取り専用診断関数（`llama_evox2_set_gate_v1`, `llama_evox2_visit_v1`, `ggml_evox2_alloc_guarded_v1`）と専用ロード driver が必要となった。
- **ロード専用 API 経路**: `llama_model_load_from_file` / `llama_model_free` のみを使用し、context/KV/warmup/decode/encode を生成しない経路を設計（`--no-warmup` や `no_alloc` では目的を満たせない）。
- **mmap/prefetch 指摘と実効 `load_mode=none` の根拠**: 独立レビュー（B1）および過去ログ確認により、ROCM-002 最終 IQ3 PLE16 64k および FAST Vulkan PLE16 の実効値が `load_mode = none` であったこと、さらに `mmap` 時は `PrefetchVirtualMemory` がファイル全体 `93,484,237,760 B` を物理需要として要求し得ることから、初回候補として明示 `none`（non-mmap）を選択した。
- **メモリ予算と未確定項目**: 物理空き・commit・DXGI budget・HIP free の4系統を独立ゲート（開始/終了床 16 GiB、実行中床 4 GiB）とし、物理増分上界が未証明な間は全量課金（`UINT64_MAX`）で HOLD とする。

---

## 2. HIP-I3-B1 / B1-1：診断ソース差分・独立判定器

- **成果物**:
  - 初版: `tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-original/`（`HIP-I3B1-REVIEW-20261129.zip`, SHA-256 `5ea9dbc12fd7a6500fc4403b6e6d84ce2a28ac4daefa383996dafbb4a3929636`）
  - 修正版: `tools/evox2/experiments/hip-i3/diagnostics/hip-i3b1-1/`（`HIP-I3B1-1-REVIEW-20261129.zip`, SHA-256 `db6b81d68f2bdd497530b9e1efe0ca06c04654557dad4b4b331b3ca3521bfeb2`）
- **実装内容**:
  - `hip-i3b1.patch`（`main` には未適用）、診断 driver（`driver/model-load-diag.cpp`）による個別 tensor 配置観測、`ggml_evox2_alloc_guarded_v1` による割当前後安全ゲート、DXGI（`IDXGIFactory4::EnumAdapterByLuid`）/ HIP（`amdhip64_7.dll` `GetProcAddress`）取得とデバイス対応、driver 内部の `heartbeat`・協調停止。
- **レビュー指摘対応と B1-1 の非変更範囲**:
  - B1-1 では独立判定器（`audit.py`）の指摘対応を実施し、`hip-i3b1.patch`（C++差分）および ABI は B1 初版から変更されていない。
- **オフライン検証**: `test_hip_i3b1.py` **35 テスト**（`32 PASS / 3 SKIP`；SKIP は patched source を要する静的検査）。
- **未実施**: 診断版ビルドおよび実モデル実行は未実施。

---

## 3. HIP-I3-B2 / B2-1：外部安全監督・非モデル経路

- **成果物**:
  - 初版: `tools/evox2/experiments/hip-i3/supervisor/hip-i3b2-original/`（`HIP-I3B2-REVIEW-20261129.zip`, SHA-256 `2d45ca921a08083fb7e923f8a1ecb82dccb3803659b39e374672211fba25400e`）
  - 修正版: `tools/evox2/experiments/hip-i3/supervisor/hip-i3b2-1/`（`HIP-I3B2-1-REVIEW-20261129.zip`, SHA-256 `a2f7afc658c4e4da1f75f660e41969690a7a2aa286a17eb5f8ebe52e66ad9b36`）
- **実装内容**:
  - 外部監督（`run_hip_i3_load.py`, `Invoke-HipI3LoadSupervisor.ps1`, `hip_i3_supervisor.py`）、上流 `lease`（`GetTickCount64` 絶対期限）・下流 `heartbeat`（auto-reset Win32 イベント）、`Popen._handle` による PID/creation FILETIME 照合と保持済みハンドル限定 `TerminateProcess`、故障注入ハーネス（`Invoke-HipI3DummyFaultHarness.ps1`, `windows_dummy_fault_harness.py`）。
- **B2-1 レビュー指摘対応**:
  - 仮想 tick 境界試験と実子 Linux mock の時間設定分離（1,100 ms 起動遅延追加）、純粋 `validate_sample` の監督・独立判定器共有（ADLX/RAM/通常監視の厳密キー・無符号整数・未来 capture・期限後復活拒否）。
  - B1 の `PLACEMENT_PASS`（例：`1,124,580 ms` driver ログ）と B2 総合判定（`wall_ms=900,000 ms` 超過で `FAIL`）の明確な区別。
- **オフライン検証**: B2-1 Python **57 PASS / 1 SKIP**（SKIP は `WindowsNative`）。`model` 起動入口は `run_hip_i3_load.py`、PowerShell、supervisor の各入口で終了コード `3`（`HOLD`）により拒否されることを確認。
- **未実装**: 標準監視器（`Monitor-LlamaProcess.ps1`, `Monitor-Evox2RamDetail.ps1`, `evox2-adlx-gpu-monitor.exe`）のライブ接続、および B1 実起動配線は未実装。

---

## 4. HIP-I3-C2：Windows 非モデル監督試験（C2-A〜C2-D4-B）

全試験とも Windows 実機（`C:\llama-build\automation\hip-i3b2`, `C:\Python314\python.exe` CPython 3.14.9 64-bit, SID `S-1-5-21-2646714695-1461090815-2049974805-1003`）で実施。**すべて `monitor_source=synthetic` の非モデル試験であり、実資源監視の合格ではない。**

| 工程 | run_id / 対象 | 結果・主要実測値 | 原ログ保存先 |
|---|---|---|---|
| **C2-A** | 14 固定ファイル配置 | **GO**（14/14 転送前後 SHA-256 一致、reparse なし、w68/h3n/h3t 健全） | `results/hip-i3c2a/` |
| **C2-B** | `WindowsNative` イベント試験 | **1/1 PASS**（0.003s, exit `0`, 3 イベント生成/reset/衝突拒否, `POST_PROCS=0`） | `results/hip-i3c2b/` |
| **C2-C** | `e255b38bedab46d4b1af0805dc2a716b` | **`NON_MODEL_PASS`**（`behavior=normal`, `elapsed_ms=250`, exit `0`, 独立監査一致） | `results/hip-i3c2c/` |
| **C2-D1** | `8756ba181b134a1aa62ee2333bcfb4f2` (`eof-cooperative`) | **`DUMMY_FAULT_PASS`**（`upstream disconnected`, child exit `2`, `stop->exit=15 ms`, terminate なし） | `results/hip-i3c2d123/` |
| **C2-D2** | `04a042e8aa3548b6867a8491a97f8fd8` (`lease-cooperative`) | **`DUMMY_FAULT_PASS`**（`upstream lease expired`, child exit `2`, `stop->exit=16 ms`, terminate なし） | `results/hip-i3c2d123/` |
| **C2-D3** | `78888c506c5c4d909f9624c06736c397` (`lease-hang`) | **`DUMMY_FAULT_PASS`**（`upstream lease expired`, `grace_to_term=0 ms`, `TerminateProcess`, child exit `125`, `stop->exit=5,000 ms`） | `results/hip-i3c2d123/` |
| **C2-D4-A** | `1e10aae80eec46278a9e30f5a979251c` (`disconnect-cooperative` 切断まで) | **`UNCONFIRMED`**（予定された中間状態；controller exit `1`, `reason="requested local SSH disconnect; remote exit requires recovered evidence"`） | `results/hip-i3c2d4a/` |
| **C2-D4-B** | `1e10aae80eec46278a9e30f5a979251c`（回収・実機確認・独立 `replay`） | **PASS**（固定 `replay` `DUMMY_FAULT_PASS`、実機終了・資源回復確認済み） | `results/hip-i3c2d4b/` |

- **原ログ保全**: C2-C および D1〜D4 の各 5 原ログ（`supervisor.jsonl`, `driver.jsonl`, `driver-config.json`, `child.stdout.log`, `child.stderr.log`）、計 **25 ファイル**を保全した。D4-A の `UNCONFIRMED` は歴史的記録としてそのまま維持している。

### D4-B 詳細記録・独立確認・未確認事項

- **D4 実行記録** (`1e10aae80eec46278a9e30f5a979251c`):
  - Supervisor: PID `3796`, creation FILETIME `134404397964295019`
  - Child: PID `2712`, creation FILETIME `134404397966848476`
  - 時系列 (`GetTickCount64` ms): Supervisor 開始 `132628921` -> spawn `132628937` -> ready/start `132629000` -> 最終 heartbeat `132629750` -> stop/stop_set `132629937` -> child exit `132629953`（経過 `1,016 ms`、`stop->exit=16 ms`）
  - 停止理由: `upstream disconnected`、child 終了コード `2`、`TerminateProcess` なし、heartbeat `4` 回、lease 成立 `1` 回（初回のみ）、`supervisor_error` / `operator_required` なし。
  - 実機事後監査（実測値）: 空き RAM `24.871 -> 24.894 GiB`、Commit `9.021 -> 8.980 GiB`、P-MODE `Performance`、OS 起動時刻不変（`2026-11-28T11:39:40.0575102+09:00`）、`POST_PROCS=0`。
- **ChatGPT 独立確認**: D4-B ZIP、SHA256SUMS 掲載 10 ファイル、`remote-manifest.json` と原ログ 5 件、D4-A 固定 capsule、および ChatGPT 側での `windows_dummy_fault_harness.py replay` 実行結果（exit `0`, `DUMMY_FAULT_PASS`, `independent-result.json` とバイト一致）を確認済み。
- **未取得・未確認項目**:
  - Supervisor 自身の実終了コード（SSH 切断後のため直接取得不可）。
  - Named イベント残存確認（`OpenEventW` プローブが二重バックスラッシュにより Win32 エラー `123` `ERROR_INVALID_NAME` を返したため未確認；試験本体の失敗とは区別）。
  - 正常な周期的 lease 更新の複数回継続成功（D1〜D4 はいずれも初回 lease 後に故障注入）。
  - 実資源監視ライブ接続。
  - D4-B 実機読み取り監査の独立 SSH stdout/stderr 原ファイルは未保存のため、報告書（`01-post-disconnect-audit-and-recovery.md`）に基づく確認として記録（再実行による作り直しは行わない）。

---

## 5. 過去報告書の訂正記録（原本不変更）

1. **C2-A 報告書 (`results/hip-i3c2a/05-transfer-manifest-and-sha256.md`)**:
   - `Invoke-HipI3DummyFaultHarness.ps1` の SHA-256 末尾 1 文字（`8`）が転記時に欠落していた（誤: 63 文字 `...78a0dc` / 正: 64 文字 `69625a71a3ae0212f28cc4a45f7986e5f4bb78c5c3b2789d47726b89e78a0dc8`）。C2-B の訂正記録 `results/hip-i3c2b/01-c2a-hash-correction-and-reverify.md` に記録済み。
2. **D4-B 報告書 (`results/hip-i3c2d4b/01-post-disconnect-audit-and-recovery.md`)**:
   - 1.2 節表中の `driver.jsonl` 回収側ローカル SHA-256 欄は転記漏れ・誤記対象として確認が必要であり、実ファイル・`remote-manifest.json`・`SHA256SUMS` の正しい SHA-256 は **`d9352dec712cd9257ee1ae246070eaa18369b6096f0dbbe5f08e60c56ab6846c`** である（実ファイルおよび `SHA256SUMS` は一致済み、元 ZIP・元報告書は変更しない）。

---

## 6. 次工程と HOLD 条件

- **次工程**: **HIP-I3-C3**（標準監視器のライブ接続設計・実装、B1 接続設計・実装、および正常な周期的 lease 更新を複数回継続する非モデル試験の追加）。
- **HOLD 条件**: GPU 物理増分上界の根拠不足、診断版の未ビルド、ライブ監視未実装のため、実モデルロードは引き続き **HOLD** を維持する。
