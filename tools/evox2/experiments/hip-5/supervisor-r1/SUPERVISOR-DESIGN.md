# PP-A0 単発監督設計

`run_pp.py` は一度に1本を監督する。 `supervisor.py` は時刻・所有権・安全判定の状態機械、`events.py` は R2 由来の分類と厳密な delta 監査。 `qualify` は固定の無害な Python 子プロセスと合成観測に限る。 `live` は Windows の PP-A0 契約。実機採用の前に Windows adapter とモニターを適格化する。

## 再利用と差分

| 参照部品 | 今回の利用 |
|---|---|
| HIP-I3 C3 Gate `fresh` / `violation` / stop latch / owned-child force と exit-confirm | capture 時刻による上限比較、lease 5 秒、RAM freshness 1 秒、GPU/event 4.5 秒、5 秒の終了確認を PP 用へ移植。PP worker は協調 stop event を持たないため latch 後は直ちに元の process handle を使う。モデル向け段階 handshake、named event による start、READY 待機は PP には適用できない |
| HIP-I3 C3 live adapter の PID/FILETIME、両チャネル cursor、連続 recovery 観測 | PP の stdout identity と native handle へ対応。250 ms RAM と外側 carry の `gpu/events/presence` に置換。既存のモデル専用 evidence schema、PID WDDM model allocation gate は無害な子プロセスと PP-A0 でそのまま使えない |
| `Monitor-Evox2RamDetail.ps1` | `GetPerformanceInfo` のページ数×ページサイズを Windows 専用 native RAM thread に移植し、捕捉時刻、available、commit、limit を記録。稼働中は pipe からの RAM フレームで置換できない |
| HIP-4C-4-R2 `Get-EventDelta` / `Get-Evox2AllowedAppReason` | PowerShell 5.1 の有界両チャネル collector と厳密 application 判定を移植。Defender の「同じ窓に 19」条件は 44→43→19 のパッケージ・版・相関による判定へ変更 |
| TG-A0 の h3n staging と .Handle | PP-A0 の 261 固定 runtime pin と build pin、パス突合。Python `Popen` の Windows 元ハンドルを採用し、PS の `Start-Process` は使用しない |
| PP-A0 plan/worker audit | `config_args`、`validate_plan`、`audit` を直接利用。上限超過割合と mismatch 数の矛盾拒否を1条件追加 |

[HIP-I3 候補](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-i3/supervisor/hip-i3b1-2e-a/candidate-overlay) · [HIP-4 launchers](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-4/launchers)

## 受付、停止、回復

- 外から確定した SHA-256 で capsule を照合する。approved plan の固定 argv と、通常 h3n の 11 DLL・250 データ、EXE・import lib 2 本・固定ヘッダ 3 本を照合する。ファイルや stage の状態を実行中に変えないこと、および読み取り観測プロセスの実体を信頼できることは監督の運用前提。runtime directory は EXE と pin にあるファイルのみ。Windows の実効モジュールパス evidence を PID/FILETIME と突合する。実機固有 EXE/import lib hash、PATH と HIP/ROCm/BLAS の検索環境、boot/GPU は承認入力として取得する。
- root は絶対 canonical path。run-ID directory と root 共通 admission lock を排他作成。worker の `worker/<run-id>` は起動時まで未作成。HOLD/未確認の場合に lock を保全する。正常または確定性能外乱で安全回復を確認できた場合に限り自分の lock を解除する。recover は outcome または進行中・未確認を返す読み取り専用操作。繰返し開始や自動ロック解除の操作はない。
- 前段で空き RAM と commit 余裕を各 `max(16 GiB, 4 GiB + charge)` とする。charge は同時に OS commit に載る保守的な設計見積りとして host/device 要求量を加算する。これは実測 UMA counters の合算ではない。DXGI local segment の budget−usage と HIP free は個別に device_required 以上。arena、pool/BLAS/runtime reserve は計画由来としてログと承認に保持する。空き値、同時実行、名前付き event、P-MODE/boot/GPU binding、cursor を spawn 前に確認する。
- worker には監督内の単一 spawn から作った process handle を保持する。PID、Creation FILETIME、PPID、固定 run ID/index を突合し、開始マーカー、phase 順を保存する。Windows では GetProcessTimes と process basic information を使用。メタデータ取得に失敗した場合は元の CreateProcess handle だけで停止を試み、解放は未確認として HOLD を残す。
- 最初の有効な Available RAM <4 GiB、commit 余裕 <4 GiB、GPU budget 枯渇、重大/不明イベント、監視停止・欠測、timeout、接続 EOF または lease 失効で latch。名前でプロセスを検索して止める処理はない。 `stop_latch` の capture と受信時刻、要求、return code、release、遅延を個別に記録する。同期 GPU 割当の途中停止は未保証。
- 終了後は 30 秒内、間隔 2.5 秒以上の3連続、合計 5 秒以上で回復を確認する。HIP-I3 の連続観測5秒と 5B-1 の30秒/3回を両立させた。RAM/commit 各16 GiB、GPU dedicated/shared は開始時 +128 MiB以内、対象と監視の残留と named event はゼロ。boot、P-MODE、両 cursor、tail event を併せて確認する。短い Windows pilot も証跡不足なら HOLD。数値 PASS、性能外乱、安全回復は別々の証跡。
- worker の stdout/stderr を元バイトで保存する。観測 raw と分類 journal は別保存、outcome は排他作成。stop 中に監視が切れた場合も元 latch を保持する。post の最終確認から worker の大きな CPU 監査に移る前に観測窓を閉じ、保全した result と突き合わせる。

