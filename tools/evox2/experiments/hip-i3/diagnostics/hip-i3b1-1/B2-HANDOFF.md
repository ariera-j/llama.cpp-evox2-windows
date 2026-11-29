# HIP-I3-B2 監督インターフェース

実装対象は将来の Windows 実機監督。標準 Monitor / RamDetail / ADLX、System/Application イベント監査、SSH 親の終了判定と原ログの回収を接続する。汎用 I1/I2 fixture runner にはモデルを渡さない。この仕様はモデルロードを承認しない。

## 1 run の開始条件

1. 認証・SSH・権限・sandbox の既存条件を維持する。複雑な Windows 処理は UTF-8 BOM 付き PowerShell として別ファイル化し、レビュー済みハッシュ、平文 `-File`、予約変数 `$input` 回避。作業対象の実行ファイル、ソース SHA、DLL・SDK・rocBLAS/hipBLASLt tree、参照 JSON、設定ファイル、監視ツール、argv を事前に固定する。実ロードモジュール一覧・パスとハッシュを照合して照合ログを残す。
2. 承認した FAST モデル識別子（既存パス・ファイルサイズ・時刻、変更管理）を参照。パス差し替え、再解析ポイント、他の writer、競合プロセス、GPU idle、OS uptime、BIOS、P-MODE、ページファイル、空きディスク、イベントチャネルの読み取りを検査する。B1 の metadata 名/type/payload/shape 関連検査は内容を識別する一部であり、payload 同一性のハッシュではない。公開 ZIP には原モデルを入れない。
3. run ID を固定し、同一セッションの supervisor が `Local\Evox2I3Load-<32 lowercase hex>` の3イベントを作る。同一 run で3つとも新規、ACL と owner を既存ユーザー内で限定。 `-start` と `-stop` は manual-reset・初期 unsignaled、`-heartbeat` は auto-reset・初期 unsignaled。期限管理は実機側の単調時計で行い、主体は supervisor。設定 JSON にその supervisor PID と Windows FILETIME の開始時刻を書き、閉じてハッシュを固定してから子を起動する。長い処理の最中も外部監督は別に実行する。
4. 子の指示は `evox2-model-load-diag.exe <absolute-model> <absolute-new-jsonl> <absolute-config-json> <absolute-reference-json> <none|mmap|auto> <lease-prefix>`。実行に使う環境変数、DLL ディレクトリ、TheRock ABI を固定する。出力は一意な新規ファイル。driver は `driver_ready` を書き、start までモデルを開かず backend 登録も待つ。supervisor は子の PID、GetProcessTimes creation FILETIME、実行ファイル、stdout/stderr の捕捉、監視の有効サンプルを照合し、heartbeat を1回 set してから start を set する。ERR/欠測や承認不足で起動済みなら stop を set して終了確認する。
5. 起動前から終了回復まで Monitor（2秒候補）、RamDetail（250 ms候補、前3秒・後5秒以上）、ADLX（2,000 ms候補）、イベント監査を重ねる。監視器プロセスの生存に加え、必須項目が有効値を更新している場合だけ heartbeat を維持する。上流 SSH の一時的通信揺れ、子が 4 GiB を切るまでの傾き、async drain／同期の最悪時間を検証し、承認できる具体的期限にする。外部の WDDM adapter 全体・PID dedicated/shared は別列。別 PID の DXGI CurrentUsage は driver 値の代わりにしない。

## 設定 JSON v1

JSON 数値は unsigned 整数。driver にサンプル設定や自動閾値採択を持たせていない。B2 は以下の全キーを受理前に型・範囲・重複キー・ハッシュ検査する。

