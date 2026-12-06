# HIP-5A 次工程の限定計測案

## 先に得るデータ

FAST の代表 `MUL_MAT_ID` だけを呼ぶ限定ベンチを設計する。基準は HIP-2/3 SHA、必要なら clean 直接 dot 候補の OFF との対応を別条件で確認する。最初は **C1～C5 の新規高速化を含まない基準経路**で、全体 wall と、診断での F32 展開、SGEMM、CPU grouping・転送/同期を測る。設定集合を増やす判断は最初の結果に基づく。

| 段階 | ケース | 取得する情報 |
|---|---|---|
| 数値・配置 | 小規模 FAST down `[640,2560,32,1]`、T=2/16、10 slot、device X/Y。pitch 2048 と compact 40、valid ID、重複 slot、-1、nonzero view offset をリスト化。T=1 の TG-A0 は既存経路の独立回帰 | 実 dispatch、shape/stride、数値、guard の対象、重複復元、-1 の正ゼロ。範囲外 ID は CPU 側拒否の負例だけ。GPU の既存 fallback は assert し得る |
| PP 主比較 | FAST down `[640,2560,512,1]`、`X=[640,10,1024,1]`、`Y=[2560,10,1024,1]`、I32 IDs `[10,1024]`、pitch 2048。既定の 3 条件は balanced512 fixed、balanced512 rotate、hot8 with singleton tail | 20列/expert の基準、同一 U/n_e の expert 集合/ID スケジュール差、n_e が 1/773/1024 の混在。U が同じ 3 条件で比較。fixed/rotate は後述 |
| 追加の識別条件 | T=1024 で U=10、128 を各 1 pilot。必要な方だけ反復。T=512/2048、349/885 は balanced と、計測上意味のあった分布 1 つに絞る | U と API 数への感度、K/M 固定の小 N 対応、T と scratch のスケーリング、tail。compact は T=1024 balanced の診断で 1 比較 |
| 個別演算 | SGEMM-only `K=640,M=2560,N=1,4,10,20,40,80,128`、hot が支配する場合 N=1024 も。dequant-only は同一 expert と expert を回転。出力 HC は `[10240,320]`、`[320,10240]`、H=1、および出力が多い条件だけ H=1024 | 小 N の kernel 解決、API/launch とデータ量の関係。PP の routed grouping と独立に F32/F16 の適否を絞る。HC は追加対照 |

balanced512 の固定 schedule は `e=(10*t+s) mod 512` を各反復で繰り返す。全512を選ぶので全体集合は回転しても同一。rotate では token・slot への ID 対応を事前生成した全単射で変えて N histogram を維持し、実装が expert 昇順に処理する点も記録する。**packed 重みの集合回転による cache 試験**は U=128 を別ケースとし、同一 128 expert と、4 つの互いに素な 128 expert の集合を交互に使用。SGEMM N 形状は固定する。hot8 は全 token の8 slotを同じ8 expert、残り 2 slot は2 hot と502 singletonへ配る。ID 生成と host→device の fixture upload は計測外。固定 schedule の再現条件（seed、順序、ハッシュ）、有効 slot、実 U/n_e を各 op で照合。

### CPU 参照と判定

- 既存 `verify_reference.py:28–69` の独立 scale/nibble 参照を起点に、PP では token/slot→expert の順逆対応を独立計算。低/高 nibble、全 scale byte、code 0/8、-0、行境界、NC weight、pitch の穴、末尾、不活性 slot を検査。小形状の検証 run は全出力を比較。大形状の数値 run は全 expert・両端行・全 slot・tail を含む決定的抽出と、出力全体の有限性、skip 行、count/hash を確認し比較点数を報告。
- F32 経路は独立 FP64 参照 `r=Σw_i x_i`、 `|y-r|≤1e-7+γ_(2K)·Σ|w_i x_i|`、`γ_n=n·2^-24/(1−n·2^-24)` を初期基準とする。元データ範囲を制約し +0 sentinel は bit 単位、非有限と位置違いは失敗。絶対/相対・RMS・最大誤差も保存。C2 の場合は F16 丸め後の参照を別計算し、`Σ|w|·|x−round16(x)|` を入力丸めの尺度として保持。C4 は Q8_1 実装に一致する独立量子化参照と F32 元入力参照の両方で報告。精度採用閾値は実モデル品質計画で事前に承認し、実行後に緩めない。
- TG-A0 をそのまま転用できるのは pinned DLL 読み込み・layout/ID span の検証、数値参照の構造、fixed/rotate の考え方とプロセス監督。既存 EXE は T=1 と U=10,N=1 の固定であり、PP fixture・shape 契約・出力検証範囲・より長い op の timeout は限定修正が必要。 [TG-A0 ソース](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-4/tg-a0-bench)

