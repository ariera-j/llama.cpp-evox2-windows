# HIP-5B-3B-R3 高精度 run の SSH タイムアウト：独立原因調査（Antigravity）

- 作成：2026-12-06 JST、Antigravity（Claude Opus 5.5 Medium）
- 調査対象：`/srv/evox2-handover/HIP-5B-3B-R3-WINDOWS-LIVE-BUILD-REVIEW-20261206.zip`（作業コピー `import/`、展開先 `x/`）
- 参照リポジトリ：`rules-main` HEAD `3a49cad66f5e74b0e0199a852da879e1cff8504e`（指定 SHA と一致）
- EVO-X2 への SSH/SCP：0 件。製品・監督ツールの変更：0 件。

---

## 0. 結論の要約

1. **SSH タイムアウトは時計切替（coarse→precise）とは別原因である可能性が高い。** 0 byte だった stdout の最初の行 `PARSED_ASCII_BODY` は、変更された Python 本文に処理が届く前に、変更のない第1本文（docs 照合）の検証直後に出力される。さらに Python 側では、診断 run でも `GetSystemTimePreciseAsFileTime` を全 `clocks()` 呼び出しで既に実行していた。変更されたのは比較の閾値1か所だけで、呼び出す API も制御フローも同一である（§3.1）。
2. **最有力仮説は「リモート側の `[Console]::In.ReadToEnd()` が stdin の EOF を受け取れず待ち続けた」こと（H1）。** このプロジェクトでは過去に同じハングを記録しており、1行 base64 の `ReadLine` 方式で回避した前例がある（HIP-2E-3A）。R3 の「既存の平文 PowerShell stdin 呼び出し」は、この回避策を使わない経路と判断できる。
3. ただし **確定ではない。** 実際の SSH コマンド行・ローカル側の捕捉方法・両 run の時刻が ZIP に含まれていない。リモートのイベントログも未取得のため、H2（セッション確立・プロセス生成の停滞）、H3（PowerShell 起動・AMSI 停滞）、H4（ローカル捕捉の欠落）を反証できていない。
4. 時刻比較の問題（低精度時計の遅れ）は **独立した論理上の問題** である。実機再現・オフライン試験とも、整合する説明が付いている。

---

## 1. 確認した事実（静的検証で確認したもの）

