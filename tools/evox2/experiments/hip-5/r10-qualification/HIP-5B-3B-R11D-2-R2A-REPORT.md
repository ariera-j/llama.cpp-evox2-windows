# HIP-5B-3B-R11D-2-R2A：案Bによる P-MODE 独立観測の限定実装・オフライン検証報告

**オフライン判定：PASS（オフライン候補作成・検証完了。Windows 実機未検証・正式採用前の運用者承認待ち）**

今回は Antigravity（Gemini 4 Neon Medium）によるオフライン作業のみを実施した。EVO-X2 への SSH/SCP、Windows 実機操作、GPU probe・PP-A0 起動、EXE ビルド、C++ 変更、性能計測、GitHub push はすべて 0 回である。

---

## 1. 固定入力の照合結果

| 固定入力 | 期待値 | 実測・照合結果 |
|---|---|---|
| GitHub `main` (`rules-main`) HEAD | `a111fd7d32ad23ac30c894899e129a31c4744535` | 一致（作業ツリークリーン） |
| GitHub `main` Tree | `76b7231717e4db91ef59f39fce01cf3a322cc2ae` | 一致 |
| `HIP-5B-3B-R11D-2-R1-REVIEW-20261209.zip` | 137,725 B / SHA-256 `c19aa3e878a4411e92908af75b2096bf1e29cc44988d755801f3bc200997e49b` / 内部 52 件 | 外側 SHA-256・サイズ・CRC・`SHA256SUMS` 52 件すべて一致 |
| `HIP-5B-3B-R11D-1-R1-REVIEW-20261209.zip`（正本 `candidate-source/`） | 311,663 B / SHA-256 `350b2a9ac219835351cb3a300d3a5a239d3c809ebcc97bdccd4085b1ac58bd64` / 内部 218 件 | 外側 SHA-256・サイズ・CRC・`SHA256SUMS` 218 件すべて一致 |

既存基準文書（`AGENTS.md`, `AGENT-RULES.md`, `EVOX2-ENVIRONMENT.md`, `RUNBOOK.md`, `KNOWN-ISSUES.md`, `BENCHMARK-RULES.md`, `PMODE-PROBE.md`, `LIVE-ADAPTER-DESIGN.md`, `ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md`）を確認済み。

---

## 2. 案Bの具体的な観測契約

GPU メモリ観測経路と P-MODE 観測経路を完全に独立した有界経路へ分離した。

| 項目 | GPU 観測経路（既存維持） | P-MODE 独立観測経路（案B候補） |
|---|---|---|
| 実装プロセス | `Read-PpGpuHost.ps1`（native PDH）+ `gpu-probe`（DXGI/HIP） | `Read-PpPModeObserver.ps1`（既設 `\Evox2\PModeProbe` タスク） |
| 取得周期 | `1,400 ms` (`GPU_POLL_INTERVAL_MS`) | `1,400 ms` (`PMODE_POLL_INTERVAL_MS`)、単一フライト（重複起動禁止） |
| 応答期限／合成幅 | `gpu-host` 応答期限 `1,000 ms` / `GPU_SPAN = 1,000 ms`（不変） | `PMODE_RESPONSE_TIMEOUT_MS = 2,500 ms` / `PMODE_SPAN = 2,500 ms` |
| 受信キュー滞留上限 | `WRITE_AGE = 250 ms`（不変） | `WRITE_AGE = 250 ms`（不変） |
| 観測鮮度上限 | `GAPS["gpu"] = 4,500 ms`（不変） | `GAPS["pmode"] = 4,500 ms`（実取得時刻 `capture` 起点） |
| 起動前必須条件 | 起動時 boot 監査＋初回 `gpu-host <= 1,000 ms`＋GPU 予算・床 | 起動時固定監査（タスク定義・DACL・保護 2 ファイル SHA-256・初回直接 WMI error 5・boot）＋初回新鮮 `Performance` 成立まで worker 起動禁止 |
| 毎取得検証 | DXGI/WDDM/HIP binding、budget/free、Dedicated/Shared | `ScheduledTask` / Method 2 / `Elevated=True` / `Performance` / `RawValue=1` / `Open=Execute=Close=0` / `Ready`・`0 instance`・`last_result=0` / `state.json`・`CapturedAt` 厳密単調増加（100 ns 精度） / `boot` 一致 / `PModeTaskLimit` 上限 |
| 終了時監査 | `gpu-host` `shutdown`（boot 一致） | `pmode` `shutdown`（`Assert-PModeShutdownAudit`：タスク定義・DACL・保護 2 ファイル SHA-256・boot・idle 状態） |
| 運用者承認ゲート | 既存 binding / pin 承認 | `cfg["pmode_task_option_b_approved"] == True` を必須化（旧 `pmode_task_option_a_approved` のみでは起動拒否） |