### 計時

1. 通常計測は診断なしの基準 DLL、独立プロセス各3、各プロセスの cold/初回は記録して定常集計から外し、同じ配置で warmup 5 op、反復 20 op。pilot が既存 60秒 worker timeout 内に収まらなければ独立した設計確認で総反復上限を縮める。差が小さければ独立5プロセスへ。比較候補ができた時点で round 内の順序を AB/BA または Rotate。全値と中央値、range、同ラウンド差。worker の wall は input が ready の状態から同一 stream が最終 scatter を完了し同期が戻るまで。アップロード、CPU 参照、ファイル出力、プロセス起動は別。op ごとの同期を測定境界として明記する。
2. 外周 GPU Event は別の低擾乱対照。同一 stream の最初の D2H 直前、最後の scatter の直後を record、stop 完了後 elapsed を取得。enqueue の時間と event が GPU で実行された時刻を区別。外周 event span にはキュー飢餓による gap が入り得る。CPU wall と GPU span の差をそのままホスト時間とみなさない。DGPU 相当の「PCIe 帯域」を UMA の copy に当てはめない。 [HIP Event API](https://rocm.docs.amd.com/projects/HIP/en/docs-10.0.0/doxygen/html/group___event.html)
3. 診断は基準と別 build/run。CPU monotonic wall で allocation/pool、D2H・sync 待ち、grouping、map copy・sync 待ち、BLAS API submit、終了待ちを分ける。GPU は gather、scatter、選んだ少数 expert（N buckets、先頭/末尾）または expert 列全体に coarse event。個々の dequant/SGEMM を分けるには独立 pilot または適格化済み RGP。追加 sync/イベントの位置と件数を記録。初期は代表2条件、各2独立プロセス、warmup 5、最大10診断 op。alloc miss、workspace、kernel 名を得られれば保存。
4. v2 の float32 raw bits、record/query/elapsed status、NaN/Inf/負値処理、正常区間・CPU 時間保持、OFF 対照、replay テストを再利用する。現行 guard、固定10 expert、48 events/op、終了待ちの挿入は TG 用。PP に全 expert 対で展開しない。負値は 0 に丸めず、欠測区間と件数を残し GPU 内訳 `PARTIAL`、CPU 項目は独立に検証。HIP-4 の 14.92–15.58% 擾乱を PP 補正係数に使わない。PP 診断 ON/OFF wall を同じ fixture で再評価し、擾乱で順位が不安定なら coarse boundary へ戻す。 [診断 v2](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-4/diagnostics/v2)

### 容量と実施前のゲート

主ケースの device 論理割当は W=425 MiB、X/Y=125 MiB、ID parent≈2 MiB、scratch=131.33 MiB、合計約 **683.33 MiB**。T=512 は約557 MiB、T=2048 は約935 MiB。小規模 E32/T16 は W=26.56 MiB、op scratch≈8.20 MiB、入出力≈1.95 MiB、合計約37 MiB。余裕分として初回候補の device budget を **2 GiB** として審査。これは実測上限ではなく、pool 膨張、BLAS workspace、ABI、runtime overhead を pre-run/pilot で別途確認するための設計値。ホスト側は生成を chunk 化し、W 全 mirror を持つ場合も W 425 MiB、X 25 MiB、dst 100 MiB、ID 約2 MiB、vectors 約2.12 MiB、FP64 全参照を保持する場合 200 MiB。T=2048 は参照含め約1.06 GiB。I/O 一時コピーを含む host 設計予算 **2 GiB**、GPU 報告と OS RAM/commit は UMA の計数範囲が重なるため別記録。

- 実施は別依頼の個別承認後。対象 op/shape/件数、EXE・DLL・依存 pin、ソース/SDK/driver/boot、単一 gfx1151 と P-MODE Performance、イベント両チャネル、対象プロセスが同時に 1 個、ログの一意な run ID を開始前に照合。backend-op sweep、自動 backend-op、広範 FA の再現は対象に含めない。
- 既存 TG-A0 の事前 RAM/commit 各16 GiB、終了後 30秒窓の3連続回復（それぞれ16 GiB、GPU Dedicated/Shared それぞれ事前値+128 MiB 以内、残留ゼロ）を PP でも下限にする。別の GPU/DXGI budget 確認と fixture 最大割当の事前照合を追加。同期大口割当の監督停止に依存しない。資源計測と stop/recovery の故障注入を先に確認し、RAM 詳細収集と実行中 4 GiB 床を bounded pilot でも有効にする。しきい値/検出遅延/監督終了の証跡が不足する間は実機ゲートを保留。初回は運用者立会い・単発、次 run は監査が完了してから別起動。
- 読取不能・RAM床・commit余裕・GPU 異常・重大イベント・timeout・接続断・回復不良で後続停止し原ログを保全。名前だけで残留 PID を終了せず、PID/Creation FILETIME と実行 ID を照合。再接続時は回収のみ、再試行は運用者判断。Defender/Windows Update を無効化せず、更新中の性能観測は別記。許可済み P-MODE 読取のみ。異常再起動後は健全性確認、boot/GPU binding の更新、ログ監査を別途実施。
- モデル診断 D1/D2 や全層 U の取得は必要となった場合のみ独立タスク。FAST モデルでも物理/runtime 増分上界の未確認、標準ツールの stop 未実装、C3 strict model の HOLD を継承。旧 IQ3 UMA96GB/none の無人再計測は対象外。長文比較の段階では標準 Matrix/Measure と事前計画・通常監視を使う。 [計測ルール](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/automation/BENCHMARK-RULES.md) · [既知の問題](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/automation/KNOWN-ISSUES.md)

### プロファイラー

RGP/RDP の公式資料は Windows 11・HIP・RDNA と現行版の RDNA3.5 APU 対応を示す。このリポジトリにも EVO-X2 の旧 HIP/FA で RGP 2.7.0.32、RDP HIP dispatch range の取得記録がある。**現在の 26300.10075、gfx1151、Adrenalin 26.11.2、TheRock 10.0.0、候補 HIP DLL、実行セッション**での組合せは未適格化。RGP が必要なら、別承認下で最小の安全な fixture と限定 dispatch で kernel 名・API・trace 完了と識別条件を先に確認。RDP 開閉で VRAM clock が異なった歴史記録がある。HIP barrier は driver scheduling/dependency の情報。GPU 全体の idle、明示 sync、実 DRAM byte は有効なカウンターと意味の確認が必要。 [GPUOpen RGP](https://gpuopen.com/rgp/) · [RDP](https://gpuopen.com/manuals/rdp_manual/) · [既存 HIP RGP 記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/R6-HIP-FA-RGP-SURVEY-PORTING-2026-11-11.md)

TheRock の native Windows 対応表は rocprofiler-sdk/rocprofiler-compute を unsupported としており、rocprofv3 の公開導入経路は Linux Core SDK。Windows HIP SDK 公開表の版（7.2）と利用中の TheRock 10.0.0 は別。rocprofv3/rocprof-compute や任意 GPUPerfAPI カウンターを計測の必須条件に置かない。ADLX は資源監視に使用し、通常2秒サンプルを短い kernel 時間や DRAM counter として解釈しない。 [TheRock Windows support](https://github.com/ROCm/TheRock/blob/main/docs/development/windows_support.md) · [ROCprofiler-SDK 導入](https://rocmdocs.amd.com/projects/rocprofiler-sdk/en/latest/install/install.html) · [Windows HIP SDK](https://rocm.docs.amd.com/projects/install-on-windows/en/latest/reference/system-requirements.html)

## BACKLOG とツールの利用判定

台帳の状態は [2026-12-06 BACKLOG](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/docs/evox2/BENCHMARK-AND-MONITORING-BACKLOG-20261206.md) のまま。以下は用途別の利用判断。

| 分類 | ツール、関連 ID と現状 | 必要時の独立修正・範囲 |
|---|---|---|
| そのまま使用可能 | `Invoke-BenchmarkMatrix.ps1 -PlanOnly` は計画展開、`Test-Evox2RuntimeArtifacts` は読取検証。標準 RAM/ADLX は適格化済み環境の観測部品（BL-MEM-05 部分対応、BL-CLK-06/07 OPEN） | 監視と停止の契約は別。ADLX 欠測/鮮度、UMA 課金の扱い、監視対象 PID を記録 |
| 使用前に限定修正 | BL-MEM-01/02/03 OPEN P0、BL-MEM-04 部分対応。Matrix/RAM 詳細に実行中の強制停止がない。C3 strict model は HOLD | PP 専用 worker の予算拒否、4 GiB stop と監視欠測 fail-close、故障注入、PID 解放・イベント証跡を独立タスクで確認。大口 model 割当には別の上界と P0 審査 |
| 使用前に限定修正 | BL-OPS-03 P0 部分対応、BL-OPS-01/02/04 部分対応、BL-OPS-06/07 OPEN、BL-MEM-06 OPEN | 対象を PP worker/監視者に明示、既存 run の上書き防止、起動/回収の一意性、PID 時刻・named event・回復契約を確認。異常再起動 BL-OPS-05 P0 未検証では再開前に運用者が健全性を確認 |
| 使用前に限定修正 | BL-EVT-04 LOCAL_FIX_ONLY、BL-EVT-05/06 OPEN、BL-EVT-07/08 部分対応、BL-EVT-09 P0 未検証 | R2 の汎用 update 44/43 を同窓の 19 だけで許容しない。同一 package/版と順序を確認し、混合 fixture を否定テスト。原カーソルと列・件数の突合、保守的 HOLD、事前更新確認を組み合わせる |
| 既存の個別修正を再利用 | TG-A0 launch/run supervisor、BL-EVT-01/02/03 LOCAL_FIX_ONLY、BL-PSB-01/02/03/04/07 LOCAL_FIX_ONLY | 個別修正を pinned source として採用候補に。SPP/SC15 の厳密条件、PS5.1 Handle と単一 BOM、UTF-8、bounded JSON、DLL pin を維持し、PP への変更差分だけレビュー |
| 既存の個別修正を再利用 | 診断 v2 の event recorder/analyzer（BL-CLK-04 LOCAL_FIX_ONLY、BL-CLK-05 部分対応）。BL-CLK-01/02 部分対応、BL-CLK-03 OPEN | PP 固定 guard/計器予算のみ別改修。負値、PARTIAL、GPU/CPU 計時、時計ドメイン、対応する ADLX/counter freshness を別々に照合 |
| 今回の工程には無関係 | BL-PSB-05/06, BL-AGT-01/03 部分対応、BL-PSB-08, BL-AGT-02/05 OPEN | 共通搬送・環境テンプレート・承認集計・packaging の一括整備は保留。後日必要な箇所のみ個別レビュー |
| 証跡不足により未確認 | RGP/RDP 現構成（BL-CLK-05/06 関連）、BL-AGT-04 OPEN | profile は適格化が通った時だけ補助採用。候補原ログがない比較は公開集計に限定。原ログを要求する replay の代替は固定サニタイズ fixture を別に検討 |

レビューの出口は、通常と診断の .log/CSV、演算ごとの shape・分布、各段階の wall、GPU interval の欠測一覧、数値照合、資源/回復監査を揃え、C3/C2/C4 のどこを先行するか決められる状態。HIP-5A の成果物は設計まで。ここから実機工程は開始しない。