| # | 事実 | 根拠 |
|---|---|---|
| F1 | ZIP の SHA-256 `be6df47f…606a376d` が一致 | `sha256sum` |
| F2 | SHA256SUMS の SHA-256 `e51e6052…4e624a` が一致。内部 31/31 が OK（SHA256SUMS 以外のファイルも 31 件で、記載と過不足なし） | `sha256sum -c` |
| F3 | `diagnostic.stdin` と `precise.stdin` の差分は2行のみ：L129 `GATE_CLOCK` と L339 の第2本文 SHA-256 | `diff` |
| F4 | `*-transport.ps1` は UTF-8 BOM（3 byte）を付けた `*.stdin` と完全一致。stdin は BOM なし・ASCII のみ・LF 改行・末尾改行あり | `cmp`、`xxd` |
| F5 | 各 stdin に埋め込まれた2本文を PowerShell の単一引用符規則（`''`→`'`）で取り出すと、ASCII の SHA-256 が宣言値（`512de6…`、`f13820…`／`075d98…`）と一致する。埋め込まれた Python ソースは `process-reader-diagnostic.py`／`process-reader.py` とバイト単位で一致 | `scratch/verify_bodies.py` |
| F6 | **第1本文（docs/Git 照合）は両 run でバイト単位・ハッシュとも同一**（`512de6…`、2637 文字） | 同上 |
| F7 | 診断 run の stdout は先頭から `PARSED_ASCII_BODY 512de6…` → blob 15 行 → HEAD/origin/main …の順で、Python JSON まで完結している。Python 側 `elapsed_ms` は 3145、fixture の wait は 3013 ms | `diagnostic.stdout` |
| F8 | 高精度 run：stdout 0 byte、stderr は診断 run とバイト単位で同一の PQ 警告3行、終了値 124 | `precise.*` |
| F9 | PQ 警告は OpenSSH クライアントが鍵交換で非 PQ 方式に合意した後に表示するもの（https://openssh.com/pq.html）。**高精度 run でも KEX までは完了していた**（推定。ログに時刻はない） | `precise.stderr` |
| F10 | `clocks()` は両モードで `precise_clock()` と `clock()` の両方を呼ぶ。`GATE_CLOCK` が影響するのは `bound = began[gate_clock]` と、coarse 限定の追加 check だけ | `process-reader.py` L133–172 |
| F11 | Native snapshot はシステム全体からインタープリタ名のプロセスだけを抽出する（`interpreter(name)`）。診断時の対象は powershell 7284（親 4064）と python 14976 の2件、fixture 中は3件。全プロセス数は 170/171 | `diagnostic-decision.json`、`hip_i3_process_audit.py` L223–236 |
| F12 | ZIP には **実際の ssh コマンド行（リモートコマンド文字列）、ローカル側の stdin 供給・stdout 捕捉方法、両 run の開始・終了時刻がない**。COMMANDS.md にもない | COMMANDS.md |
| F13 | 参照リポジトリの記録：HIP-2E-3A で「stdin 経由 1 行 base64 bootstrapper によりコマンドライン長制限と `[Console]::In.ReadToEnd()` ハングを回避」。実装は `ReadLine()`＋`-EncodedCommand`、ssh 側 timeout は 120 s | `docs/evox2/B12651-ROCMFP4-HIP2E3A-SUPERVISOR-20261129.md` L20、`tools/evox2/experiments/hip2e3/run_hip2e_suite.py` L113–149 |
| F14 | 3a49cad では、`In.ReadToEnd` を使う SSH 呼び出し実装はリポジトリ内に見つからない（記載は F13 の文書だけ）。「既存の平文 PowerShell stdin 呼び出し」の実体は Codex 側にあり、未提供と考えられる | `grep -rln` |
| F15 | reader 自身はリモートコマンドに `-NonInteractive` が含まれ、argv の最終要素に `In.ReadToEnd()` が含まれることを preflight の識別条件にしている。リモートコマンドはこの形式と推定される | `process-reader.py` L195–196 |

---

## 2. 原因候補と優先順位

### 段階ごとの切り分け（A）

| 段階 | 高精度 run で通過したか | 判断 |
|---|---|---|
| TCP 接続 | 通過 | ConnectTimeout=10 で失敗していない（255 ではなく 124） |
| 鍵交換 | **通過（推定）** | F9 |
| 公開鍵認証 | 不明 | BatchMode=yes なので、拒否なら即時 255 で終了するはず。停滞していた可能性は否定できない |
| セッション・チャネル開設、sshd-session による子プロセス生成 | 不明 | クライアント側の証跡なし |
| powershell.exe の起動・ホスト初期化 | 不明 | |
| `[Console]::In.ReadToEnd()`（stdin を EOF まで読む） | 不明 | **H1 の停止候補点** |
| 外側スクリプトの parse／ScriptBlock 生成 | 不明 | 18.9 KB の ASCII で、診断 run と同一手順 |
| 第1本文：SHA→ParseInput→**`PARSED_ASCII_BODY` を出力** | **到達していない（または出力が届いていない）** | stdout 0 byte |
| git 照合 → 第2本文 → Python 起動 → JSON | 到達していないと推定 | 下記の理由 |

