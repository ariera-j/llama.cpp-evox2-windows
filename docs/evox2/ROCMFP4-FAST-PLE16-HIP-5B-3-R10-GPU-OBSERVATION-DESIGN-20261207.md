# HIP-5B-3B-R10 GPU 観測設計の読み取り専用再評価（2026-12-07）

本書は、`HIP-5B-3B-R10B-R2` で直接的な阻害要因となった **P-MODE 取得と GPU 連続観測の時間制約** について、保存済みソース・一次証跡・正式な安全規則に基づく読み取り専用の設計調査結果をまとめたものである。

- **基準 `main` SHA**: `3f935bb03cc61185d324e652bee805c72b84543c`（Tree `2ff591759a3b48270097efaad5462db2c832f97c`）
- **参照した主要ソース・規則**:
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/PModeTaskObservation.ps1`
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/Read-PpGpuHost.ps1`
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/transport.py`
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/adapters.py`
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live/connect.py`
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/supervisor.py`
  - `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/diagnostic/single-probe.py`
  - [PMODE-PROBE.md](automation/PMODE-PROBE.md)、[BENCHMARK-RULES.md](automation/BENCHMARK-RULES.md)、[AGENT-RULES.md](automation/AGENT-RULES.md)、[HIP-5B-3B-WINDOWS-PLAN.md](../../tools/evox2/experiments/hip-5/live-adapter/HIP-5B-3B-WINDOWS-PLAN.md)、[LIVE-ADAPTER-DESIGN.md](../../tools/evox2/experiments/hip-5/live-adapter/LIVE-ADAPTER-DESIGN.md)
- **本書の範囲**: 読み取り専用の設計比較と推奨案の文書化のみ。新規実装、閾値・鮮度条件・安全規則の独断変更、実機試験は実施していない。

---

## 1. R10B-R2 実測ボトルネックの定量分解

R10B-R2 の B3-2 再試験では、GPU probe 起動前の初期 `gpu-host` フレームが `gpu-host: unsolicited or delayed response` で拒否され HOLD となった（[R10B-R2-repeat2-gpu-host.stdout](../../tools/evox2/experiments/hip-5/r10-qualification/evidence/R10B-R2-repeat2-gpu-host.stdout)）。当該フレーム内の QPC（10 MHz, 1 ms = 10,000 ticks）から実測区間を分解すると以下のとおりである。

| 処理区間 | ソース箇所 | 実測時間 (ms) | 全体比率 | 性質 |
|---|---|---:|---:|---|
| 1. `Get-BootIdentity`（前）+ `Get-PModeAdmission`（COM タスク定義・DACL 照合・保護ファイル 2 本の SHA-256 計算） | `Read-PpGpuHost.ps1:60`, `PModeTaskObservation.ps1:23-70` | **182.3 ms** | 18.3% | **毎観測で重複実行**（起動時・前後監査で代替可能） |
| 2. 直接 ACPI-WMI Method 2 試行（通常権限で既知の `WmiOpenBlock` error 5） | `Evox2.Common.psm1` (`Get-Evox2PModeMetadata`) | **117.4 ms** *(定常 0.6–2.5 ms)* | 11.8% | 通常権限では必ず error 5 で失敗（初回のみ大きい） |
| 3. 直接失敗 → COM `Run($null)` 要求〜返却 | `Evox2.Common.psm1` | **19.7 ms** | 2.0% | タスク起動オーバーヘッド |
| 4. `\Evox2\PModeProbe` 実行〜`state.json` 新規書込検知〜JSON 読取 | 保護タスク（PS 起動 + Method 2 + 原子的書込） | **583.7 ms** *(定常 438–445 ms)* | 58.7% | タスク本体の固有コスト（PS プロセス起動を含む） |
| 5. タスク終了後の `Ready` かつ `0 instance` 待ち | `PModeTaskObservation.ps1:78-83` | **18.7 ms** | 1.9% | R10B-R2 で追加された安全な終了待ち |
| 6. **native PDH（WDDM Dedicated / Shared 取得）** | `Read-PpGpuHost.ps1:69-73` (`PpGpuPdh.cs`) | **3.0 ms** *(定常 0.1–0.3 ms)* | **0.3%** | **本来の GPU メモリ観測本体** |
| 7. `Get-BootIdentity`（後、`Get-WinEvent` 再実行）+ フレーム終端 | `Read-PpGpuHost.ps1:85-86` | **69.0 ms** | 6.9% | **毎観測で重複実行**（OS 再起動なしに boot は変化しない） |
| **合計（`capture` → `end`）** | `Read-PpGpuHost.ps1:59-86` | **995 ms** | **100%** | さらに JSON 変換・pipe 送信・Python 受信が加算 |

