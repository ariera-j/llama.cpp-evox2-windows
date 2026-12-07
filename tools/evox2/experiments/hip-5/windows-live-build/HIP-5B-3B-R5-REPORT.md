# HIP-5B-3B-R5

**B1 PASS、B2 HOLD。** SCP で配置する診断経路を確立し、回復、高精度 reader の Windows 対照、非 CIM 全体 preflight を完了した。B2 は freshness を満たしたが、250 ms の周期目標を超えたため、その後の GPU probe を起動せず停止した。

| 工程 | 判定 | 実測・検証 |
|---|---|---|
| B0 | PASS | R4 ZIP内部45/45と固定3 ref が一致。R2 8件、R3 16件、R4 19件、R5 11件のオフライン試験PASS |
| 回復 | PASS | boot RecordID 71899、P-MODE Performance / Method 2、Available 25.66 GiB、commit余裕120.03 GiB。旧3 PID・競合・調査対象の event/lock・新規重大イベントは各0件。System/Application cursor 72159/47199 |
| B1a-2 | PASS | 試験子 PID 12756 / PPID 17660、Creation FILETIME 134410335734038779。元 handle と再取得の一致、exit 0、元 handle 閉鎖、終了後不在を確認 |
| B1b・B1c | PASS | Radeon 8060S / driver 32.0.32029.2010 / UMA 96 GiB。Python 3.14.9 x64、TheRock 10.0.0、AMD Clang 23.0.0git、MSVC 14.44.35207、SDK 10.0.26100.0、gfx1151、h3n・固定製品の基準SHAを照合。診断および B2 stage の転送後ハッシュ各3/3、PS5.1 parser一致 |
| B2 | HOLD | 32サンプル、欠測0。capture 間隔 p95 252 ms、最大262 ms、1秒 freshness PASS。全 observer・試験子解放、named event 解放、後続重大イベント0 |
| B3-1・B3-2、B4～B6 | SKIP | GPU probe 0回、Windows live 接続・runtime/ABI・独立 EXE 未実施 |

[回復](evidence/Recovery/decision.json) · [高精度対照](evidence/Contrast/decision.json) · [全体 preflight](evidence/Preflight/decision.json) · [B2](evidence/b2-log/decision.json)

高精度 reader の native 走査は 10.2464 / 7.0755 / 8.2701 ms（baseline / contrast / post）。子の終了待ちは 3,014.4454 ms。診断ディレクトリは C:/llama-build/automation/d53r5a、B2 の新規 stage は C:/llama-build/automation/p53r5。保存した raw JSON と SCP 回収後の判定、SSH 応答を照合した。

| B2 項目 | min | p50 | p95 | max |
|---|---:|---:|---:|---:|
| acquisition duration (ms) | 4 | 5 | 18 | 39 |
| capture → 受信 age (ms) | 4 | 6 | 18 | 41 |
| capture 間隔 (ms) | 238 | 250 | 252 | 262 |

今回の判定実装では、既存の250 ms目標に対して全 interval が250 ms以下を PASS とした。31区間中9区間が超過し、p95 も目標を超えた。受信と capture を保全している。周期の設計を見直す場合も、1秒 freshness との個別判定を維持する。Windows observer は明示 shutdown と別の EOF 対照で各 exit 0、pipe EOF、元 handle 解放を確認。受信 timeout は EOF 対照でリクエストを送らず、40 ms の受信待ちを空のまま満了させた試験。試験子は Windows 既存 ping.exe の隔離コピーに固定ループバック argv を与えた2プロセス。同名別 PID の重なりと FILETIME、各 exit 0、終了後の不在を確認。named event は試験で所有・解放し、終了後の不在を確認。 [32フレーム](evidence/presence-results/samples.jsonl)

SSH 8件、SCP 6件、判定 HOLD 1件、再試行0件、手動承認要求は共有配置1件だけ。PP-A0 GPU演算、明示GPU割当、モデルロード、GitHub書き込み、権限変更は各0件。旧 HOLD 記録を保持し、3C へ移行していない。