### 最悪検出時間の算出

1. **実測約 1.05〜1.12 秒のタスク時間に対する応答期限設計**：
   - `PMODE_POLL_INTERVAL_MS = 1,400 ms`、`PMODE_RESPONSE_TIMEOUT_MS = 2,500 ms` により、前回取得 `capture_1`（`t = 0`）から次回要求（`t = 1,400 ms`）が期限直前（`2,500 ms`）で応答しても `1,400 + 2,500 = 3,900 ms < 4,500 ms` となり、`WRITE_AGE = 250 ms` およびループ周期（connector `10 ms` / R1 `25 ms`）を含めても定常時の誤検知を避けつつ 4,500 ms 鮮度内に収まる。
   - R11D-2 / R11D-2-R1 で実測された ~1.05–1.07 秒に対して約 1.4 秒の余裕を持つ。
2. **P-MODE 異常（Performance 以外への変化）の最悪検出時間**：
   - 定常時（タスク ~1.1 秒）：約 `1,400 + 1,100 + 35 ≈ 2,535 ms`。
   - 最悪値（タスク遅延または無応答を含む）：`GAPS["pmode"] (4,500 ms) + R1 監督ループ周期 (25 ms) = 4,525 ms`（`Gate.tick` が `now - last["pmode"] >= 4,500` で即座に停止ラッチ）。
3. **P-MODE タスクハング／応答期限超過の最悪検出時間**：
   - 要求発行から `PMODE_RESPONSE_TIMEOUT_MS (2,500 ms) + connector (10 ms) + R1 (25 ms) = 2,535 ms`（初回取得からは最大 `min(1,400 + 2,500, 4,500) + 35 = 3,935 ms`、上界 `4,525 ms`）。
4. **独立 P-MODE observer 消失・異常終了**：
   - connector の次回 `healthy()`（`10 ms`）で `monitor_stop` 送信 → R1 ラッチ（`+25 ms`）。connector 自体が停止しても R1 が `4,525 ms` 以内に独立停止。

---

## 3. 旧毎観測契約（案A）との差と残留リスク

- **変更点**：
  1. GPU フレーム（`kind="gpu"`）から `pmode` を分離し、`gpu` 観測の更新によって P-MODE 鮮度を延長しない構造にした。同一の P-MODE 観測期間（`< 4,500 ms`）内に複数の GPU 観測（`1,400 ms` 周期、`< 1,000 ms` 合成幅）が含まれ得るが、同一 P-MODE 結果を新規取得として偽装しない。
  2. P-MODE 専用の常駐 observer プロセス（`Read-PpPModeObserver.ps1`、`owned=True`）を 1 本追加し、GPU 側の `1,000 ms` 上限を P-MODE タスク応答期限へ機械適用しない。
  3. 起動時・終了時固定監査と `PModeTaskLimit` 管理を `gpu-host` から `pmode` observer へ移管し、`gpu-host` は native PDH と boot 監査のみを担当する。