**重要な事実**:
- 本来の GPU メモリ観測（native PDH）は **0.1〜3 ms** であり、995 ms の **99% 以上** が P-MODE タスク起動と毎観測の重複検査（boot EventLog 2 回、保護ファイル SHA-256×2、DACL、直接 WMI 失敗待ち）に費やされている。
- `transport.py:162-163` は `issued <= received`、`received - issued < timeout`（`single-probe.py` では 1,000 ms）、`tick() - received < WRITE_AGE`（250 ms）の 3 条件を単一のエラー文言 `unsolicited or delayed response` で拒否しており、発行・受信 QPC が未保存のため個別分岐は未確定だが、`capture -> end` 単独で 995 ms に達していたことから 1,000 ms 応答期限への到達が極めて高い確率で関与している。

---

## 2. 各要件の由来・目的・必要性の分類

各条件を **「正式な安全規則（`AGENT-RULES` / `BENCHMARK-RULES` / `PMODE-PROBE`）」「PP-A0 監督契約（HIP-I3 C3 継承）」「実装上の保守的な追加設計（HIP-5B-3A〜R10B-R1）」「今回の試験用制約（R10B-R2）」** に分類する。

| 条件 | 定義箇所 | 由来・目的 | 分類 | 備考 |
|---|---|---|---|---|
| **GPU 合成幅 1,000 ms 以下** (`GPU_SPAN = 1000`) | `adapters.py:8-9`, `LIVE-ADAPTER-DESIGN.md:22`, `HIP-5B-3B-WINDOWS-PLAN.md:19` | `gpu-probe`（DXGI/HIP）と `gpu-host`（PDH + boot + P-MODE）の採取区間を 1,000 ms 以内に揃え、同一時点の GPU 状態として結合するため。 | **実装上の保守的な追加設計**（HIP-5B-3A 暫定設計値） | `adapters.py:8` に `# Conservative PP-A0 pairing limit. Windows qualification must demonstrate it.` と明記。正式安全規則の固定値ではない。 |
| **GPU 観測鮮度 4,500 ms 未満** (`GAPS["gpu"] = 4500`) | `supervisor.py:9-10`, `LIVE-ADAPTER-DESIGN.md:21` | 実行中・回復中に 4.5 秒以上 GPU 観測が更新されない場合、`missing or stale gpu` で即座に停止ラッチを掛けるため。 | **PP-A0 監督契約**（HIP-I3 C3 継承の安全条件） | `supervisor.py` の中核安全条件。緩和しない前提とする。 |
| **transport の要求・受信期限 1,000 ms** | `connect.py:207` (`confirm_host_before_probe`), `single-probe.py:149,186,218` | `gpu-host` 応答が `GPU_SPAN = 1,000 ms` に収まることを入口と診断で保証するため。 | **実装上の保守的な追加設計＋今回の試験用制約** | `LIVE-ADAPTER-DESIGN.md:21` および `connect.py:277` の定常 GPU 応答期限は **3,000 ms**。R10B-R1/R2 で admission と診断を 1,000 ms に絞った。 |
| **`WRITE_AGE = 250` ms** | `transport.py:13,112,163`, `LIVE-ADAPTER-DESIGN.md:21` | 送受信スレッドと制御ループ間のキュー滞留（250 ms 超）を検知して停止するため。 | **実装上の保守的な追加設計**（HIP-5B-3A パイプ遅延検知） | 本来はパイプ滞留検知用だが、`transport.py:162-163` で応答タイムアウトと同じエラー文言に合流している。 |
| **GPU 観測ごとの新鮮な P-MODE 取得** | `supervisor.py:18,139`, `adapters.py:57-58`, `Read-PpGpuHost.ps1:63` | `supervisor.py` の `gpu` フレームに `BOOT_BINDING = ("boot", "adapter", "segment", "pmode")` を含め、毎 GPU 観測で `Performance` 維持を確認するため。 | **PP-A0 監督契約＋実装上の保守的な追加設計** | 従来の CLI/Bench 規則（開始・終了時確認）より大幅に厳格。P-MODE 変更が電力・クロック・熱挙動に影響する可能性を排除しない設計。 |
| **毎観測での保護ファイル SHA-256 照合、タスク定義・DACL 確認** | `PModeTaskObservation.ps1:23-70` | 保護済みタスクおよび保護コピー 2 ファイルの改ざん・状態異常がないことを毎呼出し前に確認するため。 | **今回の試験用制約**（R10B-R2 で追加） | `PMODE-PROBE.md` では管理者更新時および事前監査で確認する項目であり、1.4 秒ごとの再ハッシュ・DACL 照合は要求していない。 |

