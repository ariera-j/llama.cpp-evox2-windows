# HIP-5B-3B-R10B-R4-INTERNAL-CENSUS-DESIGN

## 固定入力と進捗

main `36183c2d5f2a368735282699fd9947bc354f57f4`、tree `a578136729691cd46feee96705f27ceb93dd08f5`。R4-AUDITで照合したR4 ZIP（SHA-256 `ad0a7ca9c24b11c8994d224ff6074b8cc674b46fd52ea4707823e8d010ceef71`、内部72件）の既存 `verified-review` を使用。以下R9は `../hip-5b-3b-r9/review/`、R4は `../hip-5b-3b-r10b-r4-20261208/verified-review/`。保存済みAGENT-RULES.md:25–31、R4 evidence/RUNBOOK.md:97–105 と HIP-5B-3B-WINDOWS-PLAN.md:8–19を参照。週次開始残量は運用者申告の約1%。

[R4-AUDIT](../hip-5b-3b-r10b-r4-audit-20261208/REPORT.md)、[DLL-DESIGN](../hip-5b-3b-r10b-r4-dll-design-20261208/REPORT.md)（現行17件、設計差9件）、[RECOVERY-DESIGN](../hip-5b-3b-r10b-r4-recovery-design-20261208/REPORT.md)（現行15件、設計差1件）を再利用。本設計はDLL証跡に限定する。

## 1. 内部採取位置と既存タイマー

| 工程 | R9の根拠と境界 |
| --- | --- |
| ライブラリとデバイス | `stage/pp-source/gpu.cpp:69–93` でHIP・GGML pinを確認。195–218行で `ggml_backend_load`、実ロードパス、単一ROCm0、backend初期化を確認。通常ロードはここで成立し、後続の遅延依存も拾うため採取は演算後に置く。 |
| dispatchと同期 | `gpu.cpp:172–179` の `compute` は `ggml_backend_graph_compute` の呼出しから戻りまでのwall。dispatch前のID uploadと明示同期は246–251行で別計上。固定backendの同一stream同期を含む時間という契約は保存済み `../r10a-main/tools/evox2/experiments/hip-5/pp-a0-offline/PP-A0-DESIGN.md:47` を参照。純粋なGPUカーネル時間の測定ではない。 |
| warmup・定常 | `fixture.cpp:103–107,467–470` のverifyは1 op、timingはcold 1＋warmup＋samples。 `gpu.cpp:244–252` で全opを実行し、`report.cpp:33–46` でcoldとwarmupを除いたwallを集計。 |
| validate・replay | `gpu.cpp:254–261` のvalidateマーカーに続き、timingだけ出力初期化・同期と検証用replay。verifyではreplayなし。 |
| readback・照合 | `gpu.cpp:262–268` のreadbackとCPU照合は別タイマー。結果計算の終了は `out.reference_ms = ms(ref)` の直後。 |
| **採取候補** | `gpu.cpp` の `measure()` で**268行と269行の間**。まだbackendとbufferを所有し、teardownマーカーとreturn時のRAII解放は後続。成功・数値不一致を問わず到達時に1回採取できる。到達前の異常で証跡がなければHOLD。capture後のファイル書込みは資源解放後に移せる。 |
| 結果保存 | `gpu.cpp:273–287` でPID・FILETIMEと新規出力ディレクトリを確定、`measure` から戻った後に `file_output` → `write_report` →終端マーカー。 `report.cpp:49–112` はschedules.json、ops.csv、result.json.tmp→result.jsonの順。内部証跡用sidecarは同じrunディレクトリへ、result確定と終端マーカーより前に確定する。 |

同じ挿入点はHIP-5Cのtimingでも全測定dispatch、検証replay、readback、CPU照合の後になる。収集を実行した時刻がこれらのタイマーに直接入ることはない。一方、capture中はGPU資源を保持し、資源解放後のsidecar保存もmain-to-summaryとprocess wallを増やし得る。 `files_ms` は現行ではschedulesとopsの出力区間であり、sidecarを別計上すれば比較時の定義を維持できる。回復の起点は監督によるworker退出確認なので後ろにずれ得る。観測負荷や後続runへの影響を別記録し、R9と後継の性能同等性は実測比較まで未確定。