| キー | 値または承認に使う根拠 |
|---|---|
| `schema` | 1 |
| `expected_effective_mode` | `none` または `mmap`。argv が auto でも実効値1つに固定 |
| `supervisor_pid`, `supervisor_start_100ns` | supervisor 生存ハンドルと一致する Windows PID / creation FILETIME |
| `hip_runtime_version` | TheRock 10.0.0 の承認済み runtime の API 整数値。ファイルバージョン・SDK 表示とは別に B2 で実測固定 |
| `start_ram_bytes`, `end_ram_bytes` | 暫定各 17,179,869,184 B |
| `ram_floor_bytes`, `commit_floor_bytes`, `budget_floor_bytes` | 暫定各 4,294,967,296 B |
| `gpu_physical_bound_bytes` | 1つの GPU arena に伴う host 物理増分の検証済み上界。根拠がなければ要求全量で評価するため UINT64_MAX 相当を明示。暫定の低い見積りは承認根拠にしない |
| `gpu_nonlocal_bound_bytes`, `pinned_nonlocal_bound_bytes` | それぞれの割当に対する DXGI nonlocal 増分の上界。0/0 セグメントに入る見込みが 0 の場合は API 成功、該当 hardware/driver の分離、上界の根拠を独立確認 |
| `wall_ms` | 暫定 900,000 ms。driver 起動からの単調時計、外部 supervisor 独自期限も設定 |
| `heartbeat_ms`, `max_sample_ms` | 観測間隔・max gap／停止余裕から導出し、`0 < max_sample_ms < heartbeat_ms < wall_ms`。最初の start 待ちにも heartbeat_ms を使う |

DXGI と HIP の read-only 取得確認を、B2 の無負荷専用 pre-audit または承認済み probe で行う。別プロセスのサンプルを実ロード child の予算に転用しない。B1 EXE にモデルなし probe 引数はない。B1 がログを出し始めてから GPU/OS 異常や必須の監視欠測があれば B2 が stop を set する。

## 停止・状態照合と原ログ

- SIG や SSH channel の終了を child 終了の証拠にしない。実機 supervisor は upstream コントローラーからの期限付き lease も要求し、SSH 切断・未更新・wall 超過・revocation で次の起動を発行せず、heartbeat を停止して stop を set する。driver は協調点で終了する。規定 grace で戻らなければ当該子の保持済みプロセスハンドルと PID/StartTime を確認してその run の child だけ停止する仕組みを別承認する。Job Object の利用時は既存ジョブとの関係、起動競合、既存 PID の誤停止がないことを mock と非モデル実機で検証する。OS 応答不良の場合は運用者復旧待ち。
- driver の heartbeat event は時刻を含まない。最後に受理した tick を期間制限に使い、期限を過ぎてから pending event を消費しても復活しない。許容期間内でも pending の1通知が古い可能性がある。OS 停滞、blocking HIP/Win32、flush/free 中に (callback) は動かない。実機 supervisor の独立 deadline と up/down 両 lease を停止完了の根拠にする。
- 大きな出力はハッシュ対象のファイルへ。JSONL `schema=1`、連番 `seq`、Windows UTC FILETIME（100ns）、Windows boot-relative `ticks_ms`。主な kind は `limits`、`driver_ready`、`runtime`、`module`、`model_params`、`gguf_count`、`gguf_tensor`、`planned_tensor`、`sample`、`tensor`、`model_freed`、`backend_free`、`driver_end`。 `error`、`stopped`、未完／重複行、kind/phase 不整合は成功扱いしない。driver の出力コード 0 はドライバ内の完了。プロセス終了値、原ログ、独立監督が全て揃った後に `audit.py` を実行して placement 結果を確定する。
- System/Application の開始・終了カーソルと run 中の新規 Display / GPU driver / WHEA / BugCheck / resource exhaustion を取得。重大 GPU エラーは stdout/stderr 両方と event を見る。WER は発生時刻と既存再処理を区別。アクセス拒否・取得不能・カーソル巻戻りを0件にしない。P-MODE/OS 同一性・残留 PID・後続停止状況・空きRAM・commit と dedicated の開始差（暫定各4 GiBまで）、shared/budget、RamDetail 128 MiB 基準を監査する。driver の終了時 DXGI 値は child 内で、プロセスが消えた後の GPU/物理監視とは別の測定。
- 全 JSONL、stdout/stderr、監視原ファイル、事前・終了条件、設定、hash、終了コードを生バイトで保全し、回収時は両端 SHA-256 と件数を照合する。ドライバの JSONL はアドレスを出力しない。既存 runtime ログは原本を制限された領域に保全し、公開版には機器パスやアドレス等を含めない。生ログの加工版を原本と同じハッシュ扱いにしない。
- mock 候補は正常・start 前失効・親 PID 再利用・イベント種別/時刻ずれ・partial JSONL・raw log hash 不一致・OS イベント・監視欠測・heartbeat/SSH 切断・race・停止/同期 hang・誤った子ハンドル・回復失敗。OS major error 時の停止経路は mock と非モデル故障注入で確認する。