## 観測パイプの契約

すべて1行 UTF-8 JSON、1行は最大 1 MiB。信頼した同じホスト上の adapter だけが標準入力に書く。 `capture` は Python `monotonic_ns() // 1000000` と同じ Windows QPC 軸へ正規化した source capture ms。UTC は worker マーカーやイベントの証跡用。欠測の代替値にはゼロを送らず、`monitor_stop` または欠測のままにする。live の RAM は内部取得で、外部からの合成 RAM は qualify でだけ使う。

| `kind` | 必須フィールド |
|---|---|
| lease | capture。既存 C3 の1秒更新／5秒 expiry を採用。ローカル pipe EOF で即 latch |
| ram | capture, available, commit, limit（bytes）。live は native thread |
| gpu | capture, boot, adapter, segment, pmode, budget, usage, hip_free, dedicated, shared。segment=local。LUID/BDF と boot を資格審査済み観測元で識別 |
| events | capture, channels。System/Application 各 before, after, oldest, status, count, records。record は channel, record, provider, id, level, message, utc_ms, package, version, correlation。提供できる raw XML を `xml` に保全 |
| presence | capture, competitors, named_events。対象/落ちた監視の残留と競合、照合不能なオブジェクトも非空で表す。監督の native RAM thread 自体は外部残留監視として数えない |
| image_evidence | pid, filetime, runtime_modules。実効ロードを既存のモジュール観測で取得。runtime_modules は対象の GGML/HIP/BLAS closure のみで、stage 内 pin と同一パス |
| start / finish / monitor_stop | start は1回。finish は解放と回復サンプルが揃ってから。監視消失は monitor_stop と source/error を記録 |

`Read-PpEventDelta.ps1` は2チャネルの raw XML、RecordID、構造化した version/package/correlation から event frame を生成する。汎用 44 で package/版が取れない場合は相関不能として HOLD。別 KB・重複・gap・roll/reset・取得失敗を見逃して成功にしない。照合できた Defender 三連は perf_disturbance として保全する。`Read-PpPresence.ps1` は承認済みの対象名の列挙と指定 named event の OpenEventW 読取りを行い、存在確認不能をエラーにする。これら collector と既存 HIP-I3 の live GPU/存在観測の配線、native adapter の実効 DLL 監査は Windows 実証が必要で、この成果物の `live` は資格確認済みの外部観測プロデューサーを要求する。

## Capsule とコマンド

live capsule の keys は `run_id`, `process_index`, `source_sha`, `plan`（5B-1 の plan/schedules 全体）, `executable`, `argv`, `build_pins`, `runtime_env`, `weights_hash`, `activation_hash`, `binding`, `event_cursors`, `wall_ms`。build_pins は `exe`, `ggml.lib`, `ggml-base.lib`, `ggml.h`, `ggml-backend.h`, `ggml-alloc.h` を key とし、各 path, bytes, sha256 を記載する。runtime_env は PATH, HIP_PATH, ROCM_PATH, HIP_DEVICE_LIB_PATH, ROCBLAS_TENSILE_LIBPATH, HIPBLASLT_TENSILE_LIBPATH の起動環境値、未設定は null。binding は boot, adapter, segment, pmode。event_cursors は両チャネルの起動前に取った RecordID。wall_ms 上限 60,000。コマンド `python -B run_pp.py check <absolute-root> <capsule> --approval-sha256 <approved-hash>` は起動せず照合する。 `live` には同じ argv と上記 pipe を接続する。 `recover <absolute-root> <run-id>` は対象の outcome を読む。実機での `live` は後続の別承認が必要。

## R1 回復判定

RAM・commit、GPU、presence の各新規観測を受けた時点で回復条件を確認する。不良値は、presence や他の観測の到着を待たずに連続成功を取り消す。正常値の加算だけに2.5秒間隔と観測マーカーの更新を適用する。不良値の capture より新しい全ソースが揃ってから数え直す。回復は解放後30秒内の3連続と5秒以上を維持する。

postflight の Available RAM または commit 余裕 <4 GiB は HOLD。4 GiB ちょうどは安全床ラッチを発動しないが、16 GiB の回復条件を満たさない。GPU budget 枯渇、監視欠測、イベント異常も HOLD とする。既に終了した worker の handle に停止を再要求せず、解放と最初の停止理由を保全する。

finish で最新の RAM/GPU/イベント capture と、それら以上に新しく freshness を満たす presence を照合する。presence は既存 RAM freshness と同じ1秒の窓で判定する。イベントは未解決の更新相関を含めて閉じ、判定と capture/cursor を journal に固定する。worker audit はこの閉鎖後に実施する。audit 中に回復窓を開き直さず、後着フレームを閉じた証跡に反映しない。短命試験で capture の末尾が揃わない場合は HOLD とし、Windows での cadence の適格化に残す。