- **残留リスク**：
  1. P-MODE サンプリング間隔内（定常 ~1.4–2.5 秒、最悪 4.5 秒）に `Performance` 以外へ一時変化して復帰する短時間逸脱は検知できない（サンプリング方式固有の制約）。
  2. タスク定義・DACL・保護ファイル 2 本の SHA-256 照合は起動時と終了時の固定監査であり、実行中の一時改ざん→復元は検知できない（案A と同一の残留リスク。管理者権限が必要）。
  3. `Read-PpPModeObserver.ps1` 追加により PowerShell 子プロセスが 1 本増える（既存の `MemoryLimit`・`StreamLimit`・`OwnedProcess` 監視・handle 解放検査の対象に接続済み）。Windows 実機での起動時間・メモリピークは未計測。

---

## 4. 変更ファイル一覧（R11D-1-R1 `candidate-source/` 基準）

| 種別 | パス | 変更概要 |
|---|---|---|
| 新規 | `live/Read-PpPModeObserver.ps1` | 独立 P-MODE observer（UTF-8 BOM、`$input` 不使用）。`ready`（固定監査＋初回直接 WMI error 5）、`sample`（有界 `PModeTaskLimit` / `TaskTimeoutMs`）、`shutdown`（終了時固定監査）。 |
| 変更 | `live/PModeTaskObservation.ps1` | `Read-PModeTaskObservation` に `-TaskTimeoutMs`（既定 `2500`、範囲 `500..7500`）を追加（UTF-8 BOM 維持）。 |
| 変更 | `live/Read-PpGpuHost.ps1` | P-MODE タスク呼出しと COM 依存を除去し、native PDH（`PpGpuPdh.cs`）と起動時・終了時 boot 監査のみに限定（UTF-8 BOM 維持）。 |
| 変更 | `live/adapters.py` | `GPU_SPAN = 1000` 維持、`gpu()` から `pmode` 結合を除去。`PMODE_SPAN = 2500`、`iso_ticks_100ns()`、`pmode()` 検証器（100 ns 精度の `state_after`/`CapturedAt` 単調増加・boot・Method 2・Ready/0 instance/result 0）を追加。 |
| 変更 | `r1/supervisor.py` | `GAPS["pmode"] = 4500` 追加、`GPU_BINDING`/`PMODE_BINDING` 分離。`Gate.sample("pmode")`・`admit()`・`recovery()`・`close_recovery()` で独立鮮度・不可逆停止ラッチ・回復対応を強制。 |
| 変更 | `live/connect.py` | `pmode` 独立 observer の起動・admission・並列非同期ポーリング・`verify_finish()`・`tail_after` 後の新鮮 P-MODE 要求・`gpu-host`/`pmode` 両終了時固定監査・`pmode_task_option_b_approved` ゲートを追加。 |
| 変更 | `diagnostic/host-ready.py` | 案B の `gpu-host` と `pmode` 両 observer の `ready`/`shutdown` 監査診断へ更新。 |
| 変更 | `diagnostic/host-task.py` | GPU なし独立観測診断へ更新（`gpu-host <= 1,000 ms` と `pmode <= 2,500 ms` を同時実行して 3 点確認）。 |
| 変更 | `diagnostic/single-probe.py` | B3-2 診断を案B 独立 `gpu-host`＋`pmode` 経路へ更新（回復 3 点中の P-MODE 鮮度、回復後の新鮮 P-MODE、両終了監査）。 |

`live/transport.py`、`r1/run_pp.py`、`live/external_lease.py`、`live/ssh_control_driver.py`、`live/Invoke-PpConnection.ps1`、`r1/events.py`、`r1/run_limits.py`、`live/PpGpuPdh.cs`、`live/Observe-PpPresence.ps1`、`standard/*`、および固定後継 EXE（R11C）は **無変更**。

---

## 5. 異常停止・回復・終了監査と既存 R11D-1-R1 成果の保全

