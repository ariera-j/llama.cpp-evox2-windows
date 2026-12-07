# PP-A0 R1 接続設計

## 入口と所有権

`live/connect.py <absolute-run-root> <capsule.json> <connection.json> --approval-sha256 <capsule-sha> --connection-sha256 <connection-sha>` は Windows の同一ホスト上で使う。実機入力は B3/3C の個別承認で作成する。両 JSON の完全な生バイトに対するハッシュを外から指定する。R1 `approved` と `live` が固定 argv、source SHA、261 runtime 項目（DLL 11、gfx1151 data 250）、EXE、import lib 2、固定ヘッダ3、PATH と HIP/ROCm/BLAS 環境を確認する。R1 が runtime tree 内の一覧外ファイルを拒否し、PP-A0 を EXE 所在ディレクトリで起動する。stage への書込み主体を管理し、承認から監査までファイル変更を防ぐことは運用前提。connection のログディレクトリも排他的に作成する。

| connection JSON のキー | 内容 |
|---|---|
| `capsule_sha256` | 別承認した capsule の SHA-256 |
| `powershell`, `probe`, `boot_qualification` | 各 `{path, bytes, sha256}`。canonical 絶対パス。probe は B1-2C Phase 1 の既存 EXE |
| `standard`, `source_pins` | 同梱 standard の絶対パス。3 psm1 と probe 隣接 3 DLL の `{path, bytes, sha256}` 配列 |
| `hardware` | `{luid: [signed_high, unsigned_low], bdf, probe_hip_path}`。BDF は小文字の domain:bus:device.function |
| `event_names` | 承認済み named event 名の配列。名前の scope を明示 |
| `required_modules` | import/load closure の承認済み DLL basename 配列。GGML 3種、AMD HIP、hipBLAS、rocBLAS は必須集合。追加 HIP/BLAS の import・遅延ロードを B5 で精査 |

`boot_qualification` JSON の `binding` と `hardware` は capsule/connection と同値。binding の boot は Kernel-General 12 StartTime の十進 FILETIME 文字列。 `wddm_physical_adapters=1` と `wddm_bdf`、`setupapi_bdf`、`hip_bdf` は現bootの原証跡から記入し、`probe_sha256` は実ファイルと一致させる。 `read_only_repeated_probe_approved` は反復読取りの許可と実測評価を得たときだけ true。既存の B1-2C 静的 EXE 指紋と 3 HIP DLL の公開 pin をコードで照合する。既存 C3 の binding 原本、boot qualification raw/exit、PDH、P-MODE と併せて承認する。JSON の要約だけで原証跡を置換しない。

## 収集と時刻

- Presence は1プロセスで Add-Type を初期化し、1リクエストずつ連番で受ける。4 KiB 上限、出力は BOM なし UTF-8 JSON 1行、最大1 MiB。対象名と named event を照会し、OpenEvent の「存在なし」以外の失敗はエラー。開始 capture と終了 QPC、受信 QPC、capture 間隔、受信 age を記録する。250 ms は予定 cadence。1秒は freshness。期限内に戻ったサンプルでも250 ms周期の証明にはならない。
- PS Stopwatch/QPC と Python monotonic で ms 切り捨てを使用。古いサンプルの置換や時刻の更新は行わない。GPU host は PDH UTC を QPC 取得区間に照合し、暫定100 msの UTC bracket 許容幅と時計不連続チェックを適用。ADLX の旧 68 ms 契約は変えない。接続の有界応答タイムアウトは presence/module 900 ms、GPU/event 3秒、受信・送信待ち各250 ms。R1既存の freshness は RAM/presence 1秒、GPU/event 4.5秒。
- GPU は同時期に B1-2C EXE と常駐 host reader を各1回要求。EXE の起動直前から JSON EOF までを保守的な取得区間とし、内部 API 個別の厳密時刻は不明。host は QPC で包み、bootを前後、P-MODEを既存 Method 2、同じLUIDの WDDM `phys_0` Dedicated/Shared を読む。全取得区間の幅が1,000 ms以内かつ各元の capture が前回より新しいときだけ、最古の capture を R1 に送る。DXGI local query、LUID/BDF、HIP device 0、gfx1151、DLL、D3D12 node count、WDDMの物理単一性を照合する。
- DXGI `Budget-CurrentUsage` の CurrentUsage は DXGI 呼出し元である probe の値。HIP free は probe の既定 device に対する `hipMemGetInfo` で、PP-A0 worker のコンテキスト内残量と同一にはできない。B1-2C では HIP 初期化による実メモリ変化を観測。D3D12 device 作成と HIP 初期化を含む元 EXE の反復は、観測自体が負荷・予算・回復に影響し得る。WDDM Dedicated/Shared は同一adapterの観測。OS Available RAM と commit 余裕はR1のnative `GetPerformanceInfo`。5系統を個別に扱い、UMA重複を合算しない。B3でこの観測源がPP-A0の事前ゲートに適切か判断し、代替が必要なら別レビュー。
- module census は R1 の `worker_bound` PID/Creation FILETIME で限定し、保持した `.Handle` の終了を確認する。読み取った GGML/HIP/BLAS 系パスを h3n pin の内側に限定する。 `backend_setup`/起動直後の不揃いは中間状態。既存 `validate` marker（dispatch 後、teardown 前）を監督が処理した後に開始し、必須集合が揃った snapshot だけを image evidence として一回供給する。R1 が最後に worker 結果、PID/FILETIME、パスと照合する。検証はその時点のロード集合に限られ、全ロード履歴、既に unload 済みの DLL、初期化中に観測できなかったパスは保証しない。未知の closure や短命 worker で window が足りないときは HOLD。