**Python 段階に到達していた場合の矛盾。** `Read-NativeProcess` には `WaitForExit(20000)` → `Kill()` → `WaitForExit(3000)` → throw の内部期限がある。Python で停滞しても、約 24 s 以内に PowerShell 例外が stderr に出て、終了値 1 になるはずである。65 s で 124 になったことと、stderr に PowerShell のエラーがないことは、Python 段階での停滞と整合しない。例外は、内部期限のない git 呼び出し（第1本文 L38–49）で停滞したケースである。ただし、それは `PARSED_ASCII_BODY` を出力した後になる。

**stdout 0 byte の意味。** .NET Framework の `Console.Out` はリダイレクト時も AutoFlush の StreamWriter であり、`[Console]::WriteLine` は即座に pipe へ書き込まれる（未実測、§7 U5）。ローカル側が GNU `timeout 65 ssh … > file` 形式なら、ssh クライアントは受信した分を逐次書き込むので、途中までの出力は残る（モック case4 で確認）。したがって 0 byte は「マーカー行が生成されなかった」可能性が最も高い。**ただし F12 のとおりローカル側の捕捉方法が不明なので、H4 は残る。**

### 仮説一覧

| 優先 | 仮説 | 説明 |
|---|---|---|
| **1（高）** | **H1：stdin の EOF が届かず `ReadToEnd()` が待ち続けた** | 経路は二つ考えられる。(a) Windows OpenSSH サーバーが SSH_MSG_CHANNEL_EOF を受けても、子プロセスの stdin pipe を閉じなかった（または遅れた）。(b) ローカル側が ssh の stdin を閉じなかった（パイプ供給で close 漏れ、ファイルでない等）。0 byte という症状と完全に一致し、プロジェクト内に同じ現象の前例がある（F13）。 |
| 2（中） | H2：鍵交換の後、認証・セッション開設・プロセス生成で停滞 | ユーザーのログオンやプロファイル読み込み、sshd-session、conhost の生成遅延。CIM の多発タイムアウトと同じ、ホスト側の全般的な不調の可能性。 |
| 3（中） | H3：PowerShell の起動、または ScriptBlock 生成時の AMSI／Defender スキャンで停滞 | 本文が変われば AMSI のキャッシュは効かない。ただし診断 run も新しい内容で 65 s 以内に通過しているため、可能性は低め。 |
| 4（低〜中） | H4：ローカル側の捕捉で出力が失われた | 例：Python の `subprocess.run(capture_output=True, timeout=65)` を使い、`TimeoutExpired.stdout` を保存せず空ファイルを作った（モック case5：例外オブジェクトには部分出力が残る）。終了値 124 は GNU timeout を示唆するが、ラッパーが 124 を合成している可能性もある。 |
| 5（非常に低） | H5：時計の変更自体による停滞 | §3.1 のとおり、API 集合・制御フローは同一で、Python 到達前に stdout が 0 であることとも矛盾する。 |

**時刻比較の問題との関係。** 時刻比較の問題（fixture の Creation FILETIME が低精度時計より新しい）は、gate の判定ロジックの問題である。診断 run では正常に HOLD（exit 23）で終わっている。SSH タイムアウトはそれより前の輸送・起動段階の問題とみられ、**同一原因ではない**。両者のつながりは「時計の修正が新しい run を発生させた」ことだけである。

---

## 3. コードレビュー結果（B）

### 3.1 process reader の高精度時計への切替（問題なし）

- 変更は `GATE_CLOCK` の1行だけで、診断 run でも `precise_clock()` を実行していた（F10）。新しい API 呼び出し、ループ、待機は増えていない。
- 高精度 gate では、診断 run の値（fixture 生成が precise begin より 3.7481 ms 前）なら contrast は PASS になる。その後の `post` scan、`assess()` を経て exit 0 で終わる。
- 時計が戻ること・未来の Creation・PID/PPID の不一致は、許容幅なしの fail-closed（HOLD 側に倒す）になっている。NTP によるステップ補正などで稀に誤 HOLD が出る余地はあるが、安全側の誤りである。オフライン試験の16件で「clock rollback→HOLD」を確認済み。
- 短命プロセスの同一性：Popen の元 handle と再取得した handle で PID と Creation を照合する。fixture の生存中は handle を保持し、終了後に元 handle で exit を確認する。終了後の snapshot に存在しないことも確認している。PID 再利用への対策として妥当。