- **不可逆停止ラッチ**：P-MODE が `Performance` 以外・期限超過（`2,500 ms`）・鮮度切れ（`4,500 ms`）・observer 異常終了・boot 不一致のいずれかを検知した場合、`Gate.latch()` により `stop_tick` が不可逆設定され、後日の `Performance` 取得成功で PASS に戻ることはない。
- **回復観測点と P-MODE 証跡の対応**：`GAPS` に `"pmode"` が含まれるため、元 30 秒窓内の回復 3 点（`2,500 ms` 間隔）のそれぞれで、直前の回復点より新しい新鮮な `ram` / `gpu` / `events` / `pmode` の全 4 系統が必要。さらに `Connection.next_action` が第 3 回復点（`tail_after`）より後に取得された新鮮な `gpu`・`events`・`pmode` と、その後の `presence` を確認してから `finish` を送信する。
- **終了時固定監査**：`WindowsSources.close()` が `gpu-host` と `pmode` の双方で `shutdown` 固定監査を要求し、`run_connection()` は双方の `shutdown_audit_ok is True` が成立しない限り確定公開せず HOLD・両 lock 保全とする。
- **既存 R11D-1-R1 成果の保全**：R11C 固定 EXE、C++ 内部 DLL census、`PinnedFileGuard`、外側制御 lease、実 SSH challenge/ACK、独立 connector 起動、終端候補公開と `terminal-confirmation.json`、確定前の両 lock 保全、`recover` 統一解釈、元 handle / 複製 handle 停止、メモリ・出力上限、RAM/commit/GPU 安全床、GPU 予算、30 秒回復窓・128 MiB 条件はすべて無変更で維持。

---

## 6. オフライン検証結果

| 試験スイート | 結果 | 詳細・旧 fixture との差 |
|---|---|---|
| 新規案B試験 `tests/test_r11d_2_r2a_plan_b.py` | **16 / 16 PASS** | 実 `adapters`, `supervisor`, `connect`, `transport`, `run_pp` および実サブプロセス `Child` パイプを使用。独立正常観測、P-MODE 1,100 ms 遅延中の GPU `< 1,000 ms` 成立、遅延中の GPU/RAM 安全床違反停止、P-MODE 2,500 ms 期限超過・4,500 ms 鮮度切れ停止、非 Performance 不可逆ラッチ、初回 P-MODE 未取得時の起動拒否、古い `state.json`/重複/遅着/別 boot 拒否、4,499 vs 4,500 ms 境界、独立 observer 消失、重複起動拒否、回復中欠測/異常、終了監査失敗＋両 lock 保全、外側 SSH 切断独立停止・回復、両 lock 解放/保全、内部 DLL census 欠落 HOLD、Option B 承認ゲート・PS1 BOM/`$input` 静的契約をすべて検証。 |
| R11D-1-R1 終端 22 件 `test_r11c_r1_terminal_and_lease.py` | **21 / 22 PASS**（旧 fixture 差 1 件） | `test_01..19`, `test_21..22` は無変更で全 PASS。`test_20` のみ旧毎観測 P-MODE fixture（独立 `pmode` フレーム未送信）のため `Gate.admit` で `preflight monitoring stale` となり想定どおり拒否（案B 版の同等試験を `test_13` で PASS 確認済み）。 |
| R11D-1-R1 追加 12 件 `test_terminal_publication.py` | **12 / 12 PASS** | 無変更で全 12 件 PASS。 |
| 内部 DLL census `test_internal_census.py` | **41 / 43 PASS**（旧 fixture 差 2 件） | 既存既知差 1 件（R11A 旧 `outcome.json` 形式）に加え、`extra:internal_poll_skips_and_forbids_modules_observer` が旧 mock `active` 辞書に `"pmode"` を持たないため `KeyError: 'pmode'`。 |
| 旧回復試験 `test_recovery.py` | **旧 fixture 差を確認** | 旧毎観測 P-MODE fixture（独立 `pmode` 未送信）のため `Gate.admit` で `preflight monitoring stale` により起動拒否。 |
| 構文・規約静的検査 | **PASS** | `candidate-source/` 内 Python 14 ファイル全 `py_compile` PASS、PowerShell 10 ファイル全 UTF-8 BOM あり・`$input` 不使用を確認。 |

