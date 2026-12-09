# HIP-5B-3B-R11C Windows 検証報告

**R11C 総合 HOLD。後継 EXE の Windows ビルド・静的検査 PASS。監督側候補の配置・構文検査 PASS、最終制御と両 lock の適格化 HOLD。R11D 開始不可。**

## 固定入力

- GitHub `main` は `a111fd7d32ad23ac30c894899e129a31c4744535`、tree は `76b7231717e4db91ef59f39fce01cf3a322cc2ae`。Windows の専用 clone の作業ツリーは clean。文書は固定 main の blob を参照した。clone と GitHub の変更は各0件。
- R11A は 181,524 B、SHA-256 `14086a3f6a84176479248264e270553744d850cb874d90218b0ccaf311aa8cc4`。R11B は 206,616 B、SHA-256 `731c7e0e850dd95031335b193ee1c4a1ebf537ae46518b5f2081af651e65855e`。共有元の mode 0640 と GID 1004 `evox2-handover` を通常の承認経路で確認した。サンドボックス内では GID が `nogroup` に写像される。
- ワークスペースへコピーした両 ZIP の外側 SHA-256、CRC、内部 `SHA256SUMS` は一致。検証対象は49件と50件。自己ハッシュ対象外の `SHA256SUMS` を含めた ZIP エントリー総数は50件と51件。両 ZIP の `pp-source` は9/9バイト一致。ビルドしたソースは R11B 原本9件。
- R9 EXE の 147,456 B と SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758` はビルド前後とも一致。R9 manifest `00a80f5cc7236943d7f9d3b481c94fbd472c6f38ebd081c779afd96dce19a3c3` と ABI 証跡 `dc2aceb001c8ae3571b485db543f44c502530a4b1336eae7cf8453c8e8c32e58`、ABI ヘッダ3本と Git blob、import lib 2本、bcrypt SDK lib、h3n ビルド manifest、runtime 261件のパス・長さ・SHA-256、Clang・lld-link・dumpbin を照合。R9 と保護成果物への書き込み・EXE 起動は0回。 [固定入力照合](build/Fixed/fixed-inputs.json)

## Windows Update 後の現 boot

| 項目 | 実測 |
| --- | --- |
| OS / 更新 | build 26300.10248、26H2。KB5135566 と KB5137299 成功（System 73265/73266）。開始時 wuauserv Running、終了時 Stopped。確認した再起動要求・servicing pending キー0件、競合更新プロセス0件 |
| boot | Kernel-General 12 RecordID **73110**、FILETIME **134412887985000000**、起動時刻 2026-12-09 20:19:58.500 JST |
| GPU / UMA | AMD Radeon 8060S、vendor/device `1002:1586`、driver `32.0.32029.2010`、LUID `luid_0x00000000_0x0000d704`。DXGI dedicated 102,895,403,008 B、shared 16,990,504,960 B。従来の96 GiB UMA 構成と整合 |
| メモリ | 終了時 OS 可視 33,981,009,920 B、空き 25,400,389,632 B、commit 9,095,811,072 B、上限 137,060,225,024 B |
| P-MODE / PDH | 既設タスクで Method 2 Performance。ビルド直前の読み取り専用 idle 3点はすべて dedicated 402,927,616 B / shared 68,739,072 B。GPU probe 起動0回 |
| 残留 | 既存確認範囲で競合プロセス、named event、両種 lock、PMode 一時ファイルはいずれも0。タスク Ready、instances 0 |
| 最終イベントカーソル | System **73288**、Application **48118**。旧 boot の binding・承認・カーソルは適用外 |

R4 からの差分に WER 318件。うち312件を R3B の一次照合表と種別・ReportId・StorePath（該当時はコードも）で照合した。現 boot 分の WER 80件のうち78件がこの再掲、残り2件は同一 ReportId の Edge Update 記録。残る過去 boot 分は Store 更新と Edge Update。重大 GPU リセット、BugCheck、WHEA の新規記録は採取範囲で見つからなかった。Application 47474 の WER 原発生 FILETIME は依然未取得。既処置の元レポートとの照合は、現 boot・新レコードの個別処置承認を代替しない。現 boot の BitLocker・旧 GoogleUpdater・Firewall・Maps のエラーは生データに保存した。最終採取で増えた Application 48117/48118 は VSS 情報イベント。

System 72606 と 72608 は BITS 開始種別の往復、72607 は Amcache hive のアクセス履歴。3件の原レコードを保全し、次回実行前の個別処置は未承認のまま。監査対象を通常権限で取得できたため、今回の作業に追加の管理者手動読取りは不要だった。 [最終 admission](evidence/admission-final.json) · [根拠イベント](evidence/environment-final.json) · [WER 照合](evidence/wer-identity-matches.json)

## 後継 EXE と PE 検査

- 配置 `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`、**162,304 B**、SHA-256 **`b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`**。SCP 回収したバイト列を同じ SHA-256 で確認。
- VS2022 x64、MSVC 14.44.35207、SDK 10.0.26100.0、R9 固定 AMD clang++ 23.0.0git と lld-link、R9 数値コンパイル条件を継承。R9 版の有界 Native 実行と保存済み ABI 証跡を使用。現 boot で RAM・commit・P-MODE・idle PDH の admission を再確認。R9 固有の R8 事故回復承認を新 boot に流用していない。
- `-###` はターゲット、msvcrt、SDK、リンカ、ライブラリ、ソース、出力先を確認し EXE 未生成。実コンパイルは1回、6,007.99 ms。ビルド工程全体は22.96秒。コンパイル中に100 ms周期で観測した管理 PowerShell の最大 Private 94,912,512 B / WS 122,982,400 B。期限超過・強制停止・終了確認時残留0。 [ビルド記録](build/Build/PP-A0-BUILD-MANIFEST.json) · [コンパイル記録](build/Build/compile-process.json)
- `dumpbin /headers /imports /dependents` は PE32+ x64、ggml.dll・ggml-base.dll・bcrypt.dll・CRT、指定の KERNEL32 API 7本、Delay Import Directory 0、直接 HIP import なし、PSAPI.dll 追加なしを確認。直接 DLL 14本は R9 と一致。追加シンボルは KERNEL32 の `K32EnumProcessModules` と `QueryPerformanceFrequency`、MSVCP140 の `basic_ostream::write`。削除0件。 [import 差分](build/import-diff.json)