### 3.2 指摘事項

| ID | 重要度 | 箇所 | 内容 |
|---|---|---|---|
| R1 | **高** | リモートコマンド（推定、F15）＋ `[Console]::In.ReadToEnd()` | 起動が EOF に依存している。EOF が届かなければ無期限に待ち、出力が一切ない。プロジェクトは過去に、この問題を `ReadLine` 方式で回避済み（F13）。 |
| R2 | **高（診断性）** | 外側の transport | **stdin を読む前のマーカーがない**（`BOOT $PID`、開始 FILETIME など）。stdin を読んだ後のバイト数・ハッシュも出していない。このため、SSH・起動・stdin・parse の各段階を区別できない。リモート PID が出ないので、残留を照合する手掛かりもない。 |
| R3 | 中 | 外側の transport 全体 | リモート側に全体の期限・自己終了の仕組みがない。外側 ssh が kill されると、sshd が子プロセスを終了するかどうかは保証されない（§7 U3）。H1 の場合、切断で stdin が閉じた後に **観測されないままスクリプトが実行され始める** 可能性がある。最初の `WriteLine` で pipe 切断例外が起きて止まる見込みは高いが、未確認。 |
| R4 | 中 | 第1本文 L38–49 | `& git` には内部期限がない。マーカーより後の段階なので今回の 0 byte の原因ではないが、65 s の外側タイムアウトに頼る構造になっている。 |
| R5 | 中 | `Read-NativeProcess` L72–81 | 期限超過・EOF 欠落・`ConvertFrom-Json` 失敗で throw すると、**取得済みの stdout/stderr を出力せずに捨てる**。parse の前に生の出力を出し、例外時も出力すべき。 |
| R6 | 低 | `Read-NativeProcess` | `Kill()` が止めるのは collector だけ。PS5.1（.NET Framework）には tree kill がなく、fixture の孫プロセスは最大約 3 s 孤立しうる（sleep 3 で自然に終わる）。Job Object は使っていない。 |
| R7 | 低 | `Process.Start`（`UseShellExecute=$false`） | 継承可能な handle がすべて継承される。PowerShell が sshd から受け取った stdin/stdout/stderr の pipe handle も、python collector に継承されうる。collector が停滞すると、PowerShell が終わっても SSH チャネルの EOF が遅れる要因になる（今回の 0 byte とは無関係）。 |
| R8 | 低 | `process-reader.py` L307–315 | `child.wait(timeout=5)` が TimeoutExpired になると、`original_handle.Close()` を通らず、fixture も kill されない。例外は外側の except で JSON 化される。 |
| R9 | 低 | `scan()` の分類 | 自分のツールの残留（過去 run の `In.ReadToEnd()` を含む powershell、`-B -` の python、`time.sleep(3)` の fixture）は、PID が現在の run と違えば `other` に分類され、HOLD にならない。タイムアウト後の残留確認にこの gate を使えない。 |
| R10 | 情報 | ReadToEndAsync＋WaitForExit | 先に非同期読み取りを始めてから stdin を書き込み・close しており、pipe 満杯によるデッドロックはない。`WaitForExit(int)` の後に Task.Wait で EOF を確認する点も妥当。 |
| R11 | 情報 | 多段引用符 | 機械的に検証して正しかった（F5）。ASCII だけに制限し、ハッシュ照合と PS5.1 の ParseInput を行う設計も良い。 |
| R12 | 情報 | ssh オプション | `ServerAliveInterval` がないため、停滞したセッションは外側 timeout まで検出されない。RUNBOOK の作業3-4では keepalive を併用している（RUNBOOK L99）。 |