### 従来の CLI・Bench の P-MODE 確認との違い

- **従来の CLI / Bench（`BENCHMARK-RULES.md` §2/§5、`PMODE-PROBE.md`、`RUNBOOK.md`）**:
  - 計測の**開始時と終了時**に `Get-Evox2PModeMetadata` を呼び出し、`conditions.json` / `result.json` に記録する（ADLX 電力は補助的整合性情報）。
  - 無人計測の run 単位では、開始時・終了時の P-MODE 変化があれば**後続セルを停止**する。実行中の 1.4 秒ごとのタスク起動は行っていない。
- **PP-A0 監督（現行候補）**:
  - `supervisor.py` が `gpu` フレームごとに `pmode == "Performance"` を要求し、`Read-PpGpuHost.ps1` が毎 `sample`（1.4 秒間隔）で同期的に `\Evox2\PModeProbe` を起動している。
  - **重要**: 現 boot の観測結果だけを根拠に「P-MODE 変更は安全上無関係」と仮定してはならない。P-MODE 変化は電力・クロック・熱挙動および性能妥当性に直接影響し得るため、検出・停止または無効化の仕組みを明確に維持する必要がある。

---

## 3. 設計候補 A / B / C の比較

以下の 3 案を比較評価する。

- **案 A**: 現行の毎観測 P-MODE 取得を維持し、不要な重複処理を除去する（最小修正案）。
- **案 B**: P-MODE と GPU メモリ観測を独立した有界な観測経路に分離し、それぞれの鮮度・停止条件を管理する（経路分離案）。
- **案 C**: 既存規則で許容される場合に限り、運用者立会いの固定短時間計測に適用できる開始・終了時 P-MODE 確認方式を検討する（短時間限定・標準準拠案）。

### 3.1 比較マトリクス