## 監督側の限定変更と検証

| 指摘 | 結果 |
| --- | --- |
| Win32 API 型 | `run_pp.py` に共通型定義を置き、`CreateFileW` 等6 API と読取り検査の `GetFileType` に引数・戻り値型を定義。64-bit HANDLE、INVALID_HANDLE_VALUE、DWORD、BOOL、構造体ポインターを統一 |
| 初回 lease | R11B 原本で created=0、5000 ms、初回 renew=10000 を実行して `(True, None)` と deadline=15000 を再現。候補では初回・更新時とも期限を先に失効判定。発行 QPC ミリ秒で `issued_tick + expiry_ms` を拘束。古い初回ファイル、未来時刻、遅読みによる期限延長を拒否。worker start 送信直前も再ポーリング |
| 読取り | 最大4097 Bの読取りで4096 B超を拒否。通常ファイルのみ、symlink/reparse を拒否し、Windows はファイル型・開いた handle のパスを照合。異常 JSON と深いネストを拒否 |
| launcher | `CreateProcessW` は ExactSpelling、書込み可能な StringBuilder、Windows 引用符処理。非継承・detached・breakaway 試行と失敗時の fallback を維持。outcome の存在だけで heartbeat を打ち切らず、process handle の退出シグナル、取得成功した exit code 0、結果状態を要求 |
| 最終監査 | `link.done` 後の R1 監査待ちと observer cleanup 後も lease を確認。外側 lease summary の書込みエラーを最終 HOLD 条件に使用。R1 最終監査と connector 最終確定の間で、R1 の admission lock が先に外れる競合は残る。証跡保存中の lease 喪失を含む終端の確定順序と両 lock の保全が必要 |

変更は `live/{Invoke-PpConnection.ps1,connect.py,external_lease.py}` と `r1/run_pp.py` の4ファイル。GPU host、P-MODE、native PDH、R1 の GPU 観測・回復閾値はバイト比較で同一。既存の `internal-census-v1` 配線を維持。配置先は `C:\llama-build\automation\d53r11c\candidate-source`、SHA-256 は Windows 実測28/28一致。PowerShell 5.1.26100.10248 の AST 構文12件・UTF-8 BOM 12件、予約変数使用0件、C# Add-Type 5コンパイル、Windows Python 3.14.9 の構文13件が通過。PowerShell のプロセス起動引数は既存ランブック所定の RemoteSigned を適用。初回はこの引数の指定漏れで実行ポリシー拒否となり、転送前後照合後に所定の経路で取り直した。 [配置ハッシュ](evidence/windows-candidate.json) · [変更差分](diffs/candidate-source-r11b-to-r11c.diff)

オフライン検証は、R11B 関連19/19、R11A 内部証跡43/43、RECOVERY-DESIGN 15/15（既存内部 EOF ベースライン）、legacy DLL 17/17（ベースライン）、新規故障注入11/11。新規11件には、最終 summary 失敗または lease 切れで connector が HOLD になる一方、R1 が admission lock を解放済みで outcome が PASS のまま残る既知の競合を示す2件を含む。C++ オフライン9件、既存監督回帰41件は保存済み証跡を参照。 [故障注入](tests/r11c-faults.log) · [監督回帰](tests/r11b-related.jsonl) · [内部証跡回帰](tests/internal-census.jsonl)

## DLL 閉包と引き継ぎ

h3n 11本とデータ250件は後継 stage に配置し、261件のサイズ・SHA-256を再照合。System32 に MSVC CRT 3本（14.51.36247.0）、`ucrtbase.dll`（10.0.26100.10248）、`libomp140.x86_64.dll`（FileVersion 20140926）を確認。VS の CRT 3本は別実体として記録。h3n、System32、VS 候補の絶対パス・サイズ・版・ハッシュは配置証跡に収録。R9 の検索環境の構造を新 stage の提案値に移した。API-set 実ホスト、OpenMP の実ロード、COMGR 遅延依存、DLL census、PinnedFileGuard と loader の共有モード互換性は未実証。承認済み DLL pin・実機 capsule/config は作成していない。 [h3n 配置](build/Build/runtime-pins.tsv) · [外部 DLL 配置](build/Build/external-dll-placement.json)

SSH 切断時の launcher 停止と独立 connector の生存は未実証。特に launcher が生存すれば lease が更新され得る。`CREATE_NEW_PROCESS_GROUP` は detached と併用すると無視されるため、プロセス分離の根拠にはできない。実 SSH 切断、内部採取、後継 EXE 起動、GPU 演算、HIP-5C は各0回。R4 の HOLD は継続。 [R11D 開始条件と試験手順](handover/R11C-TO-R11D.md)
