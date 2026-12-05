# PERFORMANCE-HANDOFF：次工程（短時間推論・速度計測）計画

本資料は、B1-2E-B2 実モデルロード試験（RunId: `19a0a5b28bab254285d29d2879621e2a`）の実測結果に基づき、次工程である **ROCmFP4 FAST PLE16 短時間推論・速度計測** の前提条件・使用バイナリ候補・安全条件を整理するものである。本ターンでは推論・ベンチマークは実行していない。

---

## 1. 実行バイナリの選定（重要：製品ビルドとの区別）

- **製品ビルド (`a650d641ee99198543697e1e3913c59...`) を ROCmFP4 FAST PLE16 対応と仮定しない。**
  - 本モデル（`general.architecture = qwen4exp`, `q4_0_rocmfp4_fast` + `q3_0_rocmfpx` PLE16）は、`hip-i3c3-b12ea` で構築した **移植版 `w68` 系ソース（`build-h3n` / `C:\llama-build\automation\hip-i3c3-b12ea\model-bin` 由来）** の `ggml-hip.dll` / `llama.dll` でロードが実証された。
- **次工程の短時間推論・速度計測で優先使用するバイナリ候補**:
  - 移植版 `w68` / `build-h3n`（または `hip-i3c3-b12ea` と同一の `qwen4exp` + `ROCmFP4 FAST` + `PLE16` 実装を持つ分離ビルド）配下の `llama-cli.exe` / `llama-bench.exe` および同一ビルド組の `ggml-hip.dll` / `llama.dll` / `amdhip64_7.dll`。
  - 実行前チェックとして、使用予定バイナリのファイル存在・SHA-256・`q4_0_rocmfp4_fast` / `q3_0_rocmfpx` / `qwen4exp` 対応有無を事前確認し、製品リポジトリ `C:\llama-build\automation\llama.cpp-evox2-windows` には手を触れない。

---

## 2. B1-2E-B2 実測に基づくメモリ・時間見積もり

B1-2E-B2 の実測値から、EVO-X2（96 GiB UMA / 32 GiB OS RAM、Commit 上限 `127.647 GiB`）での推論余力は以下のように見積もられる：

| 項目 | Load-Only 実測値 | 短時間推論での追加見積もり・注意点 |
|---|---|---|
| モデル固定アリーナ (`ROCm0`) | `92,951,820,544 B` (`86.568 GiB`) | 固定 |
| モデル CPU バッファ (`token_embd.weight`) | `521,472,000 B` (`0.486 GiB`) | 固定 |
| ロード後 HIP 空き (`hip_free`) | `22,542,184,448 B` (`20.994 GiB`) | KV キャッシュ + 計算グラフ + コンテキストバッファをこの範囲内に収める |
| ロード後物理 RAM 空き (`AvailableRAM`) | `25,164,787,712 B` (`23.437 GiB`) | 十分余裕あり（下限 `4 GiB` に対し約 `19.4 GiB` 余裕） |
| ロード後 Commit 空き | `33,342,504,960 B` (`31.053 GiB`) | 十分余裕あり（下限 `4 GiB` に対し約 `27.0 GiB` 余裕） |
| モデルロード所要時間 | 約 `46.3 s`（アリーナ `1.91 s` + 読込 `43.36 s`） | ウォールクロック上限はロード `50 s` + 推論時間 + 余裕を見て設定する |
| 温度 / GPU 電力（ロード時） | 最大 `33 °C` / `48 W` | 推論時は計算負荷で電力・温度が上昇するため ADLX 監視必須 |

---

## 3. 次工程の前提条件と推奨ステップ

### ステップ A：B1-2E-B2 公式判定 `FAIL / HOLD` の扱い決定（独立レビュー待ち）

- B1-2E-B2 はモデルロード・配置・解放自体は完全成功（`driver_end exit_code=0`、参考診断 `PLACEMENT_PASS`）したが、子プロセス終了 **111.5 秒後** の postflight ADLX #82 の 1 ms クロックスキュー超過により公式リプレイが `FAIL / HOLD` となった。
- 独立レビューおよび運用者判断として、以下のいずれかを選択する必要がある：
  1. **案1（監督の ADLX クロック比較 / postflight 待機を限定修正し、load-only の公式 PASS を確定してから推論へ進む）**:
     - `hip_i3_supervisor.py` / `audit_hip_i3_c3.py` における ADLX タイムスタンプ評価を QPC アンカー整合にするか、postflight で `POST_MS` 充足後に 220 秒満了待ち中の非必須 ADLX 行で `self.failed` を立てない限定修正を独立レビュー後に適用。
  2. **案2（ロード配置事実は B1-2E-B2 生ログで十分とみなし、ADLX 1 ms 超過修正を織り込んだ監督下で短時間推論フェーズへ進む）**。

### ステップ B：短時間推論・速度計測の初回プロファイル案

- **目的**: 実モデルの生成成立確認（出力妥当性・文字化け/NaN なし）と初回 `pp` / `tg` 速度計測。
- **推奨パラメータ（初回最小負荷）**:
  - `-ngl 999`（全49層 GPU オフロード、B1-2E-B2 で実証済み）
  - `--no-mmap`（`load_mode: none` 相当、CPU_Mapped 回避を継続）
  - コンテキスト長: まず `-c 2048` または `-c 4096` の小コンテキストから開始（`hip_free` `20.99 GiB` 内に確実に収める）
  - 生成トークン数: 短時間（例: `-n 32`〜`64`、`llama-bench` は `-p 128 -n 32 -r 1` 等の短条件から開始）
  - GMKtec P-MODE: `Performance` 事前確認必須
  - 監視: 物理 RAM / Commit / ADLX（VRAM・温度・電力・クロック）/ PID WDDM GPU / System & Application Event Log を継続取得
  - 実行回数: 1回承認・自動リトライ禁止を維持

### ステップ C：推論後の展開

- 短時間推論の生成品質と安定性（TDR・WHEA・メモリ回復）が確認できた後に、コンテキスト長拡大や `llama-bench` 複数プロンプト長計測へ段階的に拡張する。