| 評価軸 | 案 A：毎観測 P-MODE 維持＋不要処理除去 | 案 B：P-MODE / GPU メモリ経路分離 | 案 C：運用者立会い固定短時間の開始・終了時確認 |
|---|---|---|---|
| **安全性と根拠** | **高**。現行 `supervisor.py` の全安全契約（4.5 s 鮮度、1.0 s 合成幅、毎観測 P-MODE）を無変更で維持。 | **高**。GPU メモリ（4.5 s 鮮度・1.0 s 合成幅）と P-MODE（独立鮮度・変更時即停止）を両立し、タスク遅延による GPU 観測阻害を構造的に排除。 | **条件付き中〜高**。`BENCHMARK-RULES.md` / `PMODE-PROBE.md` と同等の開始・終了時確認。ただし実行中の P-MODE 変化は終了時まで検知不可。 |
| **現行条件からの変更点** | 毎観測の `Get-PModeAdmission`（SHA-256×2 / DACL / タスク定義）と `Get-BootIdentity`×2 を起動時（`ready`）・終了時へ移動。通常権限時の既知の直接 WMI 試行を初回確認のみに限定（タスク経路は維持）。`transport.py` に発行/受信 QPC 記録を追加。 | `gpu-host` は native PDH（0.1–3 ms）+ boot のみとし、`pmode` を別 observer/タイマー経路（例: 起動前 + 定期 3–4 s + 終了後）に分離。`supervisor.py` / `adapters.py` / `connect.py` に独立 `pmode` 鮮度・停止条件を追加。 | `Read-PpGpuHost.ps1` の実行中 P-MODE タスク起動を外し、run 開始前・回復終了後の 2 点で保護タスク確認＋運用者立会い確認を実施。`adapters.py` / `supervisor.py` の毎観測 P-MODE 要件を変更。 |
| **P-MODE 変更時の検出と停止** | 毎 GPU 観測（約 1.4 s 周期）で即座に検知・停止ラッチ。 | 独立 P-MODE 経路の周期・鮮度窓内（例: 3–5 s）で検知・停止ラッチ。 | 実行中は検知不可。終了後確認で変化を検知した場合に run を HOLD/無効化（後続停止）。 |
| **GPU 予算の妥当性への影響** | なし。DXGI `Budget - CurrentUsage`、HIP `free`、WDDM Dedicated/Shared の 5 系統照合を完全維持。ただしタスク遅延が 1,000 ms を超えると GPU フレーム自体が拒否されるリスクが残存。 | **最小（最良）**。GPU 予算・PDH 観測がタスク起動ジッタから完全独立し、合成幅が ~340–580 ms（probe 本体のみ）で安定。 | なし。GPU 予算・PDH 観測は安定するが、実行中の電力/クロック状態変化のリアルタイム担保は弱まる。 |
| **TOCTOU・古い観測値・タスク異常時の扱い** | 起動時・終了時にタスク定義・DACL・保護ファイル SHA-256 を検証（実行中の改ざんは Administrators/SYSTEM 権限が必要）。毎観測で `CapturedAt` / `state.json` 更新時刻 / `Ready` & `0 instance` を厳格照合し、失敗・遅延・異常時は即 HOLD。 | 案 A と同様に起動時・終了時検証＋毎取得で `CapturedAt` / `state.json` / `Ready` & `0 instance` を照合。タスク異常・鮮度切れは独立 `pmode` ラッチで即停止。 | 開始前・終了後に完全監査を実施。タスク異常時は開始拒否または終了 HOLD。実行中の TOCTOU 窓は開始〜終了の全区間（数秒〜上限 60 s）に拡大。 |
| **メモリ異常・欠測・停止・回復条件の維持** | **100% 維持**（4 GiB 床、16 GiB 開始/回復、128 MiB GPU 回復、30 s 窓 3 点、元 handle / 複製 handle 停止、1 MiB 出力上限、64/128/707 MB メモリ上限）。 | **100% 維持**（同左に加え、回復 3 点完了後に P-MODE 終了確認を必須化）。 | RAM/GPU/イベント/handle 停止・回復条件は維持。P-MODE 欠測監視のみ開始・終了 2 点へ縮小。 |
| **既存 PASS の再利用可能範囲** | **最大**。R10A-R2 CPU 4 試験、R10B-R1 PDH/境界試験、R10B-R2 タスク 3 点・単発 GPU probe PASS をほぼそのまま再利用可能。 | **中〜大**。R10A-R2 CPU 試験、R10B-R1 PDH、R10B-R2 タスク 3 点・単発 probe は再利用可だが、`supervisor.py` / `connect.py` のオフライン回帰と B3-2 の再検証が必要。 | R10A-R2 CPU 試験、R10B-R1 PDH、R10B-R2 単発 probe は再利用可。`supervisor.py` 変更に伴うオフライン回帰が必要。 |
| **必要な変更ファイルと検証範囲** | **最小**: `PModeTaskObservation.ps1`、`Read-PpGpuHost.ps1`、`transport.py`（QPC 診断）、`connect.py`（タスク経路配線）。オフライン単体 + B3-2 再試験。 | **中**: 上記に加え `adapters.py`、`supervisor.py`、新規 P-MODE observer 接続・オフライン回帰 41 件＋新規テスト + B3-2。 | **小〜中**: `Read-PpGpuHost.ps1`、`adapters.py`、`connect.py`、`supervisor.py`（開始・終了確認モード）＋オフライン回帰 + B3-2。 |
| **明示的な運用者判断・承認が必要な項目** | ①通常権限での既知の直接 WMI 試行を毎観測から外し初回のみとすることの承認（`PMODE-PROBE.md` は直接失敗時タスク起動と記載）、②保護ファイル SHA-256 / DACL 照合を起動時・終了時に限定することの承認。安全閾値・鮮度条件の変更承認は**不要**。 | ①P-MODE と GPU メモリ観測の経路分離と P-MODE 独立鮮度（例: 4.5–5.0 s）の設計承認、②保護ファイル SHA-256 / DACL の起動時・終了時限定承認。 | ①PP-A0 監督の毎観測 P-MODE 要件を「運用者立会い・固定短時間（例: `small-2-valid`）」に限り開始・終了時確認へ変更する明示承認、②適用範囲の上限時間と無人計測への転用禁止の明文化。 |
| **Codex 実機作業の最小化（週次残量 9%）** | **最も小さい**。変更箇所が局所的で、B3-2 成立確認（1 run）→ `small-2-valid`（1 run）へ最短で到達可能。 | 中程度。`supervisor.py` 変更とオフライン回帰の再整備に Codex 枠を消費する。 | 実機負荷は最小だが、設計変更・承認整理とオフライン回帰が必要。 |

