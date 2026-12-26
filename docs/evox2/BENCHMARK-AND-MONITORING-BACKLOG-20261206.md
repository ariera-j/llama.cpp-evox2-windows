# 計測・監視・実機運用改善 BACKLOG（2026-12-06）

本書は、HIP-I3 以降の `FAILURE-REGISTER`・`HANDOFF`・`AI-AGENT-EVALUATION`・`KNOWN-ISSUES`・`HIP-4` 原記録を横断し、後回しにした計測・監視・運用・搬送・ビルド・再現性の課題を棚卸しした BACKLOG である。  
**本工程では整理・記録のみを行い、BACKLOG 項目の新規実装や既存ツールの機能修正は行わない。**

- **状態定義**:
  - `OPEN`: 未対応
  - `PARTIALLY_RESOLVED`: 共通ツールまたは設計の一部のみ対応済み、制約あり
  - `LOCAL_FIX_ONLY`: 個別実験ランチャー／一時スクリプトのみで回避・対応済み（**共通ツール未反映**）
  - `RESOLVED`: 共通ツール・正本で解消かつ検証済み
  - `NOT_VERIFIED`: 方針・候補のみ記録、実機検証未了
- **優先度定義**:
  - `P0`: 安全性・停止・回復に直結
  - `P1`: 計測の正当性・長時間計測・再現性に直結
  - `P2`: 承認頻度・開発効率・文書保守