FAST 内部 host staging 直接 API の数値・配置正負例は別工程。ロード時の I/O staging の観測は直接 API テストに代わらない。


## B1-1 独立判定と総合判定

B2 は承認済みの設定 JSON、モデルパス、要求ロード方式を外部記録から渡す。ログ自身から承認値を採用しない。参照 JSON は CLI が固定 SHA-256 を確認する。

```text
python3 audit.py <driver-jsonl> <fast-reference.json> <new-audit.json> --config-json <approved-config.json> --model <approved-absolute-model-path> --load-mode <approved-mode>
```

`PLACEMENT_PASS` は、指定した承認値に対する driver ログの配置・予算・状態遷移の整合を示す。 `checks.lease` は driver の自己申告の一部で、監督の稼働・切断時停止・有効監視を単独で証明しない。B2 は supervisor/child の実 PID と StartTime、start/stop/heartbeat、外部監視の欠測、System/Application、実終了コード、OS と資源回復、承認済みファイルのハッシュを各原ログと照合して総合ロード PASS を決める。監督側で確認が取れない場合は HOLD。

## 通常版 h3n とのロード条件照合

以下の CLI 対応を累積 SHA の `common/arg.cpp` と `common/common.cpp` で静的に確認した。h3n 実バイナリでの受理・実効値は次工程で照合する。条件はロード部の比較用。通常版の実モデルロードと推論は別途承認する。

| 項目 | 診断版の固定条件 | 通常版 CLI で揃える条件 |
|---|---|---|
| device / layers | ROCm0のみ、999 | `--device ROCm0 --gpu-layers 999` |
| split | none、main GPU 0、tensor_split NULL | `--split-mode none --main-gpu 0`、tensor split 指定なし |
| host 候補 | `no_host=true` | `--no-host`。入力を pageable CPU または mmap の CPU_Mapped として監査する条件を維持 |
| extra buft | true | `--repack`（関連環境値も照合） |
| lazy / fit | off / off | `--lazy-mode off --fit off` |
| MTP | `load_mtp=false` | `--spec-type none`。draft/MTP なし、実効 `load_mtp=false` を確認 |
| load mode | 初回候補は明示 none | `--load-mode none`、起動ログの実効値も確認 |
| overrides / tensor 検査 | tensor / KV override なし、check_tensors off | `--override-tensor`、`--override-kv`、`--check-tensors` の指定なしと実効値を確認 |
| loader の外 | 診断 driver はモデル load/free のみ | CLI の context、KV、warmup、eval を別区間として記録 |

## 物理増分上界の未確定時

GPU arena は 92,951,820,544 B。HIP-I2 の物理空き約24.97 GiBを参考に要求全量を今の提案床と合わせて評価すると、割当前で拒否される。増分上界の根拠が不足している間は full charge と HOLD を維持する。BIOS UMA 96 GB だけで host 増分をゼロとすること、Vulkan の過去値だけで HIP 上界を固定すること、無負荷 pre-audit だけで割当増分を確定すること、実モデルを通すための停止床・予算上界の緩和は不可。過去計測で上界が得られない場合は、次工程で規模を限定した割当試験を別承認として検討する。
