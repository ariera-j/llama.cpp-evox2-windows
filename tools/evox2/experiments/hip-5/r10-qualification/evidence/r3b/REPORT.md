# HIP-5B-3B-R10B-R3B Windows 実機適格化

**判定 PASS。** Windows実機でB3-2の3点連続観測、終了、回復を確認した。
## 固定入力と承認

- GitHub main `36183c2d5f2a368735282699fd9947bc354f57f4` と tree `a578136729691cd46feee96705f27ceb93dd08f5` を照合。運用規則、ランブック、既知の問題、P-MODE運用、GPU観測設計とWindows適格化計画を固定コミットから読んだ。作業cloneのHEAD `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959` はクリーン。
- R3AレビューZIPは135,848 B、SHA-256 `dc54fe0cfd1ab614367dd77af20913761bd11249476f28fb3ad2ea1bf95d96cb`、内部37/37照合済み。共有元のmodeは実測0644で指定の0640と相違。共有元は保全した。R3Aのオフライン58件PASSは、PowerShell状態機械の模擬検証および既存回帰の一時ステージ互換シム1件を含む。
- R9固定EXEは実機で147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758`、reparseなし。既設GPU probe、依存DLL、WDDM補助の6ファイルも、読み取りによるサイズとハッシュ照合が一致した。
- 運用者が案Aの監査タイミング変更と直接WMI初回限定を明示承認した。実行中の一時変更・復元を検出できない残留リスクを説明し、実行中のタスク定義・保護ファイル・権限変更を行わない条件を確認した。現bootの画面でPerformance、Windows Updateのインストール中・インストール待ち・再起動待ちなしも運用者が確認した。

## 実機preflightとイベント

- boot RecordID `72414`、FILETIME `134411983495000000`、2026-12-08 19:12:29.500 JST。旧boot `72183` の承認、LUID、bindingは流用せず、旧カーソルは連続性を検証する読み取り範囲の下限として使った。
- Windows 11 Pro 26H2 build 26300.10075。ドライバー32.0.32029.2010、UMA 96 GiB、Radeon 8060S `1002:1586`。SetupAPIはPCI bus 197、device 0、function 0。ハッシュ固定済みの独立DXGI列挙でLUID `luid_0x00000000_0x0000d836`（high 0、low 55350）を取得した。
- RAM空き25.98 GiB、commit余裕120.29 GiB。既知のlockとnamed eventは0、候補と競合するプロセスは0、更新保留レジストリキー0。PModeProbeはReady・0 instance・LastTaskResult 0、一時ファイルなし。既存state.jsonは旧bootの取得値。
- 事前のApplicationフィルターは80件の取得上限に達した。別の有界RecordID監査でSystem 72390–72605の216件、Application 47444–47628の185件を連番照合した。閉鎖時カーソルSystem 72605／Application 47628、追加0件。
- WERのLiveKernelEvent 33組、BlueScreen 5組、Explorer 1組について、現bootの各3レコード計117件を、前bootのApplication 47400–47438に同じReportId・StorePath・種別で個別に照合した。日時と対応表は `evidence/wer-preboot-match.tsv`。Explorerの原発生時刻は2026-05-28 13:48:36.0016884 UTCで、保存済みの運用者証跡と一致した。47474のReport.werへの通常権限からの読み取りはアクセス拒否。前bootに同一レポートが存在したことと、Report.wer上の原発生FILETIMEの独立取得は区別する。
- Systemの起動時エラーはBitLocker VMK取得2件、GoogleUpdater旧サービス2件、Firewall設定読取2件、Maps 1件。ほかにDCOM警告5件、Defender KB2267602 1.463.660.0の更新完了を記録。WER、その他のイベントの原本を保全した。

## 配置とPowerShell構文

- 新規run-root `C:\llama-build\automation\d53r10br3b-c01`。元候補27ファイルをSOURCE-MAPPING.tsvとローカル・実機で照合し、同梱構文チェッカーも検証した。
- Windows PowerShell 5.1.26100.10068の実機パーサー検査は12/12 PASS。全対象がUTF-8 BOM付き、構文エラー0、通常変数 `$input` 0件。
- 試験コピーのhost-task.pyとsingle-probe.pyのみ、独立boot・DXGI値から期待値を更新。FILETIME・RecordID・LUIDと数値表現を揃えた。更新後の配備済み候補27点とチェッカー計28点はローカルハッシュと一致。差分と新旧ハッシュを収録した。

## GPUなし Windows 実機診断

- 初回のhost-readyは、PowerShellの厳格モードで未初期化の `$global:R10BR2Trace` を初回直接確認から参照し、readyフレームなし・終了コード1。再検証用サブディレクトリ `retry-ready` の試験コピーに、初回直接確認のトレース初期化を1行追加。PowerShell構文・BOM・予約変数を再検査し12/12 PASS、配備28点を再照合した。
- 修正後のhost-readyは終了コード0。初回通常権限WMI Method 2はerror 5（119.37 ms）、native PDHのコンパイル100 ms・初期化105 ms。固定監査は起動311 ms・終了58 ms。起動時と終了時の照合が一致、所有handleでsignal・exit 0・解放・PID消滅を確認。タスク起動0。
- host-taskは3点すべて新鮮なP-MODE Performance・Method 2・`direct_skipped`、タスク最終結果0、Ready・0 instance。終了時再監査、所有handle解放、残留なし、イベント差分0。

| 観測 | タスク要求から新規結果 | P-MODE呼出全体 | タスク終了待ち確認 | host内幅 | transport要求→受信 | 受信後滞留 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 576.37 ms | 594.87 ms | 17.84 ms | 639 ms | 643 ms | 6 ms |
| 2 | 439.56 ms | 459.08 ms | 1.62 ms | 487 ms | 489 ms | 9 ms |
| 3 | 436.45 ms | 439.74 ms | 65.04 ms | 508 ms | 509 ms | 8 ms |

- 要求→受信はQPC証跡で全点1,000 ms未満、受信後滞留は全点250 ms未満。7,500 msはraw診断回収用で、合否には実測を使った。全点でtransport違反なし。
- `--binding-only` は終了コード0・HIP probe起動0。WDDM physical count 1、LUIDとPCI 197/0/0が先に固定したDXGI・SetupAPIに一致。WDDM補助2本の所有handleを解放し、直後に再取得できた一方の同一生成時刻のオブジェクトはsignal済み。事後の残留0。

## B3-2 実GPU限定反復

現bootの画面条件再確認と個別承認を受けて、1 run、GPU probe 3回、終了コード0。DXGI・WDDM・SetupAPI・HIPはRadeon 8060S、`1002:1586`、PCI `0000:c5:00.0`、LUID `luid_0x00000000_0x0000d836` で整合し、WDDM物理アダプター1、D3D12 node 1、HIP `gfx1151` を確認した。

| 観測 | GPU合成幅 | GPU鮮度 | host応答／受信後滞留 | probe応答／受信後滞留 | P-MODEタスク要求から新規結果 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 590 ms | 604 ms | 562／10 ms | 264／4 ms | 441.59 ms |
| 2 | 516 ms | 527 ms | 514／10 ms | 179／11 ms | 441.02 ms |
| 3 | 459 ms | 462 ms | 455／2 ms | 177／6 ms | 446.12 ms |

- QPC診断に違反なし。baseline・実GPU3点・回復3点の全7回で新鮮なP-MODE Performance、直接試行スキップ、タスク最終結果0・Ready・0 instance。終了時固定監査は起動時と一致した。
- 各点のDXGI LOCAL予算は119,080,601,600 B、同使用量158,273,536 B、HIP free 115,659,599,872 B。実効モジュールは固定probe、amdhip64_7.dll、amd_comgr.dll、rocm_kpack.dllとSystem32のdxgi.dll、d3d12.dll、D3D12Core.dll。3点で一致した。
- GPU probe 3本とGPU host、presence、WDDM補助2本について、元の所有handleのsignal・exit 0・解放を確認した。終了直後に同一作成時刻で再取得できたオブジェクトはsignal済み。強制停止0、事後残留0、タスクReady・0 instance・最終結果0、一時ファイル0。終了カーソルSystem 72605／Application 47628、試験イベント差分0。
- 最終probe解放から2,968／5,943／8,983 msで回復3点成立。Dedicatedは399,462,400／403,656,704／399,462,400 B、Sharedは全点65,994,752 B。基準からの最大増分はDedicated 4 MiB、Shared 0。回復各点の空きRAM・commit余裕は16 GiB以上。
- 複製handleによる独立停止はR10A-R2の無害CPU欠測試験の証跡を再利用した。R10A-R2では、監督が一時応答不能の間にconnectorが対象PID・生成時刻・親を照合し、複製handleで停止してsignal確認。今回のB3-2では自然終了と元handleの解放を実証し、実GPUに故障注入する独立停止は未実証。複製前の監督消失や監督・connector同時停止も未実証。

## 管理プロセスのメモリ

| フェーズ／プロセス | 採取点 | Private peak | Working Set peak |
| --- | ---: | ---: | ---: |
| host-ready GPU host | 4 | 100.32 MiB | 121.39 MiB |
| host-task GPU host | 17 | 110.73 MiB | 133.21 MiB |
| host-task Python監督 | 17 | 14.57 MiB | 22.91 MiB |
| B3-2 GPU host | 58 | 110.06 MiB | 133.20 MiB |
| B3-2 presence | 59 | 93.47 MiB | 112.28 MiB |

PowerShellコールド起動の128 MiB絶対上限・750 ms区間と定常時64 MiB増分の監視を維持。B3-2 GPU hostの定常増分最大はPrivate 10.43 MiB、Working Set 11.68 MiB。presenceは約25.91／26.62 MiB。監視停止ラッチの発火なし。B3-2のPython監督も増分上限を適用し、時系列の出力機能は既存診断にない。短命probeとWDDM補助は各1点のため、ログはプロセス全寿命のpeakを示さない。

## R4への引き継ぎ

R3B **PASS**。R4の開始判定に必要なB3-2を通過した。R4のPP-A0最小fixtureは別の開始承認とゲート確認が必要で、今回未開始。PP-A0、HIP-5C、EXE再ビルド・再配置、GitHub push、Windows設定・タスク定義・権限・保護ファイル変更は各0。案Bへの移行条件は発生していない。PP-A0接続の実行時挙動、実GPU異常時の強制停止、47474のReport.wer上の原発生FILETIMEは未実証。