---

## 4. 各仮説の根拠と反証方法

| 仮説 | 根拠 | 反証・確証に必要な証跡 |
|---|---|---|
| H1 | 0 byte、F6・F7（同じ本文が診断 run では即座にマーカーを出した）、F13 の前例、モック case2（EOF 欠落→rc124・0 byte）と case3（ReadLine なら成功） | (1) ローカル側の stdin 供給方式（ファイルか、パイプか、close を明示しているか）。(2) 実機の「Windows PowerShell」クラシックログの EID 400/403（HostApplication にコマンド行が入る）：高精度 run の時刻に 400 があり、403 が無いか切断時刻付近にあれば H1 を支持する。(3) §5 Step 3 で `BOOT` は出るが `READ` が出ないことを再現する。 |
| H2 | CIM の多発タイムアウト（ホスト側の不調を示す傾向）、F9 で KEX まで通過 | OpenSSH/Operational ログの認証受理時刻。高精度 run の時刻に EID 400 自体が無ければ、PowerShell が起動していない（H2 を支持）。 |
| H3 | 本文が新しいことによる AMSI 再スキャン | EID 400 はあるのに、`PARSED` 相当の処理が遅れている。Defender/Operational の該当時刻のイベント（読み取れれば）。 |
| H4 | F12 | ローカルのラッパーのソースと、実際に実行したコマンド行。部分出力を保存しているかどうか。 |
| H5 | なし | §3.1 の静的検証で、ほぼ排除できる。 |

---

## 5. 実機再開時の最小診断手順（C）

共通事項：
- すべて運用者の個別承認を得て、Codex か Antigravity の **どちらか一方だけ** が直列に実行する。
- 各 Step は1接続とし、同じ条件での自動再試行と、失敗後の自動再接続は行わない。
- SSH オプションは既存のものに `-n`（stdin 不要な Step のみ）と `-o ServerAliveInterval=5 -o ServerAliveCountMax=3` を加える案とする。オプション追加の可否は運用者が判断する。
- 証跡として、各 Step のローカル開始・終了 UTC（ns 精度）、終了値、stdout/stderr の生バイトとその SHA-256、送信本文の SHA-256 を保存する。

### Step 0（接続なし・承認不要）：ローカル側の事実の確定

- 診断 run・高精度 run それぞれについて、実際の ssh コマンド行（リモートコマンド文字列を含む）、stdin の供給方法、stdout の捕捉方法、ラッパーのソース（Codex 側の「既存平文 PowerShell stdin 呼び出し」）、開始・終了時刻、`ssh -V` を回収する。
- これで H4 と H1(b) を先に判定する。**H1(b) または H4 が確定した場合は、実機での診断をさらに減らせる。**

### Step 1：残留確認と状態の回復確認（最優先）

| 項目 | 内容 |
|---|---|
| 1a | `ssh -n … "cmd /c ver"` 相当の最小コマンド（DefaultShell が未確認なら `whoami` のような単一コマンド）。timeout 15 s。確認できること：接続・認証・セッション・プロセス生成が今は通るか（H2 の再発有無）。 |
| 1b | `ssh -n … powershell -NoProfile -NonInteractive -Command "<固定の読み取り専用コマンド>"`（stdin を読まない。`-EncodedCommand` の使用を推奨）。timeout 30 s。内容：①`Get-Process -Name powershell,pwsh,python,conhost,cmd -ErrorAction SilentlyContinue \| Select Id,ProcessName,StartTime,Path,SessionId`（非 CIM、自分自身の `$PID` を明示）。②`Get-WinEvent -FilterHashtable @{LogName='Windows PowerShell'; Id=400,403; StartTime=<高精度 run の時刻−5分>; EndTime=<+15分>}` で、Message に含まれる HostApplication 行を抽出し、診断 run の時刻分も対照として取る。③読み取れれば `OpenSSH/Operational`、`Microsoft-Windows-PowerShell/Operational`（40961/40962、4104）の同じ時間帯。アクセスが拒否されたら、そのまま記録する（権限は変更しない）。 |
| 権限 | 既存の runner 権限と Event Log Readers だけ。CIM・管理者権限は不要。 |
| 停止条件 | 高精度 run の時刻に開始した powershell/python/conhost が残っている、EID 400 に対応する 403 が無い、切断時刻より後に Python が実行された痕跡がある――のいずれかなら、**以降に進まず運用者へ報告する**（プロセスは停止しない）。1a/1b のどちらかがタイムアウトした場合も、その時点で停止する。 |
| 判定 | 400 なし→H2。400 あり・403 が切断時刻付近→H1(a) か H3。400 と 403 が数秒以内に揃う→H4 か、出力経路の問題。 |