---

## 7. Windows 実機未検証事項

オフライン検証では以下を代替できない。
1. Windows PowerShell 5.1 での新規 `Read-PpPModeObserver.ps1` および更新 `Read-PpGpuHost.ps1` / `PModeTaskObservation.ps1` の AST 構文検証と実動作。
2. 実機 Windows 26300.10248 上での `gpu-host`（PDH のみ）と `pmode`（既設 `\Evox2\PModeProbe` COM タスク）の並行実測時間・メモリピーク（Private/WS/handles）・handle 解放。
3. 現 boot の実値（直近確認：OS 26300.10248、boot 73110、FILETIME `134412887985000000`、LUID `luid_0x00000000_0x0000d704`、System 73308、Application 48169）は実機再確認まで現在値と断定しない。
4. 独立 `pmode` observer 追加状態での無害 worker 実 SSH 切断停止・回復・終了監査の最終確認。
5. 現 boot の B3-2（DXGI LOCAL 予算、HIP free、probe 実効 DLL、GPU 回復 3 点）および `small-2-valid` 単発。

---

## 8. 正式採用前に必要な運用者承認

実機配置・試験の前に、運用者による以下の明示承認が必要である。
1. **案B 観測契約の変更承認**：GPU 観測（`1,000 ms` 合成幅・`4,500 ms` 鮮度維持）と P-MODE 観測（独立 observer、`1,400 ms` 周期、`2,500 ms` 応答期限、`4,500 ms` 独立鮮度、最悪検出時間 `4,525 ms`）の経路分離。
2. **起動時・終了時固定監査の維持承認**：保護ファイル 2 本の SHA-256・タスク定義・DACL 照合を起動時／終了時固定監査とし、初回直接 WMI error 5 確認後に定常は `ScheduledTaskOnly` とすること（案A で承認済みの運用を独立 `pmode` observer へ継承）。
3. **後続実機試験の段階承認**：GPU なし独立観測診断 → 必要範囲の無害 worker 停止・回復確認 → B3-2 限定観測 → `small-2-valid` 単発（HIP-5C-1 は総合 PASS 後の別承認）。

---

## 9. 後続の最小実機試験手順

詳細は同梱の `handover/R11D-2-R2A-WINDOWS-HANDOVER.md` を参照。
1. 案B 正式観測契約に対する運用者承認を取得する。
2. 新規隔離 stage（例：`C:\llama-build\automation\d53r11d2r2a\candidate-source`）へ修正版を配置し、SHA-256 照合・Windows PowerShell 5.1 BOM/AST 検査・Windows Python 構文検査を実施する（既存 `d53r11d1r1` や固定 EXE `d53r11c\runtime\evox2-pp-a0.exe` は変更・再ビルドしない）。
3. GPU なしの独立観測診断（`diagnostic/host-ready.py` および `diagnostic/host-task.py <luid> <boot_filetime> <boot_record>`）で、`gpu-host <= 1,000 ms` と `pmode <= 2,500 ms` の 3 点連続 PASS・両終了監査・残留 0 を確認する。
4. 独立 `pmode` observer を含む構成で、無害 worker を用いた停止・回復（実 SSH 切断時の独立停止・回復 3 点・終了監査・両 lock 保全）を必要範囲で確認する。
5. 現 boot の B3-2 限定観測（`diagnostic/single-probe.py --repeat <luid> <boot_filetime> <boot_record>`）を実施する。
6. B3-2 通過後、正式 `capsule`/`config`（`pmode_task_option_b_approved: true`、新 pin 反映）を作成し、`small-2-valid` 単発を実施する。
7. 適格化総合 PASS と別途承認の後に HIP-5C-1 へ進む。
