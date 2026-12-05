# Windows 引き継ぎ

**独立レビュー待ち。実機実行は未承認。** 次工程の実行対象は、同一 boot の固定 B1-2C EXE の 64 MiB 単一割当、保持 5 秒、GPU 演算なし。現在の model exit 3 / HOLD と全量課金を維持する。独立レビューが実行前に確認する上限と停止条件は以下のとおり。

## 配置と証拠確認

1. 別承認後、最初の実機セッションで boot `134408486585000000`、P-MODE Performance（MethodId 2）、両イベントカーソル連続性、駐留プロセスなし、ACL/reparse、保護対象を読み取り照合する。前工程後の重大イベント・firmware/driver/runtime/boot の変化、または権限不足があれば停止し、同一条件の資格を取り直す。binding/ADLX 原置場は `C:\llama-build\automation\hip-i3c3-b3\standard`。前者は SHA `bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8`、後者は `485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78`。この原本を直接読み、C3-D と R4B-2 に保存された binding は replay にだけ使う。
2. 固定 B-5 監督と B1-2C 既存 bridge に `candidate-overlay/` を適用したテンポラリ tree を ThinkPad で照合する。新規 `C:\llama-build\automation\hip-i3c3-b12da` と `C:\llama-build\_logs\codex\hip-i3c3-b12da` を使用する。原 B-5、w68、h3n/h3t、製品は別パス。 `WINDOWS-PINS.tsv` の厳密な 31 pin 集合を照合し、足りないファイルを既存 B-5 の別版で代用しない。PowerShell 5.1 の構文パーサーで候補・標準モジュールを検査する。ファイルが既にある、部分転送、SHA 不一致、ACL/reparse 逸脱なら停止。Python EXE/DLL は C3-D の固定 pin を使用する。
3. 既存 `C:\llama-build\_logs\codex\b1-2c-limited-probe\evox2-limited-gpu-probe.exe` の実サイズと SHA を併記して独立確認する。B1-2C summary は 186,368 B / `7bba9042027e3a814abfb8cf841a88591896beb3ab191fe7dc41532057944200`、本文の 194,048 B と不一致。この候補は summary の組を使用する。結果が異なる、由来が確認できない、EXE/DLL SHA や DLL inventory が不一致なら中止。3 HIP DLL を同じ EXE ディレクトリで照合し、既存物の取り替えは別承認。Phase 1 の同一 boot、同一 HIP SHA、`gfx1151 / ROCm0 / 71526333 / 0000:c5:00.0 / node_count 1` を読み取り結果と対応付ける。probe child も allocation 前に D3D12 node/BDF/arch を検査する。
4. `LIMITED-CAPSULE-TEMPLATE.json` に新規 32 桁小文字 hex の run ID と実際の expiry（Unix UTC 秒）を設定する。1 run の上限と `scope=limited-gpu-probe`、`profile=limited-gpu-64mib`、`fault=none` を確認する。受領した承認済み JSON 原バイトを `approvals\<run-id>.json` に同一 SHA で配置。設定テンプレートは承認として使えない。

## 承認後の 1 回の実行と独立回収

ThinkPad の照合済み候補ディレクトリから実行する。controller が既存 B-5 wrapper と同じ PowerShell 5.1 引数、固定 SSH 設定の challenge/renew を使う。前段階の回復を確認してから次へ進む。並列実行や自動再試行は行わない。

```text
python3 -I -B run_hip_i3_load.py limited-gpu-64mib --approval ABS_APPROVED_JSON --approval-sha SHA256 --out-root ABS_LOCAL_OUT
python3 -I -B run_hip_i3_load.py recover --approval ABS_APPROVED_JSON --approval-sha SHA256 --out-root ABS_LOCAL_OUT
```

回収は final manifest を受領済みの run に対し、別承認の非実行 SCP と replay で行う。transport が切れた場合は、再起動・再試行せず、運用者が固定 RunId の manifest、PID/creation、回復とイベントを読み取り確認する。回復が未確認の run は FAIL/UNCONFIRMED として保全する。

## 開始、保持、停止、完了

- **開始**。既存 B-5 の pre audit と host/RAM/ADLX/events の前観測、lease、名前付きイベントを要求。B-5 の RAM 前観測と ADLX 前観測は各3秒以上。待機 child を OS handle で照合し、`probe_ready` は PID/creation FILETIME、サイズ、ticks を検査。PID RAM サンプルを含む全ての開始必須監視が新鮮で、開始床 16 GiB、および RAM/commit 全量課金を満たした後に heartbeat → start を送る。stdout は新規ファイルへ書き、短い最初の行と allocation record はキャンセル可能な別 worker で読む。
- **割当待ちと保持**。開始前の PID GPU 欠測は数値に変換しない。子の `post_alloc` 確認後に B-5 Target PDH 観測を接続し、start から 4,500 ms 内に有効な PID GPU サンプルを要求する。B-5 の QPC / GetTickCount64 / UTC の anchor、ADLX timestamp の boot tick 契約と freshness を再利用。対象 PID、creation FILETIME、LUID、`phys_0`、両 `Dedicated Usage` / `Shared Usage`、状態 0/1、重複無し、正の合計、保持区間のサンプルを求める。ワイルドカードは採取用で、適格判定は raw path。PID worker の起動または観測が間に合わなければ FAIL。固定 EXE の 5 秒 hold を延長して埋め合わせない。
- **期限・停止**。Windows 内は wall 30 s、ready 4.5 s、challenge 5 s/renew 1 s、heartbeat 250 ms（消失 5 s）、RAM/PID RAM 鮮度 1 s、PDH/ADLX/events は各 B-5 既定境界。保持中の RAM 4 GiB、commit 4 GiB を下回ったサンプル、監視停止、identity/clock 逸脱、重大イベント、切断/lease失効、wall を独立に停止条件とする。既存 B-5 の stop event、5 s grace、同一 held identity の強制終了、追加5 s の確認を使用。ブロックした HIP API は child が直ちに stop を処理できないことがある。不正常終了や回復不良の場合は子・監視残留、named events、イベント連続性、資源回復を運用者が確認するまで HOLD。
- **正常完了**。割当・解放の各 status=0、consumer count、child exit 0、保持内 PID GPU 証拠、RAM/host/ADLX の前後回復（終了後5秒以上、B-5 各許容値）、イベント無障害と範囲連続性、held worker 清掃、named events 解放を全て独立 replay で要求。ADLX は既存引数 `--duration 65 --interval-ms 2000 --gpu-index 0 --emit-pci-instance --output <run-dir>\adlx.csv`。replay の限定判定は `LIVE_LIMITED_GPU_PASS`。既存 `live-strict` の開始前 PID GPU 必須条件と判定を保持する。候補は Windows の実行タイミングと live WDDM インスタンスをこの工程で初めて検証する。