- **根拠文書の所在注記（未収録原報告書の扱い）**:
  - 本表の「根拠文書・原記録」欄に記載される `HIP-4B-4B-REPORT.md`、`HIP-4B-4D-REPORT.md`、`HIP-4C-3-R1-REPORT.md`、`HIP-4C-4-REPORT.md`、`HIP-4C-4-R2-REPORT.md`、`EVENT-GATE-REVISION.md` および個別工程の `FAILURE-REGISTER.md` は **GitHub `main` 未収録の外部アーカイブ／実機保管原記録** です。公開リポジトリ上の代替正本は [ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)、[RunId/アーカイブ一覧 (`ARCHIVE-INVENTORY.tsv`)](../../tools/evox2/experiments/hip-4/results/ARCHIVE-INVENTORY.tsv)、[SOURCE-MANIFEST.tsv](../../tools/evox2/experiments/hip-4/SOURCE-MANIFEST.tsv)、および [HIP-I3-B1-2 検証記録](B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md) を参照してください。
  - `BL-EVT-09` 補足（2026-12-06 運用者報告）: 朝の起動時に Windows Update 手動確認・Defender データ更新 1 件を手動適用して経過観察中（時刻・KB・バージョン未取得、長時間結果・影響未確認のため状態は **`NOT_VERIFIED`** を維持。詳細は [RUNBOOK.md](automation/RUNBOOK.md#事前手動更新確認の運用候補bl-evt-09--not_verified) 参照）。

---

## 0. 件数サマリ（全 42 件）

| 分類 | 件数 | P0 | P1 | P2 | OPEN | PARTIALLY_RESOLVED | LOCAL_FIX_ONLY | RESOLVED | NOT_VERIFIED |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **6.1 安全性・メモリ (`MEM`)** | 6 | 3 | 3 | 0 | 3 | 2 | 1 | 0 | 0 |
| **6.2 Windows イベント判定 (`EVT`)** | 9 | 1 | 7 | 1 | 2 | 2 | 4 | 0 | 1 |
| **6.3 時計・GPU 計器 (`CLK`)** | 7 | 0 | 7 | 0 | 3 | 3 | 1 | 0 | 0 |
| **6.4 プロセス・再開・障害復旧 (`OPS`)** | 7 | 2 | 5 | 0 | 1 | 4 | 1 | 0 | 1 |
| **6.5 PowerShell・搬送・ビルド (`PSB`)** | 8 | 0 | 4 | 4 | 1 | 2 | 5 | 0 | 0 |
| **6.6 エージェント運用・再現性 (`AGT`)** | 5 | 0 | 2 | 3 | 3 | 2 | 0 | 0 | 0 |
| **合計** | **42** | **6** | **28** | **8** | **13** | **15** | **12** | **0** | **2** |

---

## 1. 安全性・メモリ（`MEM`）

| 課題ID | 問題概要 | 発生工程 / RunId | 根拠文書・原記録 | 既に行った個別対応 | 状態 | 共通ツール反映 | 残存リスク | 改善候補 | 優先度 | 受入基準 | 依存 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `BL-MEM-01` | 計測実行中の空き物理 RAM 4 GiB 床による自動強制停止が未実装 | `B1-2E-E` (`560001919e54`) | `B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md` §4 | 事後分析・UMA96GB 旧 IQ3 無人再計測停止。PP-A0 の床ラッチは合成検証済み（§7） | `LOCAL_FIX_ONLY` | 未反映（`Monitor-Evox2RamDetail.ps1` / Matrix に停止機能なし） | ロード中の空き RAM 枯渇・OS フリーズ | 250ms/100ms RAM 監視による連続 N サンプル `< 4 GiB` 時の安全停止・`post` 監査連携 | `P0` | fault-injection テストで `< 4 GiB` 検知後に安全停止・PID 解放・ログ保全を確認 | — |
| `BL-MEM-02` | 旧 IQ3 `UMA96GB / --load-mode none` ロード中に空き RAM `4.36 MiB`（`< 4 GiB` 79 サンプル）へ低下 | `B1-2E-E` (`560001919e54`) | `B12651-...-20261205.md` §4 (`ram-detail.csv`) | `UMA96GB/--load-mode none` での旧 IQ3 無人再計測を禁止 | `OPEN` | 未反映 | 同一条件の再実行で OOM / 応答不能 | 事前 `CPU model buffer` + `AvailRAM` 安全マージン検査、必要時 `mmap` / `UMA64GB` 強制 | `P0` | 事前検査で安全床逸脱見込みを拒否できること | `BL-MEM-01` |
| `BL-MEM-03` | 同期 GPU 割当（例: `hipMalloc` 92.95 GB arena）中に監督監視による途中停止が間に合わない可能性 | `B1-2E-B2` (`19a0a5b28bab...`) | `B12651-...-20261205.md` §2.2 | `load-only` 限定契約で事前 Commit/RAM 確認を実施 | `OPEN` | 未反映 | 単発大口割当の途中で OS Commit 枯渇 | 事前 commit 余裕 (`>= 100 GiB` 等) の共通ゲート化と段階割当設計検討 | `P0` | precheck で必要 commit/VRAM 余裕不足を事前拒否し、単発割当の安全性境界を文書化 | `BL-MEM-04` |
| `BL-MEM-04` | GPU 割当に伴う物理 RAM 増分・runtime 内部増分の上界が未確定（厳密 `model` 契約 `exit 3 / HOLD` 維持） | `B1-2E-A` / `B1-2E-B2` | `B12651-...-20261205.md` §1, §2.2 | `model-experiment` で `UINT64_MAX`/`null` 上界を暫定許可 | `PARTIALLY_RESOLVED` | 未反映（C3 監督の厳密 `model` は未解除） | 安全余裕の過大/過小評価 | 実測データ（arena + compute + host buffer）に基づく上界モデルの策定と C3 契約更新 | `P1` | `model` プロファイル（`exit 3` 解除）のオフライン/実機検証 PASS | — |
| `BL-MEM-05` | HIP / DXGI / WDDM / ADLX / OS メモリ値の意味と計数重複（UMA での課金差）の統一解釈が未整備 | `B1-2C` / `B1-2D-B` / `B1-2E-B2` | `BENCHMARK-RULES.md` §6, `KNOWN-ISSUES.md` | 個別報告で各 API 出所を併記し単純合算を禁止 | `PARTIALLY_RESOLVED` | 部分対応（列分離のみ、共通集約解釈なし） | Dedicated/Shared/Commit/VRAM の誤読 | 共通メトリクス定義表とサマリ生成時の二重計上防止検査 | `P1` | `summary.csv` / `result.json` 各列の取得元と重複注意がツール出力・文書で一致 | — |
| `BL-MEM-06` | `ram-detail` と通常監視・外部監督（`recovery_status()`）の終了後メモリ回復判定基準が未統一 | `B1-2E-B2` (`+589.0 MiB`) / `4C-4-R2` (`WithinTolerance`) | `B12651-...-20261205.md` §2.2, `HIP-4C-4-R2` | 独立リプレイと Matrix の双方を併記 | `OPEN` | 未反映（`128 MiB` 固定閾値と `WithinTolerance` が並存） | 同一実行で片方が PASS・他方が HOLD になる齟齬 | 回復待機窓・ページキャッシュ/共有メモリ考慮を含む共通回復判定仕様の統一 | `P1` | 共通回復モジュールが Matrix / 監督双方で同一判定を返すこと | `BL-MEM-05` |

---

## 2. Windows イベント判定（`EVT`）

| 課題ID | 問題概要 | 発生工程 / RunId | 根拠文書・原記録 | 既に行った個別対応 | 状態 | 共通ツール反映 | 残存リスク | 改善候補 | 優先度 | 受入基準 | 依存 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `BL-EVT-01` | 安全性判定（重大異常・障害）と性能外乱判定（バックグラウンド更新等）が単一 HOLD に混在 | `HIP-4C-4-R1` (`64k-on`) / `4C-4-R2` | `HIP-4C-4-R2-REPORT.md`, `EVENT-GATE-REVISION.md` | `hip4c4_r2_phase_b.py` で `sys_perf_disturbance` を分離 | `LOCAL_FIX_ONLY` | **未反映**（共通 `Evox2` 監視に未統合） | 性能外乱がある run を清浄 PASS と誤認、または安全停止と混同 | 共通イベント判定に `safety_hold` / `perf_disturbance` / `allowed_info` の 3 層分類を導入 | `P1` | 3 層分類の単体・replay テストが共通モジュールで PASS | — |
| `BL-EVT-02` | `Microsoft-Windows-Security-SPP` `Id=16384/16394` の日本語・英語・`re-start` 表記差による不要 HOLD | `HIP-4C-3` (Run 2) / `4C-4` (`32k-off`) | `HIP-4C-3-R1` / `HIP-4C-4-R1` `EVENT-GATE-REVISION.md` | `hip4c3_r1` / `hip4c4_r1` / `r2` ランチャーで EN/JA regex 追加 | `LOCAL_FIX_ONLY` | **未反映** | 標準 Matrix 経路での定期 SPP イベントによる中断再発 | `Level=4`・`RulesEngine` / `Offline downlevel migration` の厳密一致ルールを共通モジュール化 | `P1` | EN/JA/`re-start` 正常系と異常 `Level`/文言否定テストが共通 PS5.1 テストで PASS | `BL-EVT-01` |
| `BL-EVT-03` | `Application / SecurityCenter / Id=15` (`SECURITY_PRODUCT_STATE_ON`) による不要 HOLD | `HIP-4C-4-R1` (`64k-on`, `RecordId 46838`) | `HIP-4C-4-R1` `FAILURE-REGISTER.md`, `4C-4-R2` | `hip4c4_r2_phase_b.py` で `Level=4` かつ `STATE_ON` 完全一致のみ許可 | `LOCAL_FIX_ONLY` | **未反映** | `STATE_OFF` 等の異常を見逃すリスク（文言緩和時） | 厳密完全一致ルールのみを共通 allowlist へ移植 | `P1` | `STATE_ON` 許可・`STATE_OFF`/`Level!=4` 拒否テスト通過 | `BL-EVT-01` |
| `BL-EVT-04` | Windows Update / Defender 更新の開始・終了・成功の厳密な関連付け不足（R2 実装が同一窓内 `Id=19` を根拠に一般的な `44`/`43` も許容し得る問題） | `HIP-4C-4-R1` (`64k-on`, `71868-71870`) / `4C-4-R2` | `HIP-4C-4-R2` `test_phase_b_r2_event_gate.ps1` | R2 で `Id=19` (`KB2267602`) 共存時のみ `44`（汎用開始文言）・`43` を `sys_perf_disturbance` 分離 | `LOCAL_FIX_ONLY` | **未反映** | 同一観測窓に無関係な OS 更新の `44`/`43` が混入した場合に誤分類するリスク | 時系列順序（`44 -> 43 -> 19`）・同一パッケージ/バージョン相関・非 Defender 更新除外の厳密化 | `P1` | 混合更新（Defender + 別 KB `44/43`）を正しく `sys_disallowed` へ弾くテストの PASS | `BL-EVT-01` |
| `BL-EVT-05` | `Microsoft-Windows-DistributedCOM` `Id=10016` (`Level=3` 警告) の gap / 事前警告扱いの共通基準が未確定 | `HIP-4C-4-R2` precheck (`RecordId 71871-71874`) | `HIP-4C-4-R2` `FAILURE-REGISTER.md` (`R2-F3`) | R2 precheck gap 監査のみ例外扱い（run 中ゲートは厳格維持） | `OPEN` | 未反映 | 無関係な過去 DCOM 10016 警告で実行前停止する不安定性 | gap 監査と run 中ゲートの分離仕様、CLSID/APPID 別または gap 専用警告扱いの基準策定 | `P2` | precheck と post-run で DCOM 10016 の扱いが明文化されテスト可能になること | — |
| `BL-EVT-06` | イベント原記録・カーソル・gap 監査・集計報告の整合性チェック不足（`64k-on` の `sys_diff=3` 見落とし事例） | `HIP-4C-4-R1` (`64k-on`) | `HIP-4C-4-R2` 依頼文・`HIP-4C-4-R2-REPORT.md` §2 | R2 報告書にて `sys_diff=3` を訂正記録 | `OPEN` | 未反映（JSON 集計と人間要約の突合検査なし） | マニフェスト原JSONと報告サマリの件数齟齬 | `len(sys_diff)` / `len(app_diff)` の自動アサーションとレポート自動生成/検証スクリプト化 | `P1` | マニフェストから生成した要約値と報告文の自動突合チェックが 0 不一致 | — |
| `BL-EVT-07` | `Windows Error Reporting (WER) Id=1001` による過去ダンプ再処理イベントの帰属判定 | `HIP-4C-3` / `HIP-I3` 調査経緯 | `KNOWN-ISSUES.md` / 運用知見 | 個別確認時にダンプ時刻・対象 EXE を照合して切り分け | `PARTIALLY_RESOLVED` | 未反映 | 過去クラッシュの再処理で現行計測が誤 HOLD する | WER 1001 本文のタイムスタンプ・対象モジュール名・P1/P2 ダンプ識別による帰属判定支援 | `P1` | 過去ダンプ再処理と実行中新規クラッシュを区別する単体テスト PASS | `BL-EVT-01` |
| `BL-EVT-08` | 正常な OS 情報イベントによる不要停止の総点検（サービス停止ではなく判定ツール改善が基本方針） | `HIP-4C-3` / `4C-4` 全般 | 運用者方針（Defender / Windows Update 停止不可） | 逐次 allowlist 追加で対処 | `PARTIALLY_RESOLVED` | 未反映 | 新規定常イベント出現のたびにランチャー停止 | OS サービスは無効化せず、運用前手動更新確認（`BL-EVT-09`）＋判定ツール側のホワイトリスト体系化 | `P1` | 判定ツール改善＋運用手順のみで定常情報イベント誤停止率を低減 | `BL-EVT-01` |
| `BL-EVT-09` | 計測セッション開始時（OS 起動後）に手動で Windows Update / Defender 更新確認を行う運用案の標準化 | `HIP-4C-4-R1` (`KB2267602` 自動更新競合) | 運用者方針 | 未実施（今回設定変更・実装禁止） | `NOT_VERIFIED` | 未反映（運用手順案のみ） | 長時間計測中の自動 Defender 更新による性能外乱 | RUNBOOK への事前手動更新チェック手順追記（※Windows 設定自体は変更しない） | `P0` | 手順化後、64k 計測中の自動更新発生が抑止されることを運用確認 | — |

---

## 3. 時計・GPU 計器（`CLK`）

| 課題ID | 問題概要 | 発生工程 / RunId | 根拠文書・原記録 | 既に行った個別対応 | 状態 | 共通ツール反映 | 残存リスク | 改善候補 | 優先度 | 受入基準 | 依存 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `BL-CLK-01` | UTC 壁時計と `GetTickCount64` の乖離および時刻同期・補正イベント（`Kernel-General` / `Time-Service`）の根拠確認 | `R4-R4` / `B1-2E-B2` | `B12651-ROCMFP4-HIP-I3-C3-VALIDATION-20261204.md` | `R4-R4` 監査器で時刻補正対応（118 テスト） | `PARTIALLY_RESOLVED` | `audit` 側のみ対応、計測ラッパー側未統一 | 時刻補正発生時の区間時間誤差 | NTP/時刻補正イベントを監査証跡に自動記録し壁時計差分計算の異常フラグを付与 | `P1` | 時刻同期発生時の監査 replay が誤判定せず警告記録すること | — |
| `BL-CLK-02` | ADLX tick ドメインの `66/68 ms` 契約不整合（`B-5` で `+2/-1` 行限定修正済み） | `R4A-5` / `B-5` | `B12651-...-C3-VALIDATION-20261204.md` | `B-5` で `hip_i3_live_adapter.py` を 68 ms へ限定修正 | `PARTIALLY_RESOLVED` | `hip-i3` 実験側で修正、汎用 ADLX 契約へ未展開 | 別条件下での数 ms 境界ズレ | ADLX/QPC/Wall 時計の契約を無条件緩和せず、ドメイン変換仕様を明文化・共通化 | `P1` | 時計契約テストが境界値を含め全 PASS | — |
| `BL-CLK-03` | ADLX timestamp が `received_ms` より `+35 ms` 先となり `B1-2E-B2` postflight 111.5 秒後に `1 ms` 超過 HOLD | `B1-2E-B2` (`19a0a5b28bab...`, row 82) | `B12651-...-20261205.md` §2.2 | 事実記録・`FAIL/HOLD` 維持（単純緩和は不採用） | `OPEN` | 未反映 | 1 ms 揺らぎや不要長 postflight での誤 HOLD | 不要な postflight 窓の整理と時計ジッタの統計的診断記録（単純緩和は禁止） | `P1` | postflight 境界と時計ジッタの仕様決定および replay 検証 PASS | `BL-CLK-02` |
| `BL-CLK-04` | `hipEventElapsedTime` が `hipSuccess` のまま負値を返す現象（WDDM/TheRock 10.0.0 極短区間） | `HIP-4B-4B` / `4B-4C` / `4B-4D` | `HIP-4B-4B-REPORT.md`, `HIP-4B-4D-REPORT.md` | `HIP-4B-4C` v2 で生 float32 保存・負値保全・`PARTIAL` 判定実装 | `LOCAL_FIX_ONLY` | **実験 `diagnostics/v2` のみ** | 他カーネル診断で負値を 0 丸め・誤集計する危険 | GPU イベント計器の共通規約として生値保存＋負値時の `PARTIAL` 扱いを標準化 | `P1` | 負値/NaN/Inf 注入テスト（`check_analysis.py`）が共通基準として維持されること | — |
| `BL-CLK-05` | 診断計器 ON（48 event/op）による約 `+15%`（`+14.92%`〜`+15.58%`）の性能擾乱 | `HIP-4B-4B` / `4B-4D` | `HIP-4B-4D-REPORT.md` §1 | 計器 ON 結果を近似・順位専用と位置づけ、OFF 比較と厳密分離 | `PARTIALLY_RESOLVED` | 運用ルールで分離（自動警告なし） | 診断ビルド結果を通常速度と誤比較 | RGP 併用や粗粒度イベント（必要な区間のみ）の選択と、ログ/JSON への `diagnostics_overhead_warning` 明記 | `P1` | 診断出力 JSON に非計測性能比較禁止フラグが自動付与されること | — |
| `BL-CLK-06` | ADLX 2 秒サンプリング間隔では短時間演算中（数秒未満）の GPU クロック・電力を捕捉できない | `HIP-4C-4` Phase A / `BENCHMARK-RULES.md` | `HIP-4C-4-REPORT.md`, `64k-off` `AdlxPowerClass=InsufficientSamples` | `BENCHMARK-RULES.md` で注記 | `OPEN` | 未反映 | 短時間 run の P-MODE 電力整合確認やクロック確認の欠落 | 短時間計測時用の高頻度 ADLX モード（例: 200-500 ms）または開始/終了 P-MODE WMI への明示的依存分離 | `P1` | 短時間 run でもクロック取得可否または `InsufficientSamples` の扱いが明確化されること | — |
| `BL-CLK-07` | RAM (`250 ms`) / PDH (`Get-Counter`) / ADLX (`2000 ms`) の時計軸・鮮度・欠測（ゼロ埋め疑い）の統合仕様不足 | `B1-2E-D/E` / `4C-4-R2` (`ResourceMonitorStatus=Partial`) | `BENCHMARK-RULES.md` §5, `summary.csv` | `GetPerformanceInfo` 併用・状態列追加・`Partial` 表示 | `OPEN` | 部分対応（原因列・欠測自動監査が未統一） | `Partial` のまま見落とされる監視欠損 | `Partial` 発生時の必須ログ出力と時刻軸アライメント仕様の整備 | `P1` | 欠測・鮮度切れを実測 0 と混同しない自動検査が PASS | `BL-CLK-01` |

---

## 4. プロセス・再開・障害復旧（`OPS`）

| 課題ID | 問題概要 | 発生工程 / RunId | 根拠文書・原記録 | 既に行った個別対応 | 状態 | 共通ツール反映 | 残存リスク | 改善候補 | 優先度 | 受入基準 | 依存 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `BL-OPS-01` | SSH 付随 `conhost.exe` の厳密識別・PID 再利用・Creation FILETIME・取得不能プロセスの扱い | `HIP-I3` / `B1-2D` | `B12651-...-C3-VALIDATION-20261204.md` | 個別監査で対象プロセス名限定列挙 | `PARTIALLY_RESOLVED` | 一部スクリプトのみ FILETIME 照合 | 監視誤停止や無関係 `conhost` 残留誤認 | PID + StartTimeUtc(FILETIME) + PPID による厳密プロセス同定を共通関数化 | `P1` | PID 再利用模擬テストで誤同定 0 件 | — |
| `BL-OPS-02` | CIM (`Get-CimInstance`) 権限不足・タイムアウト（`HRESULT 0x40004`）への非 CIM 代替の完全化 | `4C-4-R2` (`summary.csv` `OsBootCimStatus`) | `4C-4-R2` `summary.csv` | `Kernel-General/12.StartTime` へのフォールバック実装済み | `PARTIALLY_RESOLVED` | Matrix でフォールバック稼働中 | CIM タイムアウトによる待機遅延 | CIM 非依存の Win32 API / EventLog 直読を既定経路化 | `P1` | CIM 障害時も遅延なく `OsUptime` 取得が完了すること | — |
| `BL-OPS-03` | named event・監視プロセス残留の確認とクリーンアップ標準化 | `B1-2E-B2` / `D4-B` | `B12651-...-20261205.md` §2.2 | `OpenEventW` / 終了後プロセス残数 `0` 確認を個別実装 | `PARTIALLY_RESOLVED` | C3 監督のみ、標準 Matrix はプロセス名列挙のみ | 中断後の孤立監視・named event 残留 | 開始前・終了後の共通残留検査と安全クリーンアップ手順 | `P0` | 異常終了後の次回 precheck で残留を確実に検知・停止すること | `BL-OPS-01` |
| `BL-OPS-04` | 通常シャットダウン後の再開、`BootType` 校正、boot 固有 GPU binding (`adapter-binding.json`) の更新手順 | `B1-2E-B1` / `R4-R4` | `AI-AGENT-EVALUATION-20261127.md` §33.2 (`B1-2E-B1`) | 再起動時に毎回手動で `ro_gpu_qual_probe` と新 boot 記録を再確定 | `PARTIALLY_RESOLVED` | 手動確認・個別スクリプト対応 | 再起動後の誤アダプタ選択や boot 不一致停止 | `Evox2` 共通 precheck での新 boot 検知・GPU 再適格化ワークフロー標準化 | `P1` | 再起動後に定型 1 コマンドで boot/GPU 再適格化が記録できること | — |
| `BL-OPS-05` | 異常再起動・異常シャットダウン後の手動復旧方針（Windows 原因深追いを避け、バイナリ・メモリ・GPU・P-MODE・性能健全性を別途確認して再開） | `M005` / `R4-R4` | `KNOWN-ISSUES.md`, 運用者方針 | `R4-R4` 文書・運用者確認で個別実施 | `NOT_VERIFIED` | 文書化のみ（チェックリスト自動化なし） | 異常再起動後に不健全な状態（P-MODE 低下・VRAM クロック固定等）で再開する危険 | 復旧後健全性確認スクリプト（EXE/DLL pin, P-MODE MethodId=2, GPU probe, 短時間疎通）の整備 | `P0` | 異常再起動後のチェックリスト 1 回実行で健全/不健全を判定できること | `BL-OPS-04` |
| `BL-OPS-06` | クライアント PC 側 Wi-Fi ルーター障害時の SSH 切断・再接続と通信切断時の重複実行防止 | `B1-2E-D` | `AI-AGENT-EVALUATION-20261127.md` §33.2 (`B1-2E-D`) | 切断後に既存 RunId を確認し重複実行せず回収のみ実施 | `OPEN` | 未反映（自動化なし、手動確認依存） | 切断時の二重起動・上書き・リソース競合 | ロックファイル／リモート状態確認付き冪等ランチャー・実行済み RunId 再利用 | `P1` | 切断模擬後に再接続して重複起動せず既存完了結果を回収できること | — |
| `BL-OPS-07` | 完了済み run の再利用と正規 HOLD 記録の保全（上書き・混合の禁止） | `HIP-4C-3-R1` / `4C-4-R1` / `4C-4-R2` | `HIP-4C-4-R2` 依頼文・`HIP-4C-3-R1-REPORT.md` | 新しい `LogRoot`（`hip4c4-r2-64k-off` 等）を毎回手動指定して保全。PP-A0 で排他と HOLD lock 保全を確認（§7） | `LOCAL_FIX_ONLY` | 未反映（PP-A0 専用） | 既存 HOLD ログや R1 記録の上書き・統計混合 | 出力先ディレクトリの非上書きガードと `RunId` 単位の追記禁止制約 | `P1` | 既存ログディレクトリ指定時に上書きを拒否すること | — |

---

## 5. PowerShell・搬送・ビルド（`PSB`）

| 課題ID | 問題概要 | 発生工程 / RunId | 根拠文書・原記録 | 既に行った個別対応 | 状態 | 共通ツール反映 | 残存リスク | 改善候補 | 優先度 | 受入基準 | 依存 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `BL-PSB-01` | PowerShell `ConvertTo-Json` による巨大オブジェクト後処理ハング | `B1-2E-C` (PID 9856) | `AI-AGENT-EVALUATION-20261127.md` §33.2 (`B1-2E-C`) | 以後の実験ランチャーでは小規模要約 JSON のみ出力 | `LOCAL_FIX_ONLY` | **未反映**（共通ラッパーにリスク残存） | 大規模結果で後処理ハング再発 | `-Depth` 制限・不要巨大配列の除外・Python `json` への後処理オフロード | `P1` | 巨大配列を含むオブジェクト変換でハングしない単体検証 PASS | — |
| `BL-PSB-02` | `Start-Process -PassThru` の `ExitCode` 欠測および PowerShell 5.1 での `Process.Handle` 取得忘れ | `HIP-4B-2` / `HIP-4C-4-R1` | `HIP-4B-2` `FAILURE-REGISTER.md` | `hip4b2_build_and_cpu.ps1` 等で `$null = $p.Handle` を明示取得 | `LOCAL_FIX_ONLY` | **未反映**（一部既存スクリプト要監査） | 終了コード `$null` による誤判定 | 共通プロセス起動ヘルパーでの `.Handle` キャッシュ必須化 | `P1` | PS 5.1 で短時間終了プロセスの `ExitCode` が 100% 取得できること | — |
| `BL-PSB-03` | UTF-8 BOM 欠落・二重 BOM、および予約変数 `$input` の誤使用 | `HIP-4C-3-R1` / `4C-4-R1` / `4C-4-R2` | `AGENT-RULES.md`, `test_phase_b_r2_event_gate.ps1` | 各 `.ps1` 先頭で単一 BOM・CRLF 正規化と `$input` 禁止検査を個別実施 | `LOCAL_FIX_ONLY` | **部分反映**（手作業・個別スクリプト中心） | 日本語含む PS 5.1 スクリプトの文字化け・パラメータバインド失敗 | pre-commit / 共通 CI での全 `.ps1` 単一 BOM + `$input` 検査強制 | `P2` | リポジトリ内全 `.ps1` が単一 BOM・`$input` 0 件で PASS | — |
| `BL-PSB-04` | `powershell.exe` 標準出力の `cp932`/UTF-8 文字コード不整合（Shift-JIS `ソ` 等による JSON パース破壊） | `HIP-4C-4-R2` (`R2-F1`) | `HIP-4C-4-R2` `FAILURE-REGISTER.md` (`R2-F1`) | `hip4c4_r2_phase_b.py` で `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` を先頭付与 | `LOCAL_FIX_ONLY` | **未反映** | 日本語 Windows イベントメッセージを含む JSON 出力が Python 側で破損 | 共通 PS 呼び出しラッパーでの UTF-8 出力強制またはファイル経由 JSON 受け渡し | `P1` | 日本語 Windows イベント JSON の往復パーステストがエラー 0 で PASS | — |
| `BL-PSB-05` | SSH 多重クォート・`-EncodedCommand` 問題、SCP 転送先のファイル/ディレクトリ取り違え、推移的 import 依存漏れ | `HIP-I3-C2-A` / `R4A-5` / `R4B-1` | `AGENT-RULES.md`, `AI-AGENT-EVALUATION-20261127.md` | `-File` 呼び出し優先・stage 一括転送化 | `PARTIALLY_RESOLVED` | `AGENT-RULES.md` 規定済み（スクリプト梱包は手動） | 依存モジュール欠落による実機再試行 | Python/PS 依存閉包チェック＋stage 一括転送パッケージ化 | `P2` | 転送前にローカルで依存閉包チェックが完了すること | — |
| `BL-PSB-06` | 分離クローンの Git author 未設定・`.git` 後処理、および成功済み `Build-ROCm.ps1` / `build.ninja` / `HIP_DEVICE_LIB_PATH` 環境の再利用 | `B1-2A-R1` / `HIP-4B-2` / `HIP-I3-B1-2F` | `B12651-...-20261205.md` §1, §2.1 | `HIP-4B-2` / `4B-4D` で既存成功 SDK 環境・増分ビルドを再利用 | `PARTIALLY_RESOLVED` | `BUILD-INTEGRATION.md` / `RUNBOOK` に一部記載 | 新規ビルド時の環境変数不足再発 | 検証済み環境変数セット（`HIP_DEVICE_LIB_PATH` 等）の共通テンプレート化 | `P2` | preflight 検査で必須環境変数欠落をビルド前に検出できること | — |
| `BL-PSB-07` | HIP API ABI / 動的シンボル / DLL 探索経路・runtime manifest (`274 pins` 等) と DLL 差分配置の整合 | `HIP-4B-4B` / `4C-2` / `4C-4` | `HIP-4B-4B-REPORT.md`, `HIP-4C-4` `RUNTIME-PINS.tsv` | 個別ランチャーで pin 突合・`Test-Evox2RuntimeArtifacts` 実行 | `LOCAL_FIX_ONLY` | 部分対応（手動更新） | 診断版・候補版 DLL 差し替え時の manifest 不整合 | 隔離ビルド・差し替え用マニフェスト自動更新ツール（別隔離領域専用） | `P1` | DLL 差し替え後の pin 検証が単一コマンドで完了すること | — |
| `BL-PSB-08` | 一括転送・一括回収・原 `stdout`/`stderr` 保存の共通ラッパー化 | `HIP-4C-3-R1` 〜 `4C-4-R2` | `AGENT-RULES.md` §PowerShell コマンド承認ルール | 各 Python ランチャーで個別実装 | `OPEN` | 未反映 | 工程ごとに手動実装が繰り返される | 共通のステージ転送・実行・回収ヘルパー提供 | `P2` | 新規実験時に既存共通ヘルパーのみで 4–5 操作集約が達成できること | `BL-PSB-05` |

---

## 6. エージェント運用・再現性（`AGT`）

| 課題ID | 問題概要 | 発生工程 / RunId | 根拠文書・原記録 | 既に行った個別対応 | 状態 | 共通ツール反映 | 残存リスク | 改善候補 | 優先度 | 受入基準 | 依存 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `BL-AGT-01` | 手動承認の工程開始・終了集約と、承認回数（運用者）・`BypassSandbox` 回数・操作グループ数・会話承認の集計単位不一致 | `HIP-4B-2` 〜 `4C-4-R2` | `AI-AGENT-EVALUATION-20261127.md` §31–34 | 各記録で単位を明記し推定補完を禁止 | `PARTIALLY_RESOLVED` | 文書規約のみ | 評価記録間の単純比較による誤解 | 記録テンプレートに「運用者手動承認 / BypassSandbox / 操作グループ / 会話承認」4 列を標準装備 | `P2` | 全エージェント評価表で 4 指標が区別して記録されること | `BL-PSB-08` |
| `BL-AGT-02` | 補助修正・ローカル失敗・実機再試行・モデル再実行の区別と、同じ失敗（BOM/cp932/クォート等）の繰り返し防止 | `HIP-4B-2` 〜 `4C-4-R2` | `FAILURE-REGISTER.md` 各工程 | `FAILURE-REGISTER` へ事後分類記録 | `OPEN` | 未反映 | セッション跨ぎでの既知ミス再発 | セッション開始前プレフライト検査（BOM, `$input`, `py_compile`, encoding）の標準化 | `P2` | ローカル事前検査で PS/encoding ミスを転送前に 100% 捕捉すること | `BL-PSB-03` |
| `BL-AGT-03` | 成功済みコマンド・スクリプトの再利用徹底（新規再実装によるバグ混入防止） | `HIP-4B-3` / `4C-3-R1` / `4C-4-R2` | `AI-AGENT-EVALUATION-20261127.md` | Hydrogen で成功済み経路をそのまま再利用し効率・成功率向上 | `PARTIALLY_RESOLVED` | 運用知見のみ | 類似ランチャーの乱立 | `tools/evox2/experiments/` 配下の再利用可能テンプレート整備 | `P2` | 新規計測準備時に既存成功スクリプトを複製・最小差分で運用できること | `BL-PSB-08` |
| `BL-AGT-04` | 公開除外した実機原証跡（巨大ログ等）を要求する回帰テストと、公開リポジトリ単体で実行可能な fixture への整理 | `HIP-I3-B1-2F` / `HIP-4C-5` | 公開前検証要件（§10） | 依存欠測時は未実行記録とし条件緩和を禁止 | `OPEN` | 未反映 | 公開 repo 単体での CI / オフライン回帰カバレッジ低下 | 非公開原ログの最小サニタイズ済み fixture 抜粋を公開テストへ同梱 | `P1` | 公開リポジトリ単体で全オフライン回帰テストが SKIP なしで実行可能になること | — |
| `BL-AGT-05` | ログ・SHA・入力・環境差分・再現手順の標準化（実験ディレクトリ間フォーマット統一） | `HIP-I3` / `HIP-4` | `SOURCE-MANIFEST.tsv` 各工程 | `SOURCE-MANIFEST.tsv` + `ARCHIVE-INVENTORY.tsv` を整備 | `OPEN` | 実験ごとに手作業生成 | 引き継ぎ時の手戻り | `SOURCE-MANIFEST` 生成・サニタイズ検査・`SHA256SUMS` 検証の共通 CLI 化 | `P1` | 単一チェックコマンドで実験ディレクトリの公開前検査が完了すること | `BL-AGT-04` |

## 7. HIP-5 PP-A0 限定対応（2026-12-06）

初期 2A の独立レビューは移行 HOLD。R1 の回復末尾修正はオフラインで PASS、Windows では非GPUの項目を限定適格化した。`BL-MEM-01` と `BL-OPS-07` は個別実験で対策を検証したため `OPEN` から `LOCAL_FIX_ONLY` に更新。標準ツールへの統合は残る。 [累積検証記録](ROCMFP4-FAST-PLE16-HIP-PP-PREPARATION-20261206.md)

| 課題 ID | PP-A0 限定の証跡 | 残作業 |
|---|---|---|
| `BL-MEM-01` / `BL-MEM-03` | 4 GiB 床の即時ラッチ、16 GiB 回復境界、plan の byte 予算と RAM/commit/DXGI/HIP 不足の合成拒否。native RAM は Windows 独立試験で 25 サンプル、256–263 ms | live での停止・鮮度、実効 GPU 予算と大口同期割当中の停止限界、標準監視への統合。同期割当の課題 `BL-MEM-03` は `OPEN` |
| `BL-OPS-01` / `BL-OPS-03` / `BL-CLK-07` | owned handle、PID/FILETIME/PPID、named event の出現・解放を Windows で確認。cold presence 327–347 ms、age 最大 160 ms、250 ms 周期は HOLD | 常駐 producer と実 cadence、R1 回復末尾の鮮度、複数観測の時刻・欠測・残留監査、同名別 PID と取得不能の実機対照 |
| `BL-OPS-06` / `BL-OPS-07` | 5 秒 lease は合成、Windows 無害な子の pipe EOF で停止・解放と HOLD lock 保全。排他 run dir と既存 HOLD の非上書きを確認 | 実ネットワーク切断・再接続は未試験のため `BL-OPS-06` は `OPEN`。共通 recovery とクラッシュ後の保全を確認 |
| `BL-EVT-01` / `02` / `03` / `04` / `06` | 合成 replay の SPP/SC15・Defender 三分類と相関、終端 cursor 監査。Windows の System/Application 原 XML 取得と区間 delta 0 件 | JA SPP、実 Defender 相関・取得拒否、連続観測と共通 classifier/監査への統合 |
| `BL-PSB-02` / `03` / `07` | PS5.1 parser、単一 BOM、予約変数、owned child の終了、stage 12 ファイル照合。runtime pin の合成検査 | 共通ツールへの展開、PP-A0 Windows EXE/import/ABI と h3n runtime 固定、実効 DLL/module 観測 |
| `BL-AGT-02` | 5 工程の失敗・再試行と承認を追記。 [評価記録](AI-AGENT-EVALUATION-20261127.md#36-hip-5ahip-5b-2b-のエージェント評価2026-12-06) | 共通チェックの自動化は未着手 |

### 7.1 HIP-5B-3A〜3B-R9 追記および BACKLOG 移管項目（2026-12-07）

[HIP-5B-3 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md) の保存に伴い、以下を整理する。

- **R10A 安全確認対象（最優先）**: R8 停止中の PowerShell 異常メモリ消費（2026-12-06 22:42:46 JST、Application 47202 `RADAR_PRE_LEAK_64` / `powershell.exe`、原因未確定）の切り分けと、計測経路の安全確認。
- **R9 独立 EXE 再利用**: `C:\llama-build\automation\d53r9c\runtime\evox2-pp-a0.exe`（SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`）のビルド・静的検査は PASS。実機適格化は `HIP-5B-3B-R10B`、初回 PP 計測は `HIP-5C-1` で実施。
- **BACKLOG 移管（今回の計測に直接不要な作業）**: 汎用監視基盤の全面改修、CIM/WMI の恒久対策、計測ツールの共通化、今回の実行経路に無関係な追加機能、その他既存安全条件を維持したまま延期可能な作業。

### 7.2 HIP-5B-3B-R10A〜R10B-R2 追記および BACKLOG 移管項目（2026-12-07）

[HIP-5B-3 累積記録 §9](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md#9-hip-5b-3b-r10a--r10b-r2-累積結果2026-12-07-追記) および [GPU 観測設計再評価](ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md) の保存に伴い、以下を整理する（本表の既存 42 件の件数・状態は変更せず、R10 で確認された移管項目を記録する）。

- **R10A-R2〜R10B-R2 の到達点**: 管理側メモリ監視・1 MiB 出力上限・入力長上限・複製 handle 独立停止（非 GPU 4 試験 `PASS_LIMITED`）、native PDH（0.1–3 ms）、既設 PModeProbe タスク 3 点取得、単発 GPU probe（合成幅 572 ms、回復 3 点 9.332 s）を実証。残る直接阻害要因は B3-2 連続観測の 995 ms 応答期限拒否（総合 HOLD、HIP-5C 開始不可）。
- **BACKLOG 移管項目（PP-A0 実機適格化・HIP-5C に直接不要な長期課題）**:
  - 旧 R8 `build-final.ps1` の ABI 正規表現による異常 CPU・メモリ消費の根本原因再現および恒久修正（現行 R9・live 候補からは除外済み）。
  - 汎用監視基盤の全面改修・計測ツールの共通化・CIM/WMI の恒久対策。
  - 多重障害耐性（監督と connector の同時応答不能、複製 handle 生成前の監督消失に対する子プロセス隔離）。
  - 短命 worker における実効 DLL 証跡欠測への恒久対策（承認付き診断モード等）。
  - 保護タスク起動ジッタを構造的に分離する P-MODE / GPU メモリ独立観測経路（案 B、案 A で不成立時のフォールバックまたは長期改善）。

### 7.3 HIP-5B-3-R11-SAVE 追記および次工程 BACKLOG 候補（2026-12-08）

[HIP-5B-3 累積記録 §10](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md#10-hip-5b-3b-r10b-r3ar4-および限定設計調査-4-件の累積成果2026-12-08-追記) および R4 後の限定設計調査 4 件の保存に伴い、以下を BACKLOG 候補として整理する（本表の既存 42 件の件数・状態は変更しない）。

- **最小構成の完了後に検討する BACKLOG 候補**:
  - 旧 R8 `build-final.ps1` の ABI 正規表現による異常消費の根本原因調査。
  - 汎用監視・常設監視基盤・新規 Windows サービス・汎用遠隔管理。
  - 複雑な多重障害耐性（複製 handle 生成前の監督消失に対する汎用対策、connector と監督・observer の同時多重消失への自律復旧）。
  - 全 DLL ロード履歴（すでにアンロード済みの DLL を含む追跡）。
  - `tmux` 利用時の承認待ち通知（`RECOVERY-DESIGN` で約 30 分の運用者待機時間が発生した運用課題）。
  - GPU 観測の案 B への移行（R3B で案 A が実機 PASS したため現時点では不要）。

### 7.4 HIP-5B-3-R12-SAVE 追記（2026-12-10）

[R11〜R2E 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-R11-R2E-CUMULATIVE-20261210.md) および [AI-AGENT-EVALUATION-20261127.md §40](AI-AGENT-EVALUATION-20261127.md#40-hip-5b-3b-r11ar11d-2-r2e-のエージェント評価2026-12-0912-10) の保存に伴い、以下を BACKLOG 候補として記録する（本表の既存 42 件の件数・状態は変更しない）。

- **R11D-2〜R2E で解消・移行した項目（個別実験限定）**:
  - 案 B（GPU/P-MODE 独立観測）への移行により R11D-2/R2-R1 の同期 P-MODE 1,000 ms 超過を回避し、R2B で B3-2・SSH 切断実機 PASS、R2E で初の PP-A0 実 GPU 演算 exit 0 を確認（共通ツールへの統合は未実施）。
- **新規 BACKLOG 候補**:
  - **事前承認済み既知 WER 再掲の限定分類（`R11D-2-R2F-A` 候補）**: 過去の照合済みレポート固定リストと `ReportId` / `StorePath` / 事象種別 / P1 等の厳密一致・boot 前存在根拠を満たす既知再掲の限定分類（未知・欠測・不一致・新規 GPU 障害は従来どおり HOLD、`EventID 1001` / `LiveKernelEvent` の一律許容禁止、計測中の WER 処理は性能外乱として別評価、未実装・未承認）。
  - **Codex CLI 更新後の承認増加調査**: 12/09 の Codex CLI 更新後、開始時の `/srv/evox2-handover/` 読み取り専用 `stat` でも承認を求められた例（R11C、R11D-1、R2B、R2C 等、因果関係未確定）の検証。更新前後の `cli_version`、`sandbox_policy`、`approval_policy`、`sandbox_permissions`、`justification`、同一 `stat` 操作の承認有無、実効権限プロファイル、コマンド承認と運用者判断の分離集計を次回以降に整理する（今回は CLI ログ解析・権限設定変更を行わない）。
  - **同一 boot・同一承認対象の確認集約**: 必要な安全判断を維持しながら、同一 boot・同一承認対象の既知イベント確認項目をまとめる運用改善。
  - **R2E 異常停止時の P-MODE 終了監査未成立**: 異常停止時に P-MODE の次 sample が未応答で終了監査開始条件を満たさず EOF exit 1 となる点（R2E では変更対象外）。
  - **無演算ハーネスの native RAM 網羅不足（R2C で判明）**。

### 7.5 HIP-5C-1-SAVE 追記（2026-12-10）

[R2F〜HIP-5C-1 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-R2F-HIP5C1-CUMULATIVE-20261210.md) および [PP 高速化入口文書](ROCMFP4-FAST-PLE16-HIP-PP-OPTIMIZATION-20261210.md) の保存に伴い、BACKLOG 項目を以下の 2 区分に整理して追記する（本表の既存 42 件の件数・状態は変更せず、今回 BACKLOG 項目自体の実装・調査は開始しない）。

#### A. PP 高速化に直接必要な計測・分析項目

- **定常性能・再現性確認**: `HIP-5C-1` は `warmup=0, samples=1` の単発基準値（`46.5488 ms`）であるため、`warmup > 0`, `samples > 1` による定常性能・再現性・分散の確認。
- **F32 展開、SGEMM、grouping、同期の区間別計測**: `HIP-5C-1` の同期済み単発 op wall 内で未分離である F32 展開、rocBLAS `SGEMM`、ID/grouping・D2H/H2D、同期待ちの支配要因切り分け。
- **実測 DRAM 転送量の調査**: `HIP-5A` 論理アクセス量（F32 展開書込み・SGEMM A 読取り各 `3,355,443,200 B/op`）と区別した、L2/MALL キャッシュ・書戻しを含む実効 DRAM 転送量の調査。

#### B. 監督ツールの保守・汎用化項目

- **`Report.wer` 原発生 FILETIME の独立再取得**: R3B/R2E で照合した過去 39 件および `Application 47474` 等について、管理者による読み取り専用での原発生 FILETIME 独立再取得。
- **既知 WER 外部署名付き台帳**: `events.py` 内の固定台帳（`KNOWN_WER_REPOSTS`）を外出しし、外部署名付き台帳として保守・更新可能にする汎用化。
- **旧凍結版 `events.py` および旧テスト群の整理**: R4〜R2F-B にわたり蓄積した旧候補版・旧テスト群の参照境界・整理。
- **実験間イベント評価の汎用化**: `R2F-B-R1` / `HIP-5C-1` で個別実施した実験間イベント評価・基準点再拘束手順の汎用化（正式 run 中の厳格 `EventAudit` 契約とは分離維持）。
- **WESP・Firewall 起動時イベントの因果および恒久対処**: `R2F-B` 事前窓で観測された `Windows Firewall 2042` / WESP 等を含む起動時イベントの因果調査と恒久対処。

### 7.6 HIP-5C-2B-SAVE 追記（2026-12-11）

[HIP-5C-2B 一次報告](../../tools/evox2/experiments/hip-5/r10-qualification/HIP-5C-2B-REPORT.md) の保存に伴い、以下を記録する（既存 42 件の件数・状態は変更せず、今回 BACKLOG 項目の新規実装・調査は開始しない）。

- **解消・完了した項目（`HIP-5C-2B` 範囲）**:
  - **定常性能・再現性確認**: `HIP-5C-2B`（`balanced512-fixed`, `warmup=5, samples=20`, 独立 3 プロセス計 81 dispatch, steady 60 点）で確定ベースライン（代表値 `46.4916 ms` / `721.73 GFLOP/s`）を取得し完了。
  - **P-MODE `LastRunTime` 秒単位衝突の限定修正（`PMODE-FRESHNESS-1/2`）**: `connect.py` と `PModeTaskObservation.ps1` の限定修正・実機適格化を完了し、r10-qualification 正本へ反映済み（共通ツール全般への統合は別管理）。
- **新規 BACKLOG 候補**:
  - **system commit 超過フレームの実測値保全（`HIP-5C-2B-R1/R2`）**: `supervisor.py` / `NativeRam` がシステム全体の commit 増加上限超過を検知した際、当該サンプルの `capture/commit/limit/available` 実測バイト値が停止通知（`monitor_stop`）に置換されて欠測となる点の診断保全（閾値・停止順序・回復契約は維持したまま有界診断項目として残す案を R2 で整理済み、未実装）。
  - **Edge Update / Store 更新等の実験間イベント処置手順の整備**: 再起動後の WER 原報告（`48866/48867` 等）および Windows Update 関連イベントの個別照合・処置負担の整理。

### 7.7 STARTUP-CHECK-1-SAVE 追記（2026-12-11）

[STARTUP-CHECK-1〜R3B 累積記録](STARTUP-CHECK-1-CUMULATIVE-20261211.md) および `tools/evox2/startup-check/` の保存に伴い、以下の未完了事項を BACKLOG として記録する（既存 42 件の件数・状態は変更せず、本ツールは通常権限の手動情報収集補助としてのみ採用し正式監督資格を意味しない）。

- **WER `event_type` / `EventName` 抽出**: R3B 実機結果の 43 候補すべてで `event_type` が `null` となった問題の解消（原 XML の `EventName` 抽出）。
- **管理者 WER 一括読み取りの適格化・運用規則承認**: `Read-Evox2WerLimited.ps1` の運用規則改訂承認・実機検証（現時点 HOLD）。
- **正式 `EventAudit` との接続**: 点検結果のイベント差分を正式 `EventAudit` へ接続する運用・変換の整備（現行 `Convert-Evox2StartupEvents.py` は完全デルタのみ許容）。
- **`SetupAPI` 取得**: 現在 `not_implemented_in_startup_check` となっている SetupAPI (`SetupDiGetClassDevsW`) 情報の統合。
- **メッセージ欠測時の追加取得**: `AppXDeploymentServer` 2562 等のメッセージ欠測時に既存追加経路で補完する運用整理。
- **孫プロセスの終了保証**: タイムアウト時に子 PowerShell が起動した孫プロセスの残留を確実に防ぐ仕組み。
- **正式終了カーソル更新手順の簡素化**: 正式 PASS 後の日常用マニフェスト更新手順の省力化。
- **PowerShell 未承認動詞の警告**: `Append-Evox2JsonLine` 等のモジュール Import 時警告の整理。

### 7.8 HIP-5C-2C-B-SAVE 追記（2026-12-12）

[FAST MMQ 2C 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-proto-2c/README.md) の保存に伴い、以下を記録する（既存 42 件の件数・状態は変更せず、今回 BACKLOG 項目の新規実装・調査は開始しない）。

- **初回製品統合後の最適化検討候補（`HIP-5C-2C-B-2` / `B-5`）**:
  - **VGPR 削減（`VGPR=256`, `VGPR spill=3`, `LDS=24,192 B`）**: `fast_mmq_gemm_wmma` のレジスタ圧力・spill 低減による occupancy 改善余地の調査。
  - **タイル最適化・非均等 routing 対応**: `ntx=1`（`balanced512-fixed` の `max_expert_slots=20` 前提）から、`hot8` 等極端な偏り分布を含む汎用 routing 向け work queue / タイル分割の検討。
  - **F16 展開＋混合精度 `GemmEx` 代替案**: `Q8_1` 量子化誤差が実モデル品質上許容不可となった場合の代替経路。
- **B1 第 3 steady 点 `8.4285 ms` 外れ値の原因切り分け**: B-4/B-5 の `ops.csv` と `journal.jsonl` からは原因未確定のため記録保全。

### 7.9 HIP-5C-2C-C-SAVE 追記（2026-12-12）

[FAST MMQ 2C-C 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/README.md) および [次工程引継書](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/HANDOVER-NEXT.md) の保存に伴い、以下を記録する（既存 42 件の件数・状態は変更せず、恒久監査ルールの変更は今回行わない）。

- **無人遠隔監督の追加開発（独立 BACKLOG 化）**: R6/R7 のローカル安全監視・停止・結果保存を再利用する運用方針に伴い、無人遠隔監督の追加開発は独立 BACKLOG として管理する。
- **BITS `7040` 等の情報イベントと安全異常の区別（恒久 `EventAudit` ルール検討）**: Microsoft Learn 公式文書 [BITS Startup Type](https://learn.microsoft.com/en-us/windows/win32/bits/bits-startup-type) を根拠とし、実転送・更新負荷と通常の開始種別遷移を区別する恒久ルールを別途検討する（R7 の限定処置は恒久採用しない）。
- **F1 起動前遅延（`2,288 ms`）および R6 `followup-pre-create-gate.patch`**: F1 向け待機契約付き起動機構の要否、および CLI 待機 PID 作成直前の既存 Assert 追加パッチの採否。
- **実モデル後続検証**: 32k 再現性確認、MTP ON、F1 正式 GPU 数値検証、実モデル品質（PPL・検索・要約・64k）、現行製品ブランチ（`a650d641...`）への移植判断。

### 7.10 HIP-5C-2C-D/E-SAVE 追記（2026-12-13）

[D/E 累積検証記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-DE-CUMULATIVE-20261213.md) および [D/E 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/README.md) の保存に伴い、以下を記録する（既存 42 件の件数・状態は変更せず、今回 BACKLOG 項目の新規実装は行わない）。

- **解消・完了した項目**:
  - **正式 F1 GPU 数値検証（`D-2F`）**: `f1-d2f-20261213-01` で Stage 1 `1066/1066` 一致・全 `26,214,400` 要素有限・56 モジュール census PASS・追加 26 System32 DLL 運用者承認（原監査 `exit 3` 保全）により完了。
- **新規・継続 BACKLOG 項目**:
  - **D1 監視 `transfer-heartbeat.json` の読み取り競合候補**: `Watch-Transfers.ps1` の `File.Replace` と `model-events.py` の `read_bytes()` の並行動作候補（非 GPU 試験での共有モード・タイミング照合待ち、`MONITORING-BACKLOG.md`）。
  - **F1 人工環境変数制限と HIP クラッシュの関係**: `amdhip64_7.dll + 0x472fd0`（`0xC0000005`）に対する `TEMP`, `TMP`, `LOCALAPPDATA`, `USERPROFILE` 4 変数の個別必須性確認と根本原因解析。
  - **QPC 同一 tick による厳密順序判定問題**: 短時間区間の QPC 判定における同一 tick 許容・時計契約の整理。
  - **正常ユーザー環境の継承**: 最小子環境での人工的な環境変数剥離を避け、正常ユーザー環境継承を前提とした実行契約の整理。
  - **`ROCm_Host` compute buffer サイズ不一致警告**: 発生条件と影響範囲の切り分け。
  - **遠隔監督の複雑化と手動承認コスト**: 通常のベンチマークは既存手動計測スクリプトを優先し、新規遠隔監督システムの開発は当面行わない（ローカル手動計測と ThinkPad 上の並行開発の有効性を活用）。
  - **製品移植候補（E-1）残余ゲート**: Windows PowerShell 5.1 での Gate 0 残 2 試験（`Test-Evox2RuntimeDependencies.ps1`, `Test-Evox2VulkanCpuAllVariants.ps1`）、夜間 44 run 回収・独立採点、MH 3 反復・日本語要約・PPL・MTP ON・製品累積回帰（Gate 1〜5）。

### 7.11 HIP-5C-2C-D4-SAVE 追記（2026-12-14）

[D4 PPL 検証報告](../../tools/evox2/experiments/hip-5/fast-mmq-d-e-20261213/d4-ppl-validation/D4-PPL-VALIDATION-REPORT.md) の保存に伴い、以下を記録する（既存 42 件の件数・状態は変更せず、今回新規実装は行わない）。

- **解消・完了した項目**:
  - **WikiText-2 PPL 検証（`D4A02`）**: OFF `3.9969` → ON `4.0015`（`+0.1151%`, `+0.5%` 基準 `PASS`）、PP `2.000×`。
- **継続・新規項目**:
  - **独立レビュー・未分離要因**: `Q8_1` 量子化誤差による MH-Hard 再現的退行 4 件と実装不具合の可能性の切り分け（Neon/Opus 独立レビュー対象）。
  - **`PerfMonPidGpuStatus` `Partial` / `ROCm_Host` compute buffer 警告 / `Application 50464` (`RADAR_PRE_LEAK_64`)**: `D4A02` で保全。
  - **次期 TG 高速化（FAST MMQ 統合完了後）**: 統一条件下での `32k/64k/128k/256k` `HIP-4` TG 直接 dot OFF/ON 比較・FAST MMQ 併用・長コンテキスト TG ボトルネック切り分け。

### 7.12 HIP-5C-2C-D5B-SAVE 追記（2026-12-15）

[D5 累積記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5-CUMULATIVE-20261215.md) および [D5 保存索引](../../tools/evox2/experiments/hip-5/fast-mmq-d5-20261215/README.md) の保存に伴い、以下を記録する（既存 42 件の件数・状態は変更せず、今回監視ツールの追加実装や自動判定緩和は行わない）。

- **新規・継続 BACKLOG 候補（監視・計測ツール関連）**:
  - **Delivery Optimization 残存接続と実転送の区別**: `Get-DeliveryOptimizationPerfSnap` 等の複数時点比較を利用し、完了済みキャッシュファイルの残存接続（`HttpConnectionCount=1` / `CacheServerConnectionCount=1`・実転送 0）と実転送を区別する改善候補（SSH 権限は拡大せず管理者対話読み取り維持）。
  - **Preflight HOLD 時の監査 JSON 永続化（`Invoke-D5B.ps1`）**: `finally` による一時監査 JSON 削除を改め、HOLD 時の JSON 永続化・監査カーソル引継ぎ手順・カーソル更新理由/承認記録の保存を追加する改善候補。
  - **ローカル手動計測の継続優先**: 既存の手動計測方式を優先し、新規監督システムや権限変更を行わない方針を維持。
- **過去記録の軽微不備修正**: `ppl_d4a02_summary.csv` の `chunks` 列 `0` を原ログ照合値 `2, 2, 48, 48, 48, 48` へ修正（原因は集計スクリプト `parse_chunk_ppls()` が `[idx]val` 形式のみを一致対象とし、`stdout.log` の空白区切り `offset ppl mean_nll std_nll` 形式に一致しなかったため。原ログ・既存 PPL 判定は無変更）。

## 2026-12-19 D5CD 残件

- **BL-EVT-07 共通 WER 再掲判定**。12/19 21:05:31～32 JST に Application 52608～52646 に WER 1001 が 39 件一括記録。BlueScreen d1 2、LiveKernelEvent 141 17、193 15、BlueScreen 19c 1、133 2、AppTermFailureEvent 1、LiveKernelEvent 1cc 1。運用者は過去 Application の ReportId と 39/39 件が一致したと確認し、有人計測を継続。今回の資料に原 XML と ReportId 一覧はなく、運用者報告として保存した。手動・自動で判定ロジックを共用し、有人時に単一コマンドで短い要約を返す。ReportId、EventName、障害コード、過去の観測記録を照合し、判定根拠を JSON に保存。ReportId 欠落・照合不能・ログ消去／ローテーション・矛盾は安全側。確認済み再掲は証跡化し、同じ再掲単独で毎回の手動確認を要求しない。新規障害や独立した GPU reset を引き続き検出する。ReportArchive/ReportQueue、保持件数と再掲抑制の設定調査は将来候補。再掲元と有効な抑制設定は未特定。WER 無効化、ログ消去、障害報告削除、レジストリ変更は未実施。[運用者報告](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/operator-observations.json)
- **BL-EVT-01 安全停止と品質レビューの分離案**。GPU reset、RAM/commit 閾値逸脱、監視不能、Boot/LUID/P-MODE の変化は安全停止。未分類イベントや外乱の可能性は安全性を確保した上で計測後の品質レビューに回す設計を検討。既知の正常な情報イベント、完了済み BITS、既報 WER 再掲は分類と原証跡を保存。実更新・転送開始は既存の停止／品質規則に従う。現行ルールの変更は今回なし。
- **ロード前後の区間ばらつき**。D5D 短文 QSA の owner wall 191.01 秒、OFF/Dense は 62.93/65.04 秒。QSA の PP/TG は計 3.166 秒で、差の多くは PP 前に現れた。ファイル読み込み・GPU 転送・context 初期化の寄与は未分離。過去の [IQ2_S ロード遅延調査](iq2-s-vulkan-matvec-20261125/README.md) も測定境界が残件。今後は区間別計時と、ディスク I/O、ファイルキャッシュ、RAM/GPU メモリを通常の計測中に自然発生した遅延で記録する。再現目的の追加計測は今回なし。
- **D5C 無人置換競合 HOLD**。RETEST3 の置換競合検出、R4 の対応案、RETEST4 の削除共有ありでも `os.replace` が 11 回すべて `WinError 5`（7/8 PASS）を引き継ぐ。有人完走による解除はない。 [D5C 中間保存 §2](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-INTERMEDIATE-20261218.md)
- **製品統合前**。MH-Hard 再現退行 4 件、w73 FAST の未検証、64k Dense/QSA 終了時の compute buffer 警告を確認。優先順は FAST MMQ 製品統合 → TG 直接 dot 統合 → ROCmFP4 MTP PP 低下調査 → 累積性能・品質・安定性検証。 [次工程](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/HANDOVER-NEXT.md)

## 2026-12-20 E2C2-SAVE / TG-HISTORY-AUDIT-1 追記（整理のみ・追加実装なし）

> 以下の項目は既存 42 件および 2026-12-19 追記との重複を整理した上で追加する。今回は BACKLOG 記録のみとし、追加実装は行わない。

- **A. 複数ケース連続計測機能（高優先度・新規）**:
  - 1〜2 ケースの個別計測で安全性を確認できたバイナリについて、同等以下のコンテキスト長での複数ケースをまとめて逐次実行できるようにする（並列 GPU 実行は対象外）。
  - 安全性確認済み範囲（バイナリ・DLL・モデル・backend・演算経路・入力長上限・生成長・batch/ubatch・KV 形式・配置・MTP 等）を明示的に管理・照合する。
  - 各ケース間で事前点検・終了・Job 無残留・RAM/VRAM 回復・温度・イベント確認を省略せず、異常・未分類イベント・回復不良等では停止する。運用者レビュー後の途中再開・採番・全証跡保存を考慮し、既存単一ケースランチャーの安全判定を再利用する上位コントローラー方式を候補とする。
- **B. 監視終了競合の根本調査（継続・新規事象追記）**:
  - `R1D-R1` 反映後も `e2c2-b07-1114a-off-001`（CLI OS 終了時刻が STOP 判断の約 `21.4 ms` 前）および `e2c2-b07-1025a-off-001`（CLI OS 終了時刻が STOP 判断の約 `18.3 ms` 後）で `monitor_ended` が再発した。単純な猶予時間延長を解決策とせず、終了状態取得・同一プロセス確認・監視プロセス側の終了条件を今後調査する。
- **C. イベント分類の改善候補（`BL-EVT-01..05` 関連）**:
  - `SecurityCenter ID 15`（Windows Defender, `SECURITY_PRODUCT_STATE_ON` の正常な情報イベント）および `edgeupdate ID 0`（`Service stopped` の情報イベント）を改善候補に追加。Provider・ID・Level・EventData 等による厳密な限定と故障注入検証を前提とし、プロバイダー単位の包括許容は禁止する。
- **D. その他の残件・再計測候補**:
  - RAM 回復 `AboveTolerance` 原因調査（`e2c2-b07-1110a-on-001`: `+182.96 MiB > 128 MiB`、既存 D5C `p2-off-002` `+154.14 MiB` と共通傾向）。
  - `ROCm_Host` compute buffer 期待値不一致警告（B03/B04/B07 の OFF/ON 共通で各 1 件発生、既存 `KNOWN-ISSUES.md` 継続項目）。
  - `B06 PPL`（`w74` 候補での `llama-perplexity` ビルド・OFF/ON 計測）および `B03` 製品比較アンカー。
  - 日本語要約（B04/B05）の生成上限拡張検証（今回 4 ケースとも 512 上限で文末未完結のため、完全な品質非劣化は未証明）。
  - `Unsloth Original` モデル参考検証（**低優先度**: upstream PLE16 未対応状態での参考比較用であり常用モデルではない。危険な `--load-mode none` 条件の再試行は禁止）。
  - 後続の TG 高速化（[TG-HISTORY-AUDIT-1](TG-HISTORY-AUDIT-1-20261220.md) 参照: 直接 dot 統合後の実測ボトルネックに基づき、Attention/KV 側 `COMMON-005` compact-KV gather / `FA-T`、MoE 側 `FAST MMVQ` / `FAST direct dot` 改善 / device-side ID 処理等を選定）、upstream 更新、累積回帰。

## 2026-12-20 棚卸し結果（`BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220`）

> 基準コミット `51ec3b18c04de80e55f753def02b03f4b046f0de` で元台帳 **42 件**と上記すべての追加項目を棚卸しし、**18 統合項目（`M-01`〜`M-18`）** に整理した。元 ID および過去経緯はすべて保全している。**運用者は A〜D 群の優先順位を承認済み**（個々のツール実装は未承認・未実施）。
> 詳細報告書: [BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220.md](BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220.md) ／ 統合一覧: [consolidated-backlog.tsv](backlog-audit-20261220/consolidated-backlog.tsv) ／ 元 42 件対応表: [original-42-mapping.tsv](backlog-audit-20261220/original-42-mapping.tsv)

| 群 | 統合 ID | 想定工数 | 位置付け |
|---|---|---:|---|
| **A. 次の高速化作業前に修正** | `M-01`（`monitor_ended` 競合）, `M-02`（`SecurityCenter 15` / `edgeupdate 0` 厳密限定）, `M-03`（連続計測上位コントローラー） | 1.5〜2.5 日 | 12/22 以降に着手予定（実装は別途承認） |
| **B. 近日中の高速化開発と並行** | `M-04`（WER 39 件共通照合）, `M-05`（RAM 回復診断強化）, `M-06`（集計・突合自動化／Preflight HOLD JSON 保全）, `M-07`（`BL-EVT-09` 手動更新確認固定） | 1.0〜2.0 日 | 確認・集計負荷の削減 |
| **C. upstream 移植前後に修正** | `M-08`〜`M-14`（重複整理・標準統合、4 GiB 床統合、PS5.1 共通化、3 層分離、Defender 相関、`ROCm_Host` 警告、再起動後 1 コマンド適格化） | 3.5〜6.0 日 | Qwen4 対応 upstream 入替・常用化のタイミングで統合 |
| **D. 当面保留** | `M-15`〜`M-18`（無人置換競合・遠隔監督、管理者 WER 一括、時計ドメイン統合・高頻度 ADLX、梱包自動化・公開 CI/fixture 等） | 凍結 | 有人計測優先・高速化最優先のため保留 |

- **`M-01` 運用者方針**: 正常終了と監視異常終了を区別し、監視プロセス異常終了やハングを見逃さない終了ライフサイクル設計を進める。
- **`M-03` 運用者方針**: 既存 r6 `Invoke-BenchmarkMatrix.ps1` の操作体系・ケース管理・ラウンド制御・結果管理等を参考にし、現行の厳格な有人計測・監査・安全停止機能を省略せず維持する。安全性確認済み構成の範囲を明示し、未検証構成での連続計測を自動許可しない。

## 2026-12-22 HIP-5C-UMA64-SAVE / M-19-SAVE 追記（`M-19` 初期対策完了・`CLOSED`）

> 2026-12-21 の B08 過去ログ調査中に発生した残留 PowerShell（PID `7448`, WS `28.418449 GiB`, Private `43.244728 GiB`, CPU `2420.265625` 秒）の異常メモリ消費事例を受け、既存の `M-01`〜`M-18` を維持したまま優先度 A の新規項目 **`M-19`** を追加し、`M-19-A` / `M-19-B` / `M-19-B-R1` の全 Phase PASS を経て初期対策完了として **`CLOSED`** とした（[M-19 記録](automation/M-19-INVESTIGATION-SAFETY-20261222.md)）。既存の安全閾値や HOLD 条件は変更していない。

- **`M-19`（優先度 A / `CLOSED`（初期対策完了））: 実機調査コマンドの安全性改善**
  - **採用内容**: 独立診断ツール `tools/evox2/experiments/m19-investigation/Read-Evox2InvestigationState.ps1`（スキーマ 2、オフライン模擬 23 件合格、PS5.1 実機再検証・SSH タイムアウト 1 回 PASS）と、読み取り負荷制限・事前 RAM/commit/上位プロセス確認・タイムアウト後残留確認の運用規則（`AGENT-RULES.md` / `BENCHMARK-RULES.md` / `RUNBOOK.md`）。既存 `Evox2.Memory.psm1`・正式ランチャー・監視ツールは無変更。
  - **残存課題（未解決として追跡）**: ① PID `7448` 異常メモリ消費の根本原因、② SSH タイムアウトとの因果関係、③ 別ユーザー・保護プロセスの同一性情報取得制限、④ 有人通常権限での独立診断実機検証、⑤ 単発採取での短命プロセス見落とし、⑥ 正式ランチャーへの統合（`M-01`〜`M-03` 完了後に後続レビューで境界を決定し `M-08` と連携）。
- **次工程の実施順序**: ① **`M-01`**（`monitor_ended` 競合修正・非 GPU ダミー子回帰）→ ② **`M-02`**（既知無害イベントの厳密分類）→ ③ **`M-03`**（連続計測用バッチラッパー）。
- **将来課題**: 共有 GPU メモリ使用時の性能低下原因調査（UMA64 B04/B05 で観測された Shared GPU Memory 使用および `Balanced-like` 電力分類の影響切り分け）は将来課題として保持する。

## 2026-12-23 M-01-SAVE 追記（`M-01` 修正採用・非 GPU 検証完了・`CLOSED`）

- **`M-01`（優先度 A / `CLOSED`（修正採用・非 GPU 検証完了））: `monitor_ended` 終了競合の解消**
  - **採用内容**: 保持ハンドルと完了証跡（`resources.csv.complete.json`）を照合する新終了ライフサイクル修正を `Monitor-LlamaProcess.ps1` / `Invoke-Attended.ps1` および回帰テスト 2 本へ保存（`M-01-A` 決定的 54 件・旧基準 28 件 PASS、`M-01-B` Windows PS 5.1 非 GPU `D1`〜`D7` 全 PASS、[M-01 記録](automation/M-01-MONITOR-LIFECYCLE-20261223.md)）。過去事例の通知順序・時刻差の根本原因は未確定、過去の HOLD は維持。
  - **未完了事項（後続の累積検証で追跡）**: 正式ランチャー・監視ツールの実機配置と有効化、`TOOL-PINS` 更新、有人対話セッションでの正式 Run、実 ADLX/WDDM GPU 計測、EventAudit と RAM・commit・GPU 回復確認、監視プロセスが生存したまま採取を停止する問題への heartbeat 対策（M-01 対象外）。
- **次工程の実施順序**: `M-02`（既知無害イベントの厳密分類）→ `M-03`（連続計測用バッチラッパー）→ `M-01`〜`M-03` 累積検証（正式配置・有効化・GPU 実測）。`M-02`・`M-03` は `OPEN` 維持。

## 2026-12-23 M-02-SAVE 追記（`M-02` 修正採用・非 GPU 検証完了・`CLOSED`）

- **`M-02`（優先度 A / `CLOSED`（修正採用・非 GPU 検証完了））: 既知無害イベントの厳密 XML 分類**
  - **採用内容**: `Read-PpEventDelta.ps1`（`a2d3d3c9...`）と `Invoke-Attended.ps1`（`f1aa9cc0...`）へ `SecurityCenter ID 15`（Windows Defender `SECURITY_PRODUCT_STATE_ON`）と `edgeupdate ID 0`（`Service stopped`）の厳密 XML 分類条件を追加し、回帰テスト `tests/Test-M02EventAudit.ps1` および保存済み実 XML `fixtures/` とともに GitHub `main` へ保存（[M-02 記録](automation/M-02-KNOWN-BENIGN-EVENTS-20261223.md)）。M-02-B での候補ソース追加変更はなし。
  - **検証結果**: M-02-B（Windows PS 5.1 x64 非 GPU）で候補 168 / 基準 167 チェック PASS、M-01 両版各 54 チェック PASS、旧 WER 39 テスト PASS、実ログ 6 件監査 PASS（実ログ陽性 SKIP、保存済み実 XML 陽性 PASS）、無残留（67 PID 不在）・RAM/commit 回復 PASS。
  - **残存事項・引き継ぎ**: E2C2 当時の `Record ID 53455`〜`53457` 原 XML 未照合。過去の HOLD 再分類なし。正式配置・有効化・`TOOL-PINS` 更新・有人正式 Run・GPU 実測は `M-01`〜`M-03` 累積検証に引き継ぐ。
- **AMD 常駐プロセス確認の追加記録（`M-19` 関連）**: 2026-12-22 および 12-23（同種確認 2 回）に `cmd.exe` 経由の `AMDRSServ.exe`（例: PID `6584`）について運用者確認が発生。署名・親子関係等の独立照合は未実施であり、停止・無効化・`cmd.exe`/AMD 全体除外は行わず確認を継続。M-19 正式ランチャー統合または M-08 後続レビューで厳密識別と確認削減を検討する（[KNOWN-ISSUES.md](automation/KNOWN-ISSUES.md)）。
- **次工程の実施順序**: `M-03`（連続計測上位コントローラー、`OPEN`）→ `M-01`〜`M-03` 累積検証（正式配置・有効化・`TOOL-PINS` 更新・GPU 実測）。`M-19`・`M-01`・`M-02` は `CLOSED` 維持。

## 2026-12-24 M-03-SAVE 追記（`M-03` 候補保存・非 GPU 検証完了・正式採用保留・`OPEN` 維持）

- **`M-03`（優先度 A / `OPEN`（実装候補保存・非 GPU 検証完了・正式採用保留））: 複数ケース連続計測上位コントローラー**
  - **保存内容**: 新設 3 ファイル（`Invoke-AttendedBatch.ps1`, `tests/Dummy-InvokeAttended.ps1`, `tests/Test-M03AttendedBatch.ps1`、+765 / -0 行、既存変更 0、A1/B バイト一致、UTF-8 BOM 維持）と検証記録・TSV を GitHub `main` へ保存（[M-03 記録](automation/M-03-ATTENDED-BATCH-20261224.md)）。
  - **検証結果**: Windows PS 5.1 x64 非 GPU で M-03 174 / M-01 54 / M-02 168 / M-19 23 / M-01 WindowsResource 3、NTFS 原子更新・書込障害 33、Stop/Resume/HOLD 優先 33、同一セッション実 Mutex 競合・放棄を確認（実機 150 操作、SSH 125 / SCP 25、タイムアウト 0、追加手動コマンド承認 0）。
  - **未解決 HOLD・制約**: System `80096`・`80097`・`80098` の `safety_hold` 未解決（Application 39 件は既知 WER 再掲で区別）、公式カーソル未更新、別セッション間排他未保証（`Global` アクセス拒否、`Local` 不可視）、子 `L43` pin と M-02 保存版の不一致。正式配置・有効化・`TOOL-PINS` 更新・GPU 実測は `M-01`〜`M-03` 累積正式配置工程へ引き継ぐ。
- **正式状態**: `M-19`（初期対策完了）・`M-01`（修正採用・非 GPU 検証完了）・`M-02`（修正採用・非 GPU 検証完了）は `CLOSED` 維持、`M-03` は `OPEN` 維持。

## 2026-12-26 M-01-M-03-CUMULATIVE-AUDIT-SAVE 追記（時刻同期・監査・履歴バックログ候補）

詳細一覧: [BACKLOG-CANDIDATES.md](automation/m01-m03-cumulative-audit-20261226/BACKLOG-CANDIDATES.md) · [TIME-SYNC-FINDINGS-R2.md](automation/m01-m03-cumulative-audit-20261226/TIME-SYNC-FINDINGS-R2.md)（すべて年明け以降の検討候補・今回未実施・既存 42 件の件数不変）。

- **`BL-TIME-01`**: `SpecialPollInterval`（現在 `16384` 秒）や `W32Time` 起動方式（`Manual`）・計測前定型同期手順の見直し検討（強制同期・設定変更は別承認）。
- **`BL-TIME-02`**: `startup-check` への直近 Event `35`・`Kernel-General 1`・対コントローラー相対時刻差（R1 観測 `+10.5〜+11.3 秒`）の読み取り専用表示追加。
- **`BL-TIME-03`**: `Time-Service 158`（`VMICTimeProvider` 仕様停止）と NTP 同期健全性確認の分離設計（一括除外禁止）。
- **`BL-M19-R1-01`**: 有人 Session 1 での M-19 同一性取得率確認・AMD 常駐親子照合手順定型化（汎用除外禁止）。
- **`BL-AUDIT-R1-01〜03` / `BL-HIST-R2-01〜03`**: 通常権限 BITS COM 呼出排除、起動/停止境界および同一 `ReportId` WER ペアの補助表示、計測中 `VSS 8231`・`AppX 2562` XML 分離読取、`12/19–20` 履歴・外付け着脱ログ・`b13171` 失敗 RunId 保全。

## 2026-12-26 M-01-M-03-CUMULATIVE-A1-SAVE 追記（AI 利用枠削減バックログ候補）

> 今回は課題登録のみとし、設計・実装は別工程とする。既存 42 件の件数・状態は変更しない。  
> 関連する既存項目: `BL-EVT-06`（原記録と要約の自動突合）、`BL-EVT-07`（既知 WER 再掲照合 / `M-04`）、`BL-AGT-02`（事前プレフライト自動化）、`BL-AGT-05`（`SOURCE-MANIFEST` / 検査の共通 CLI 化）、`M-06`（集計・突合自動化）、`BL-AUDIT-R1-01〜03`（`startup-check` 補助表示改善）。

- **課題（仮題）: イベント監査・事前点検の決定論的処理による AI 利用枠削減**
  - **背景**: A0・B0 の安全確認、イベント差分監査、固定ピン照合などで多くの AI 利用枠を消費し、B01 では 5 時間枠切れによる中断が発生した。未分類 Level 4 イベントによる繰り返し停止も検討対象とする。
  - **目的**:
    1. 定型的な証跡収集、XML 照合、差分取得、ハッシュ照合をスクリプト化する。
    2. 管理者権限が必要な確認を運用者が一括実行できるようにする。
    3. AI には要判断項目と必要な根拠だけを渡す。
    4. 承認済みイベントの個別記録を再利用する。
    5. 新規イベント発生ごとの重複確認を減らす。
    6. 証跡の完全性と安全停止条件を維持する。
  - **採用しない改善策（禁止境界）**: Level 4 の一括除外、イベント監視の無効化、安全閾値の緩和、公式イベントカーソルの自動更新は採用しない。