**チェックポイント1**　実ソースの挿入点とタイマー境界を保存済み。次はAPI・証跡・監督境界。実装と性能測定は今回の範囲外。

## 2. API・採取・承認照合

- **列挙**　固定x64 Windowsの現在プロセスに対して `K32EnumProcessModules(GetCurrentProcess(), …)` と `GetModuleFileNameW` を使用する案。既存probeの `ro_gpu_qual_probe_r2.cpp:47–51,178–195` に同系APIと512枠の先例がある。このprobeの上限超過時の切り詰めと名前フィルターは今回の証跡には使わない。R9 `gpu.cpp:62–67,96–104,275–278` のパス取得・identity・マーカーを基礎にする。PSAPI v2のKernel32経由を優先し、実際のリンク結果は静的検査で確認する。 [EnumProcessModules](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-enumprocessmodules)・[GetModuleFileNameW](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulefilenamew)
- **同一snapshotと有限性**　試験候補上限は512 module、最大32768 UTF-16単位の再利用バッファ、シリアライズ済み総量256 KiB。1回の採取で列挙を最大2回（2回目は直後のhandle集合の一致確認のみ）。集合を結合しない。0件、必要バイト超過・サイズ不正、空・切り詰め・無効UTF-16、名前重複・同名別パスの対象DLL、前後集合の相違は未確認として拒否。既存worker wallがAPI停止時の上限。前後集合の一致は一時的なロード／アンロードを検出しきれず、同期された全ロード履歴やdatafileロードも証明しない。管理下でload/unloadを追加しない区間で一度採取し、遅延依存の実ロード要件は閉包と照合する。 [EnumProcessModules](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-enumprocessmodules)
- **同一性・順序**　現在PID、`GetProcessTimes` のCreation FILETIME、run ID、process indexを提出し、R1の元handleで記録したidentityおよびstart/resultと照合。validate・capture開始・capture終了・teardown直前のQPCを同一workerスレッドで記録し、`validate < begin <= end < teardown` を要求。同tickで境界が曖昧な場合は拒否。validateとteardownの2マーカーに同じQPC値を付与して元stdout/journalと照合し、R1受信時刻やUTCで代用しない。周波数は正の値として保存し、必要な独立検査は同じWindows QPC軸で行う。 [Windows QPC](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps)
- **証跡形式**　固定名 `module-census.json`、schema `pp-a0-module-census-v1`、run ID、process index、PID、Creation FILETIME（十進文字列）、QPC周波数と4境界（整数精度を保つ十進文字列）、同一採取で得たloader報告の実効絶対パス一覧。UTF-8、厳密なJSON、ファイル・件数・文字長上限、未知項目と重複キーは拒否。テンポラリから同一ディレクトリ内で排他的に確定し、正常終端より先に閉じる。部分ファイル・欠落・複数候補・異常終了はHOLD。R1は採用したsidecarのSHA-256、照合結果、capsuleのpinとjournalをローカルに保全。既存result.json/CSVの厳密schemaは維持する。強制終了で記録が残らない場合も、停止と回復の判定を続ける。
- **承認・TOCTOU**　DLL-DESIGNのh3n 11件・CRT・OpenMPを同じ証跡から照合。UCRT API-set名を必須実ファイル名にせず、固定Windowsでの実ホストを承認する。capsuleに承認済み絶対パス・由来・版・サイズ・SHA-256を固定。照合は監督側で開始前に実施し、対象を同一ファイルhandleのID（volume/file ID）、確定パス、バイトで照合する。少なくとも監査終了まで対象の置換・書込みを拒む共有条件でhandleを保持できるかWindowsで確認し、許可外パス、reparse/alias条件の違反、保持・照合不能はHOLD。loader由来のパスも保存し、正規化で別配置を同一視しない。後から同じ文字列を再ハッシュするだけでは途中の置換→復元を排除できない。EXE内でハッシュすると観測に近い時点で読めるが、パスから開いたファイルのハッシュは既にmapされたメモリ内容の証明にならず、DLL実体の読込みがGPU資源保持区間に加わる。監督側のpin確認を推奨し、R9の既存のbackend/ggml自己照合は維持する。保持方式とWindows loader互換性は未確認。