---

## 4. 推奨案と根拠

### 推奨：**案 A（不要処理除去による現行毎観測契約の維持）を第一候補とし、タスク本体ジッタで 1,000 ms 超過が再発した場合のフォールバックとして案 B を採用する**

#### 根拠

1. **安全条件を一切緩和せずに 368 ms（37%）の確定ボトルネックを除去できる**:
   - R10B-R2 の 995 ms のうち、`Get-BootIdentity`×2 + `Get-PModeAdmission`（182.3 + 69.0 = 251.3 ms）と初回直接 WMI error 5（117.4 ms）の計 **約 368.7 ms** は毎観測での再実行が不要な処理である。
   - これらを起動時（`ready` / admission）と終了時監査へ移し、定常観測を「COM タスク実行 + `CapturedAt`/`state.json` 照合 + `Ready`/0 インスタンス待ち + native PDH」に絞れば、R10B-R2 の実測値から **初回 ~620 ms、定常 ~460–470 ms** に収まる見込みであり、`GPU_SPAN = 1,000 ms` に対して約 400–500 ms の余裕を確保できる。
   - 同時に、`transport.py` の `unsolicited or delayed response` 発生時に `issued` / `received` / `now` の QPC を記録するよう最小修正すれば、万一再発しても 1,000 ms 応答期限か `WRITE_AGE = 250 ms` かを即座に特定できる。
2. **Codex 週次残量 9% の制約下で最も投資対効果が高い**:
   - `supervisor.py` と `adapters.py` を無変更のまま維持できるため、既存のオフライン回帰 41 件・R10A-R2 の CPU 4 試験・R10B-R1 の閾値境界試験をそのまま再利用でき、Codex の作業を「局所修正 → B3-2 成立 → `small-2-valid` 実機適格化」に集中させられる。
3. **案 A が実機ジッタで不成立だった場合の明確な撤退線（案 B）**:
   - 案 A で B3-2 再試験を行っても、`\Evox2\PModeProbe` の PowerShell 起動自体が負荷時に 700–1,000 ms 超へ振れる場合は、毎観測同期結合の構造的限界が実測で確定する。その場合のみ、無条件の閾値緩和（例: `GPU_SPAN` の安易な延長）は行わず、**案 B（P-MODE と GPU メモリ観測の独立有界経路への分離）** へ切り替えるのが安全工学上最も妥当である。
   - **案 C** は `BENCHMARK-RULES.md` / `PMODE-PROBE.md` の標準運用と整合するが、実行中の P-MODE 変化を終了時まで検知できないという明確な安全契約上の差があるため、運用者が明示的に「立会い短時間計測の例外」として承認しない限り、案 A / 案 B より優先しない。

---

## 5. 次工程開始前に必要な運用者判断事項

次工程へ進む前に、運用者による以下の明示判断が必要である。