### Step 2：stdin 経路の切り分け（Python なし・数百 byte の固定本文）

- 1接続ごとに、リモート側の期限を必ず内蔵する（§6 の bootstrap）。
- **2a（EOF 非依存）**：`BOOT <PID> <FILETIME>` → 1行 base64 を `ReadLine` → `READ <len> <sha>` → 本文で `OK` を出力。timeout 20 s。
- **2b（EOF 依存・計測目的）**：`BOOT` → stdin を `OpenStandardInput()` の非同期 Read で EOF まで読み、10 s で打ち切る → `EOF_OK <len>`、または `EOF_TIMEOUT` で `[Environment]::Exit(97)`。timeout 20 s。
- 確認できること：2a は通るのに 2b が `EOF_TIMEOUT` になれば H1(a) の確証になる。両方とも `BOOT` が出なければ、起動段階の問題（H2/H3）。
- 停止条件：`BOOT` が出ない、自己期限が働かない、残留が出る。2b の反復回数は事前に上限を承認しておく（例：最大3回。計測であり、解決策ではない）。

### Step 3：Python 起動経路の単体確認

- 2a の方式で、`Read-NativeProcess`（R5 の修正版）に `print('ok')` だけの Python 本文を渡す。timeout 30 s。
- 確認できること：`Process.Start`、リダイレクト、pipe の EOF、終了と解放。GPU API には触れない。

### Step 4：本来の B1a-2（高精度 reader）

- Step 1〜3 がすべて PASS した後に、運用者の承認を得て、修正した transport で1回だけ実行する。

### stdin 方式と SCP stage 方式の比較

| 観点 | 1行 base64＋ReadLine（stdin） | SCP で隔離 stage へ配置して実行 |
|---|---|---|
| EOF 依存 | なし（改行1つで足りる） | なし（`ssh -n` で stdin 不要） |
| 接続数 | 1 | 2（scp＋ssh）。SFTP サブシステムが必要（RUNBOOK L133 に SCP の実績あり） |
| 実機に残るもの | なし | `C:\llama-build\_logs\codex\<一意名>` にファイルが残る（自分で作ったものに限り片付け可、AGENT-RULES L8） |
| 改ざん検知 | 本文の SHA-256 照合（現行と同等） | `Get-FileHash` で照合。TOCTOU を避けるため「バイトを読む→ハッシュ→同じバイトから ScriptBlock を生成」を同一プロセスで行う |
| 再現性・事後監査 | 本文はローカルにのみ残る | 実機に照合済みファイルが残り、事後に再ハッシュできる |
| 文字数・サイズ | base64 で約 4/3 倍、1行。37 KB の preflight でも問題ない | 制限なし |
| ExecutionPolicy | ScriptBlock 経由なので影響なし | `-File` 方式なら RemoteSigned が必要（RUNBOOK L62）。ScriptBlock 方式なら不要 |
| 推奨 | **今回の読み取り専用 preflight に推奨**（実績あり、変更が最小） | 繰り返し実行・大きいスクリプト・監査を重視する場合 |

