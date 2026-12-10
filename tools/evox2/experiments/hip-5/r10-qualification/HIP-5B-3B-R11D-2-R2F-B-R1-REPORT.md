# HIP-5B-3B-R11D-2-R2F-B-R1 実機適格化

**正式判定 PASS。** 同一bootのB3-2、Windows正式check、承認済みsmall-2-valid 1回、数値照合、回復、両監査、オンラインDLL census、終端確認および両lock解放が成立した。R2EおよびR2F-Bの正式HOLDは保持した。

## 固定入力と実験間イベント

GitHub main commit `317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50`、tree `0f40ab70e9494a5b6a8fe172ffbeba82e19061cd`。R2F-B ZIP SHA-256 `f7a38e392fb2734caf748419d3577a0a66345798a2470147626e817db777d957` と展開済み69/69件を再照合した。R12-SAVE、R2F-A 91 PASS／2 SKIP、R2F-B 15 PASSと候補30ファイルの既存工程を再利用した。候補ソース、EXE、probeに作業中の変更なし。

R2F-Bの414件と今回追加した50件を個別評価した。最終事前窓はSystem 73527–73764（238件）、Application 48332–48557（226件）。厳格分類はknown_wer_repost 156、safety_hold 289、allowed_info 19、perf_disturbance 0。Edge UpdateのApplication 48477／48479は台帳外の同一ReportIdで、新規WERと判定不能WERの厳格分類を維持した。既存規則に沿って実験前の限られたカーソル範囲を個別処置した。EventAudit、固定台帳、実行中の監視条件は保持した。候補と正式checkの間に増えたSystem 73764は厳格判定safety_holdのTime-Service 158。個別評価と再拘束の明示承認を得てcheck前に処置した。

`evidence/inter-run-event-assessment.tsv` は最初の463件、`evidence/post-baseline-assessment.json` は追加の73764を記録。候補基準点前後の取得範囲・時刻・元メッセージとグループ評価を保存した。運用者の画面確認、現場観測、残る確認限界は `evidence/operator-screen.md`、`evidence/inter-run-disposition.md` を参照。WESPの直接状態照会は権限不足。以前のbootにも同じ7026があり、現bootでWinDefendとWdFilter稼働、全FirewallプロファイルON、Defender更新成功、保護画面の運用者確認を得た。Google Updater登録先の欠落とMapsBroker停止は継続しており、対象演算・監督経路と関係する徴候は観測されない。

## 現boot、候補、正式check

- OS 26300.10248、boot 73551、FILETIME 134413751685000000。DXGI LUID `luid_0x00000000_0x0000d876`。Radeon 8060S、gfx1151、driver 32.0.32029.2010、WDDM物理adapter 1。WDDM／SetupAPI／HIPのPCIは `0000:c5:00.0` で一致。
- B3-2は1回、read-only probe 3起動、回復3点2,512／5,037／7,552 ms、GPU-host／P-MODE終了監査ともPASS。EventRecordIDは前後でSystem 73763／Application 48557。
- 実機root `C:\llama-build\automation\d53r11d2r2fr1`。候補30/30ファイルのremote SHA-256と、connect・events・supervisor・run_ppの実際のimport元とSHA-256が一致。events.pyは `89644998389b4fad39dd1678d8630cb192ec86390ed547ad806b7fb1a57ac44d`。旧候補のimportなし。固定EXEと固定probeの実機pinも一致。
- 実行ディレクトリは `small-2-valid-c73764`、run IDは `r11d2r2fr1-small-2-valid`。開始基準点の再拘束後にWindows正式checkを1回実施しexit 0。capsule SHA-256 `37752db703a91341a632f055acedc945d5416c8f5e0c1c04c56a1f972fe43a0e`、config SHA-256 `b93166fe0455273f886540c102b8797b785f4a18ba5d5c7918c1da6ea4c2a264`。PModeTaskLimit 74。承認の対象と時系列は `evidence/approvals.md`。
- 読み取り専用事前診断で共通モジュールを単独呼び出した際はtrace初期化の前提を欠き照会不能だった。既存P-MODE observerの開始／sample／終了経路で現bootのPerformanceと監査を確認し、正式経路にも同じobserverを使用した。候補コードの変更なし。

## 正式runのオンライン判定

| 項目 | 結果 |
|---|---|
| 起動 | 正式launcher 1回、worker 1回、exit 0。ROCm0。worker wall 560 ms、main_to_summary 470.7213 ms。 |
| 数値 | **51,200 / 51,200点 PASS**。mismatch 0、非有限0、max abs 0.0232696533203125、max bound fraction 0.005754564664688727。 |
| イベント | 観測6回、System/Applicationの新規0件。最終safety_hold 0、既知再掲0。 |
| 独立観測 | native RAM 39、presence 37、GPU 7、P-MODE 7。実行中の最低空きRAM 25,745,702,912 B、ピークcommit 10,917,117,952 B、commit limit 137,060,225,024 B。外部lease seq 16、失効・取消・拒否0。 |
| 回復 | worker退出から0.894／3.455／6.004秒で連続3点。freshnessと最終presenceを確認し8.042秒で回復監視完了。 |
| 両終了監査 | GPU-hostとP-MODEともPASS、開始時pin／bootと一致。 |
| 内部DLL census | **55モジュール**、オンライン `internal_census_verified == true`、承認済みパス16/16（runtime 11、外部5）。sidecar SHA-256 `67b907c50febc7f2f850df2508bc256eda07421faf7697e842093eea7b55e4dc`。 |
| 終端とlock | terminal-confirmationのPASSと候補の原本ハッシュ一致を確認。admission／connection両lock解放済み。読み取り専用recover 2回で一致、run内100ファイル無変更。R2Eの保全ファイル63件・旧lock 2本のidentityと内容も既存証跡と一致。 |
| 終了 | boot 73551、System 73764、Application 48557。終了後の読み取り確認の空きRAM 26,100,543,488 B、commit 10,144,407,552／137,060,225,024 B。回復終了時GPU Dedicated 405,422,080 B、Shared 68,935,680 B、HIP free 115,659,599,872 B。P-MODE Performance。 |

レビュー用証跡では接続用の一時トークンを伏せた。終端確認に含まれる候補ハッシュはワークスペースの原本で照合済み。詳細は `evidence/formal-verification.json`、`evidence/small-runtime/`、`evidence/small-recover-readonly.json` に記録した。

HIP-5C-1は今回のレビューと別途開始承認待ち。GitHub push 0回、HIP-5C-1起動0回、EXEの再ビルド・再配置0回。