**チェックポイント2**　証跡形式・列挙・TOCTOU対策を保存済み。次は変更範囲と選定。Windows列挙とpin保持は未検証。

## 3. 監督側の最小変更とACK

| ファイル候補 | 変更境界 |
| --- | --- |
| R9 `stage/pp-source/gpu.cpp:62–104,254–287` | `measure()` のteardown直前に採取。既存QPC対象の2マーカーに型を定めた追記。 `run_gpu()` の出力確定順を管理。 |
| R9 `report.h:17–29`・`report.cpp:49–112` | 有界の採取結果を `measurement` で渡す。sidecarを独立に保存して既存タイマー・結果schemaを維持。既存実装の出力エラー処理を適用。 |
| R4 `candidate-source/r1/run_pp.py:24–26,85–113,398–427,552–582` | capsuleのEXE pinと証跡方式・実ファイルpinを拘束。従来のphase順検査を保って追加QPCを取り込み、元handleのidentity、退出・stdout drain、数値結果とsidecarを対応させる。採用判定はR1の最終監査で実施。phaseやfilesの不一致・欠測はHOLD。有界な読み込みとサイズ検査を先に適用。 |
| R4 `live/connect.py:32–86,154–156,190–203,284–308,425–479,597–607` | 承認済みinternal方式のときだけmodulesプロセス・50 ms要求・外部 `image_evidence` 要求を外す。worker_exit時の外部画像前提を解除しても、R1の厳密なsidecar監査成功と正常終了を接続成功に必須とする。欠落時にlegacyへ自動移行しない。 |
| R4 `live/adapters.py:11–19,92–118` | h3n既存family・path判定を共有するなら純粋な閉包照合だけを共通化し、CRT/OpenMPを含める。外部用の受信freshnessは内部sidecarに流用しない。R1の依存方向を逆転させない配置にする。共通化が不要ならlegacyコードは保全。 |
| R4 `r1/supervisor.py:82–121,185–202,246–275`・`live/Observe-PpPresence.ps1:67–88` | 変更不要。workerの追加QPCをR1で解釈する設計にすれば状態機械のphase、lease、wall、stop、回復、数値監査は維持。通常presenceとイベントの観測は保持。GPU host・P-MODE・終了監査や所有handleの停止・残留確認も維持する。 |

**ACKなしを推奨。** capture後は即teardownへ進み、資源解放後に完全なsidecarを確定してからworker終端を出す。R1の退出後監査が欠落をHOLDにするので、connectorが先に退出行を見てもmodule応答を待つ必要がない。ACKが要るのは、運用上「teardown前に別プロセスへの耐久保存まで確認」が必要と判明した場合に限る。その場合はrun/PID/FILETIME/証跡digestに結び付く1回限りの有界ACKとし、失敗時も解放してHOLD。現行workerのstdinはDEVNULL（`r1/run_pp.py:533–535`）のため別の同期経路・停止優先・タイムアウト・権限のレビューが必要で、GPU資源保持と回復開始が延びる。

**チェックポイント3**　変更候補とACK条件を保存済み。次は実装方式の選定、試験・ビルドの引き継ぎ。

## 4. 方式比較と選定

| 方式 | 証跡・規模 | 検証・既存PASSとの関係 |
| --- | --- | --- |
| A　固定R9＋外部修正 | EXE変更0。主にconnector、adapters、必要なR1受け口とobserver。CRT/OpenMPと採取済み応答の競合は局所変更できるが、外部受信だけではteardown上限を証明できない。50 ms polling、短命workerでの欠測と応答順競合が残る。 | R9の静的pin・ABI証跡を同一入力で再利用。17件の回帰とWindows無害workerに加え、固定R9自体での上限を独立に証明する工程が必要。証明不能ならHOLD。 |
| B　後継EXE＋内部採取 | C++3ファイル＋R1/connectorの2ファイルを中心に変更し、共通化するならadaptersも対象。単一スレッドで順序を確定、外部要求競合を解消。外部の正式監督を維持。captureや保存失敗の場合もHOLDにできる。 | 独立EXE再ビルドと静的検査が必要。オフラインの監督回帰、Windows無害workerの実列挙、別承認の最小PP-A0で実効閉包を確認。既存h3n pin・ABI原本・R3B観測は条件一致の範囲で再利用。 |
| C　内部採取＋有界ACK | Bに監督とworkerの同期経路が増え、監督切断・遅延を新たな欠測要因にする。teardown前の別プロセス保存を明示要求するときだけ利点がある。 | Bの試験にACK欠測／不正／遅延・停止優先の回帰とWindows試験を追加。資源保持時間と回復開始の比較が必須。 |