---

## 6. 限定修正案（ドラフト。製品・監督ツールには適用していない）

### 6.1 リモート bootstrap（R1・R2・R3）

`-EncodedCommand`（UTF-16LE の base64）で渡す。stdin にはローカル側で `base64(utf8(script)) + "\n"` を1行だけ送る。

```powershell
$ErrorActionPreference='Stop'
[Console]::Out.WriteLine("BOOT $PID $([DateTime]::UtcNow.ToFileTimeUtc())")
$deadline = 55000   # 外側 65 s より短いリモートの自己期限
$timer = New-Object Threading.Timer({ [Environment]::Exit(98) }, $null, $deadline, -1)
$line = [Console]::In.ReadLine()          # EOF に依存しない
$bytes = [Convert]::FromBase64String($line)
$sha = -join ([Security.Cryptography.SHA256]::Create().ComputeHash($bytes) | % { $_.ToString('x2') })
[Console]::Out.WriteLine("READ $($bytes.Length) $sha")
& ([ScriptBlock]::Create([Text.Encoding]::ASCII.GetString($bytes)))
```

- 期待するハッシュとの照合は、従来どおり `Invoke-Verified` の中で行う。
- `Threading.Timer` のコールバックを PowerShell の ScriptBlock から実行できない環境では、Runspace がないため動かない可能性がある（§7 U6）。その場合は `ReadLine` の前に `BOOT` を出すことを必須とし、全体期限は外側の timeout とリモート側の各段階の期限で代替する。

### 6.2 `Read-NativeProcess` の出力保全（R5）

```diff
         if (-not $proc.WaitForExit(20000)) {
             # This handle belongs only to the new preflight reader.
             $proc.Kill()
             $released = $proc.WaitForExit(3000)
+            foreach ($t in @($stdout, $stderr)) { if ($t.Wait(1000)) { [Console]::Error.WriteLine("PARTIAL " + $t.Result) } }
             throw "Native reader deadline exceeded; owned reader exited=$released"
         }
         if (-not $stdout.Wait(1000) -or -not $stderr.Wait(1000)) { throw ''Reader pipe EOF missing'' }
         $rc = $proc.ExitCode
+        [Console]::WriteLine("NATIVE_EXIT $rc STDOUT_BYTES $($stdout.Result.Length)")
         if ($stderr.Result) { [Console]::Error.WriteLine($stderr.Result) }
+        if ($stdout.Result -notmatch '^\s*\{') { [Console]::WriteLine("RAW_STDOUT " + $stdout.Result) }
         $parsed = ConvertFrom-Json -InputObject $stdout.Result
```

### 6.3 その他（任意）

- R4：git 呼び出しを `Start-Process`／`Process` 経由にして期限を付ける。または、Python 側の `timeout=4` 方式に統一する。
- R8：`child.wait` がタイムアウトした場合に `child.kill()` を実行し、handle を確実に close する。
- R9：過去 run の自分のツールのプロセスを `residual` として HOLD にする規則を加える。

---

## 7. 未確認事項

| ID | 内容 |
|---|---|
| U1 | 実際の ssh コマンド行、リモートコマンド文字列、ローカル側の stdin 供給・stdout 捕捉方法、ラッパーのソース（Codex 側）。 |
| U2 | 両 run の開始・終了時刻（UTC）。診断 run 全体の所要時間（Python 部分 3.1 s 以外。git 約30回分を含む）。 |
| U3 | クライアントが kill された後、Windows OpenSSH（sshd-session）が子プロセスを終了したか。高精度 run の powershell/python が残っているか、切断後に実行されたか。 |
| U4 | EVO-X2 の OpenSSH の版、DefaultShell 設定、`OpenSSH/Operational`・`PowerShell/Operational` ログの読み取り可否。 |
| U5 | PS5.1 で sshd 経由（pty なし）の `[Console]::WriteLine` が即座に配信されること。.NET の AutoFlush 仕様に基づく推論で、実測していない。 |
| U6 | 6.1 の `Threading.Timer` による自己期限が PS5.1 で動作すること（未検証。ローカルに pwsh がない）。 |
| U7 | Windows OpenSSH の EOF 伝搬不具合について、公式に確定した情報は得られなかった。Web 検索で得た二次的な要約は根拠として採用していない。根拠はプロジェクト内の前例（F13）とモックに限る。 |

