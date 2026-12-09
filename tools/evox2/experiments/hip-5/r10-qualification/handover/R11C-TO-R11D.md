# R11C から R11D への引き継ぎ

## 開始条件

R11D は現時点で開始不可。後継 EXE の固定値は `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`、162,304 B、SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`。候補は同 stage の `candidate-source`。最新の照合値は [Windows 側ハッシュ](../evidence/windows-candidate.json) と [ビルド manifest](../build/Build/PP-A0-BUILD-MANIFEST.json)。承認時に boot、配置、回収物と実機ハッシュを再照合する。最後の実測は boot 73110 / FILETIME 134412887985000000 / LUID luid_0x00000000_0x0000d704 / System 73288 / Application 48118。

Antigravity への設計引き継ぎは2点。

1. R1 の内部監査・outcome は最終成功の候補とし、connector が外側 lease、R1 の退出と結果、observer 退出監査、ローカル証跡を確定するまで admission lock と connection lock を保全できる終端契約をレビューする。R1 と connector の二つの結果を、停止後の再接続で矛盾なく解釈できるようにする。最終制御喪失と確定済み結果の回収切断を区別できる地点を一つ定義し、証跡保存・lock 解放・プロセス退出の各故障点で検証する。R11C の再現試験は connector HOLD、connection lock 残存、admission lock 消失、R1 outcome PASS の組を確認している。さらに最終ポーリングと結果の永続化・lock 解放の間の競合は残っている。
2. launcher の heartbeat が SSH の実制御経路の寿命に結びつくか確認する。現行実装は launcher 自身のタイマーに依存し、当該 PowerShell が生き残れば heartbeat が進み得る。DETACHED_PROCESS とハンドル非継承により外側 SSH 標準入出力を内部通信に使わない設計だが、Job Object の終了制約は別途かかる。breakaway 失敗時はフラグを外して単発起動し、Win32 エラーを isolation 証跡へ残す。fallback は切断耐性の証拠にしない。新規サービス・daemon・タスク・権限変更は対象外。 [CreateProcessW](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw) · [作成フラグ](https://learn.microsoft.com/en-us/windows/desktop/ProcThread/process-creation-flags)

上記のレビューと実機試験の個別承認を取得する。承認前のイベント棚卸しでは、旧 System 72606–72608 と、再掲を含む現 boot の対象を個別に処置する。実 GPU 起動の前に画面・Windows Update・P-MODE・boot の最新状態と専用承認を取得する。

## 無害 worker 単発（個別承認後）

1. 同じ Windows x64 ABI と共有モードを使う無害 CPU worker 用の隔離 run-root、固定ソース・ハッシュ、無害な DLL fixture、合成 GPU 観測を用意する。今回の PP-A0 EXE はこの試験の worker に指定しない。候補・試験入力・hash・run ID をレビューして承認する。
2. 外側 SSH 経由の単発起動で、`launch-isolation.json` の launcher PID、Job 所属、connector PID、breakaway の成否・エラーを記録する。外側から追加したログ時刻で heartbeat seq と発行 QPC、内部 supervisor と observer の独立した生存を照合する。
3. Windows 実効 loader と FILE_SHARE_READ の pin を無害な EXE/DLL で観測する。2回のモジュール列挙、正規パス、R1 の pinned file identity、QPC 4境界 `validate < begin <= end < teardown`、`module-census.json` と `census-audit.json`／outcome の相互 SHA を検証する。短命退出・sidecar 欠測・一時ファイルのみの異常を個別に故障注入する。
4. 正常系は元の回復窓に3点、observer 終了監査、R1 と connector の正常退出、外側 lease summary と両 outcome の確定、両 lock 解放を確認する。

## 単発の実 SSH 切断（別承認）

- 正常系の後、制御対象 SSH 接続だけを単発で切断する。管理接続、ネットワーク、Windows OpenSSH サービスに手を加えない。
- Windows 側で最後の heartbeat 発行 QPC と seq、停止までの時刻、明示 EOF または 5,000 ms 以内の失効を観測し、内部 connector／R1／observer の生存を追う。外側 PowerShell が残って heartbeat が進む場合、または Job 制約で内部監督が失われる場合は HOLD。
- 所有 handle で無害 worker を停止し退出を確認。元の30秒窓を維持し回復3点、observer 終了監査とローカル outcome／lease summary／journal を確認する。両 lock が保全され、以後の heartbeat で復活・再起動できないことを確認する。
- 再接続後 `run_pp.py recover` の読取り専用回収を実施し、回収前後で元 run のハッシュを比較する。監査中・最終保存中の切断と確定後の回収切断を試験表で区別する。

## 最小 fixture（さらに別承認）

無害 worker と実 SSH 切断を通過してから、h3n 11本、CRT 3本、UCRT の実ホスト、OpenMP の実効パス・版・サイズ・SHA-256 を loader 証跡で確定する。COMGR 遅延依存は今回の配置 pin と別に実効必要性を判断する。新 boot と最終閉包に拘束した新規 capsule/config をレビューし、別承認で `small-2-valid` 1回（seed=1, T=2, E=32, 1 op, device 504,684,960 B, host 202,461,096 B, 全51,200点）を実施する。今回の PROPOSED 検索環境、過去 boot の承認、オフライン fixture を運用入力に転用しない。 [統合引き継ぎ原本](R11C-R11D-WINDOWS-HANDOVER.md) · [採取契約](INTERNAL-CENSUS-SCHEMA.md)