## 単発と回復の境界

R1のnative RAM と他の新鮮な観測が揃ってから最初の lease と start を順に送る。1秒更新、5秒expiry。presence、GPU、event、native RAM の各生存・鮮度を確認する。バッファの上限、欠測、部分JSON、異常データ、producer停止、EOF、失効は STOP/HOLD。GPU/event の取得は別子プロセス、pipeの読書きは別スレッド。親の取得が止まっても R1 は native RAM、4 GiB床、lease、停止とowned process handleを独立評価する。R1の16 GiB開始ゲート、RAM/commit charge、30秒回復窓、連続3回と2.5秒以上間隔、admission lock、raw stdout/stderr を継承する。接続側から live RAM を送信する経路はない。自動再起動・再接続・再実行を設けない。

1. R1の worker exit/release 後も RAM と外部観測を継続する。R1の recovery journal で3連続を確認する。異常値等でR1が streakを取消した場合はtailの起点も廃棄する。
2. 3回目の journal tick より後に採取した GPU と両チャネル event の新規差分を送る。その受信と、R1 が raw journal に出した最新RAM captureを確認する。
3. 終端 GPU/event の受信より前の presence は使わない。最終 presence は最新RAM capture以上で、占有なし、named eventなし。外部tail要求が残らず、producerが生存している条件でのみ finish を送る。
4. live の native RAM は容量8の専用メールボックスで連番を持つ。producer は同一 mutex 内で GetPerformanceInfo、capture と連番付与、非ブロッキングの公開まで進める。取得失敗も同じ連番で保存し、満杯時は最後の1件と異常を記録して停止する。通常の監督ループは mutex を待たない。finish の同期待ちは100 msまたは30秒回復窓の残りの短い方。
5. finish は mutex 内で未処理観測をhigh-waterまで消化する。4 GiB床や取得失敗はHOLD。16 GiB回復条件を下回る値はstreakを取り消す。新しい正常RAMでpresenceが古くなった場合も `finish_deferred` を記録する。接続は指定tickより後のGPU・eventと、その受信より後のpresenceを取り直す。必要時は回復3連続を数え直し、元の30秒窓で終える。
6. 未処理RAMがなく、条件が成立した状態で `NativeRam.closed` を同じmutex内で設定する操作が線形化点。新たなAPI呼出しはこの点より後に始まらない。監督のイベント終端分類とCPU auditはその後に行う。先に取り込んだ異常、欠番・重複、producer停止、mutexタイムアウトはHOLD。capture時刻は取得時のまま使う。
7. R1終了、worker解放、外部observerのクリーンな解放を確認し、接続outcomeを保存してから接続lockを解除する。期限内に終了しない owned observer は元ハンドルから停止を試み、接続はHOLDとする。R1自体の終了未確認時は元worker handleを保持するR1への強制終了を避ける。

### 接続排他

`pp-a0-connection.lock` はrun-root全体で排他的に作成し、外部observer起動に先行する。既存R1 `pp-a0-admission.lock` は続いてR1が取得し、子のアドミッション・解放判定を担当する。接続lockにはrun-ID、PID、開始同一性（Windows Creation FILETIME、Linux試験はboot IDと開始tick）、UTC作成時刻、世代tokenを保存する。管理下R1は親PID、run-ID、tokenを照合する。修正版R1へのstandalone入場は接続lockがある間拒否し、admission作成後も交差競合を再確認する。

解除にはR1の成功とworker解放、observer全件のexit 0・強制停止なし、R1 admission解放、接続outcomeの排他保存、lockのファイル同一性と内容一致を要する。異常時はlockを保全する。解除操作の失敗は `lock-release-hold.json` を保存し、直前に保全した安全判定を接続成功として扱わない。 `recover` はR1の既存結果だけを読むため、接続の結果は `<run-id>.connection/outcome.json` と `lock-release-hold.json`、rootのlockを照合する。同一rootで旧コードを混用する環境や、別主体によるlockファイルの変更は運用の対象外。

### 実効 DLL 観測に残る限界

外部 census が `validate` から終了までの実効DLLを捕まえられなければ、C3の既存 `driver_ready`→named start gate と固定PIDのmodule列挙を参考とする。最小案は、PP-A0の全対象DLLロード後、teardown前に現在プロセスの実効module set、PID、FILETIME、QPCを1回だけ証跡化する承認付き診断モード。必要な場合だけ bounded ACK で停止延長し、ACK待ちは計測区間外に置く。出力・module列挙・待機がプロセスwall timeを増やすため、通常性能条件への影響を測る。通常性能モードは変更承認と比較前に採用しない。この工程では worker を変更していない。