---

## 8. 読み取った資料・実行したコマンド・承認要求

### 読み取った資料

- ZIP 内：HIP-5B-3B-R3-REPORT.md、COMMANDS.md、SOURCE-MANIFEST.tsv、WINDOWS-LIVE-QUALIFICATION-RESULTS.tsv、BACKLOG-DELTA.md
- evidence/ 内：diagnostic/precise の `.stdin`・`-transport.ps1`・`.ps1`・`.stdout`・`.stderr`・`.exit`、process-reader(-diagnostic).py、confirmed-clock-change.diff、diagnostic-decision.json、clock-comparison.tsv、identity-offline-final.log、r2-regression.log、github-refs.tsv、non-cim-preflight.ps1（該当箇所の grep のみ）、preflight.stdin（ハッシュ検証のみ）
- rules-main @3a49cad：`docs/evox2/automation/` の AGENT-RULES.md（L5–22）、EVOX2-ENVIRONMENT.md・RUNBOOK.md・KNOWN-ISSUES.md（grep で該当箇所を確認）、`docs/evox2/B12651-ROCMFP4-HIP2E3A-SUPERVISOR-20261129.md`、`tools/evox2/experiments/hip2e3/run_hip2e_suite.py`（grep）、`tools/evox2/experiments/hip-i3/supervisor/hip-i3c3-b5/hip-i3c3/hip_i3_process_audit.py` L185–300（SHA-256 がピン値 `740682…` と一致）
- Web：openssh.com/pq.html（PQ 警告の意味）。Win32-OpenSSH の EOF 問題の検索（二次的な要約のため、根拠として不採用）

### 実行したコマンド（すべてローカル。サンドボックス外の実行は1件のみ）

1. `git rev-parse HEAD` など（参照 SHA の確認）。1回目は 621bcbb、運用者の更新後は 3a49cad。
2. `cp /srv/evox2-handover/…zip import/`（**サンドボックス外**。1回目は運用者がキャンセル、2回目は承認されて成功）
3. `sha256sum`、`unzip`（作業ディレクトリ内）、`sha256sum -c SHA256SUMS`
4. `diff`／`cmp`／`xxd`／`file` による差分・エンコーディング確認
5. `scratch/verify_bodies.py`（本文の抽出、ハッシュ照合、埋め込み Python との一致確認）
6. `scratch/mock.sh`（Linux 上の EOF/timeout モック。結果は以下）
   - case1：ファイルからの stdin で EOF あり → rc0、9 byte
   - case2：EOF なし＋ReadToEnd 相当 → **rc124、0 byte**
   - case3：EOF なし＋ReadLine 相当 → rc0、9 byte
   - case4：GNU timeout＋ファイルへのリダイレクトは部分出力を保持 → rc124、5 byte
   - case5：Python の `capture_output` での timeout は部分出力を `exc.stdout` にだけ保持
7. `grep`／`sed` による参照文書の確認

### 承認要求の回数

- **2回**（いずれも共有 ZIP の `cp`。1回目はキャンセル、2回目は承認）
- EVO-X2 への SSH/SCP：0回。GitHub への書き込み：0回。元の成果物の変更：0回。

### 作業ディレクトリ

- `investigations/hip5b-3b-r3-ssh-timeout-20261206/`（`import/`＝ZIP のコピー、`x/`＝展開物、`scratch/`＝検証スクリプトとモック、本 REPORT.md）