**選定はBのACKなし。** 固定R9を保つAでは難しいteardown境界を、実際の制御順から証明できる。単発の `small-2-valid` で、通常の監督ゲートと内部証跡を成立させる。将来のHIP-5Cでも採取は各workerの最終検証後1回に限定し、承認する計測プロファイルと証跡を固定する。数値比較、既存タイマーの意味、回復ゲートを変えず、後継バイナリの性能は別の比較で確認する。

## 5. 実装担当者への引き継ぎ

1. **オフライン回帰**　DLL-DESIGNの17件と入力期待を継承。完備／欠落（CRT・OpenMP含む）、誤パス、PID/FILETIME、validate前、teardown後とまたぎ、境界不明、複数snapshot合成拒否を内部sidecarの監査に対応付ける。既存の外部応答順2件はlegacy回帰として残す。内部方式の対応試験は、退出時点で確定済み証跡が存在するケースと、欠測・未renameのケース。追加試験は重複・破損・サイズ上限、QPC周波数・境界とマーカー不一致、置換/reparse、上限超過・列挙中変更、数値FAILに対するcensus保存、成功前の証跡書込み失敗。RECOVERY-DESIGNの15件は監督契約の回帰として継承し、外側SSHの方式改善をこの実装の成功扱いに含めない。
2. **後継のビルド来歴**　新規隔離stageにPP-A0独立EXEだけをビルドする計画。R9 `PP-A0-BUILD-MANIFEST.json` と `stage/build.ps1:174–192` の固定MSVC x64ターゲット、SDK・compiler・linker、ABIヘッダ3・import lib 2、数値コンパイル条件、runtime 261件、検索環境を引き継ぎ、新規差分とEXE hashをmanifestへ記録。固定SDKでdry-run、PE32+、imports／delay imports／dependents、追加するK32/QPC系、CRTと既存の動的HIP経路・export/import解決を確認。h3n依存や39 APIの静的根拠はハッシュ一致なら原本を再利用し、追加APIだけ照合する。R8の停止原因候補だったPowerShell ABI正規表現を再使用しない。R9同様、保存済みABI根拠と有界な静的ツール出力を使う。R9 `HIP-5B-3B-R9-REPORT.md:9–12,24–28`。
3. **Windows無害workerと実機承認**　通常権限のx64無害workerで、既知DLLを使ったQPC順序、パス解決・pin保持、所有handleとの同一性、即時退出、過大buffer、欠測HOLD・lock保全を確認する。GPU・HIP初期化は行わない。R3BのGPU観測PASSは同boot、同一binding、固定probe／observerとP-MODE契約、観測経路が維持される範囲で再利用。最新admissionは別途確認し、B3-2全体を不要に反復しない。PP-A0の実効閉包／数値／回復は専用capsuleと個別承認を受けた単発で確認。R4 `r3b-reference/REPORT.md:41–55,69–71`。
4. **性能**　将来の比較では既存op CSV、cold/warmup/steady、replay・readback・CPU照合に加え、capture区間、GPU解放時刻、main-to-summary、process wallと回復開始を同条件で比較する。採取コストの上限や実測差を確定してから性能プロファイルを承認する。

**完了チェックポイント**　本報告で位置・方式・監督変更・比較・引き継ぎを保存済み。未確定はWindowsでのAPIとファイル保持、実効CRT/OpenMP・UCRTホスト、実採取時間、後継との性能差、実切断回復。再開はBの証跡形式とpin保持方式のレビューから。実装・試験コード追加、SSH/SCP、Windows実機、GPU・PP-A0、EXEビルド、既存ソース・権限変更、pushは行っていない。週次利用枠による中断は保存時点まで発生せず、通常終了。R4はHOLD。