1. **設計方針の選択**: 第一候補として **案 A**（毎観測 P-MODE 維持＋起動時/終了時への監査移動＋通常権限時の直接 WMI 初回限定）を採用するか、最初から **案 B**（経路分離）または **案 C**（立会い短時間の開始・終了時確認）を選ぶか。
2. **案 A 採用時の 2 点の個別承認**:
   - 保護済みファイル 2 本の SHA-256 照合、タスク定義・DACL 確認、および `Get-BootIdentity` の実行を「毎観測」から「起動時（`ready`）および終了時監査」へ移すこと（毎観測では `Ready`/0 インスタンス・`CapturedAt`・`state.json` 更新・`Performance` 照合を維持）。
   - 通常権限（`evox2-runner`）での直接 ACPI-WMI Method 2 試行を初回確認のみとし、定常観測では直接既設 `\Evox2\PModeProbe` COM 起動を行うこと（タスク本体・保護ファイル・ACL は一切変更しない）。
3. **既存 boot 制約の確認**: 次回起動時に boot（現 `72183`）が変わっている場合は、同 boot 限定の承認・GPU binding・イベントカーソルを無条件に流用せず、現 boot の preflight・GPU binding から再確認する。

---

## 6. 2026-12-08 R3A / R3B 実施後の到達点（HIP-5B-3-R11-SAVE 追記）

- **案 A の採用と B3-2 Windows 実機 PASS**: R3A で案 A の限定実装（オフライン 58/58 PASS）を行い、R3B（boot `72414`）で B3-2 連続 3 点（GPU 合成幅 590/516/459 ms、鮮度 604/527/462 ms、回復 2.968/5.943/8.983 s、QPC 違反 0 件）が Windows 実機 PASS となった。
- **案 B への移行判断**: 案 A で連続観測が成立したため、GPU 観測と P-MODE を分離する旧案 B への移行は現時点で不要。
- **R4 の HOLD**: ただし後続の R4（PP-A0 起動前確認）は制御 EOF 回復・SSH 切断・短命 worker 実効 DLL 採取の課題により総合 HOLD（PP-A0 起動 0 回）。詳細は [HIP-5B-3 累積記録 §10](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md#10-hip-5b-3b-r10b-r3ar4-および限定設計調査-4-件の累積成果2026-12-08-追記) を参照。

---

## 7. 2026-12-09〜12-10 R11D-2〜R2E 実施後の到達点（案 B 移行・R12-SAVE 追記）

- **案 A の構造的限界再現（R11D-2 / R11D-2-R1）**: 案 A の既存高速化処理を維持した状態で `\Evox2\PModeProbe` タスクの応答時間が `1,047.3044 ms`（R11D-2, GPU host 合成幅 `1,139 ms`）および `1,037.3035 ms`（R11D-2-R1, 合成幅 `1,125 ms`）へ延び、GPU の `1,000 ms` 条件に抵触して HOLD（native PDH は両方 `4 ms`、GPU なしでも再現）。
- **案 B への移行と正式承認契約（R11D-2-R2A〜R2E）**:
  - GPU 観測（周期 `1,400 ms`・応答期限/合成幅 `1,000 ms`）と P-MODE 独立単一フライト観測（周期 `1,400 ms`・応答期限/合成幅 `2,500 ms`）を分離し、双方鮮度 `4,500 ms`、`WRITE_AGE 250 ms`、起動時・終了時固定監査、初回新鮮 `Performance` 成立前の worker 起動禁止、観測元時刻からの鮮度判定（GPU 更新による P-MODE 鮮度延長禁止）を正式契約として承認・実装。
  - R2B で B3-2 実 GPU probe 3 起動（GPU 合成幅 `235/166/172 ms`, 回復 `2.516/5.043/7.569 s`）と案 B 込み実 SSH 切断 PASS。R2C/R2D/R2E で pin 検証中監視継続、再取得中 native RAM 処理、GPU probe JSON 整数 FILETIME 対応を順次解消し、R2E で初の PP-A0 実 GPU 演算 exit 0 まで到達（総合は回復中 WER により HOLD）。詳細は [R11〜R2E 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md) を参照。
