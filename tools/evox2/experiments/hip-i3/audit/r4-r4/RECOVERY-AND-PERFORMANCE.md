# 異常電源断後の復旧と性能健全性

## 運用者の復旧と工程保全

突然の再起動・シャットダウン・切断では次runを開始せず、取得済みJSON、stdout/stderr、監督ledger、監視値、exit、時刻と条件を保全する。失敗した旧試験に `FAIL / NOT_OBSERVED / UNPROVEN` を残し、成功済みの実装、ビルド、静的検証、数値回帰の原証拠とpinを保存する。次工程に必要な現bootの適格性を再確認する。事故や破損と直接関係する成果物の検証範囲は証拠に基づいて決める。

運用者が物理復旧を行い、発生時刻、System/Applicationの前後カーソルと原イベント、Kernel-Power、BugCheck/ダンプの有無、WHEA、ドライバー異常、ストレージ・ファイル破損、OSの状態を簡易確認する。単発の事象で過去の証跡と現在の状態を区別でき、再発や継続障害の兆候がなければ `Windows cause=UNDETERMINED` と `operator recovery=CONFIRMED` を併記できる。反復、WHEA等ハードウェア異常、データ不整合、再起動を繰り返さないと安全条件を満たせない場合は停止して別調査とする。過去のKernel-Powerイベントを別bootの新規イベントとして繰り返し計上しない。WERの古い障害報告が遅れて再処理される場合は、元の時刻と通し番号で関連を確認する。

現在の安全性には、完全boot境界、旧直接寿命、ソース/build実行物・設定pin、承認済みモデル同一性、GPU・binding・DriverVersion・UMA、RAM/commit/VRAM/P-MODE、競合と残留、監視・時計、データと重大イベントを含む。現在HOLD中のHIP実装についてモデルファイルへのアクセス、検査ロード、推論は今回の対象外。将来許可された固定健全性ベンチでも、モデルと入力の承認、保護パス、要求全量課金、物理課金上限、リソース余裕、監視を別途確認する。事故が特定バイナリ、モデル、量子化、長さ、配置に偏る場合は条件を隔離して調べる。

## 性能確認の手順

1. 通常shutdownの翌日起動は安全環境監査を実施する。性能確認は、異常再起動・突然の電源断、driver更新、BIOSまたはUMA変更、性能低下検出、手動復旧後に必須。これらの事由は、後から正常起動しても未解決状態として引き継ぐ。
2. 既存のMethod ID 2のP-MODE読取りの直接経路でPerformanceを確認する。実行の開始・終了で状態、方式、exit、時刻を保全する。直接値が取得できない場合はHOLDとして既存運用の権限範囲を確認する。P-MODE変更、driver再初期化、電源操作はいずれも運用者が判断する。 [P-MODE読取り運用](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/35d3f3184b1fd736b29995769c7f73672a01f555/docs/evox2/automation/PMODE-PROBE.md)
3. 現boot安全条件と既存のモデルロード承認を満たした後に限り、検証済み固定基準バイナリと固定モデル、量子化、入力、PP/TGのサイズ、起動フラグで短い確認を行う。標準 `Measure-LlamaBench.ps1` または入力を固定した `Measure-LlamaCli.ps1`、既存ADLXを使い、PP/TG区間のGPUコアとVRAMクロック、使用率、消費電力、温度と有効件数を取得する。アイドル値や監視CSVの見かけの0で健全性を判断しない。 [計測ルール](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/35d3f3184b1fd736b29995769c7f73672a01f555/docs/evox2/automation/BENCHMARK-RULES.md)
4. 正常時の同じバイナリ・driver・UMA/BIOS・モデル/量子化・入力長・warmup・実行設定・監視条件の基準と、PP/TG速度と負荷中の時系列を比較する。初回変動、ウォームアップ、通常のばらつき、サンプル欠落を区別する。許容変動幅は同一条件の正常実測から別途確定する。未確定なら `NOT_RUN` または `HOLD` を記録し、過去数値を閾値に転用しない。有意な劣化、P-MODE違い、VRAMクロック低下、速度低下、必須監視欠測なら停止して正常時との差と根拠を保存する。
5. 復旧操作後は安全環境と性能の両方を再確認する。過去の復旧では物理ディスプレイ接続、ローカルログイン、P-MODEボタン操作が近接して行われた。別の記録ではAC切離しも同時期。どの操作が直接効いたかは未確定で、手順を自動実行しない。

2026-10-22の記録では同じ32k Vulkan b11588、Agention ROCmFP4 PLE16と対応draft、MTP ON、約29,557入力、512生成、UMA 96 GiBの条件で、P-MODE PerformanceでもPP/VRAM動作の変化を観測した。条件やdisplay/sessionが違う測定を現在の閾値に持ち込まない。11-26 M005ではフリーズ後archiveの0バイト結果、正常比較との差を区別し、System/Application照会制限の解消を確認してから再開した。 [異常再起動の原記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/35d3f3184b1fd736b29995769c7f73672a01f555/docs/evox2/EVOX2-UNEXPECTED-WINDOWS-RESTART-INCIDENT-LOG.md) · [比較時のP-MODE・表示条件](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/35d3f3184b1fd736b29995769c7f73672a01f555/docs/evox2/R5-QWEN38-TWO-BINARY-MODEL-COMPARISON-2026-10-23.md) · [M005復旧](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/35d3f3184b1fd736b29995769c7f73672a01f555/docs/evox2/automation/INCIDENT-20261126-M005.md)

## 異常経路の将来受入表

| 状態 | D／E／新規試験の判断 |
|---|---|
| 単発・原因未特定、運用者復旧確認済み、現bootの完全境界と環境・性能合格 | `UNDETERMINED / CONFIRMED / PASS` を併記。将来の別承認でGO可能。旧試験はFAILのまま |
| D未確認、B証拠不足、CのHOLD、反復、ハードウェア・破損兆候 | GOはHOLD。必要なら性能ベンチもNOT_RUN |
| P-MODE異常、負荷中VRAM低下、PP/TG低下 | E HOLD。過去値やP-MODE単独で合格にしない |
| 正常基準未確定、必須監視欠測、固定モデルの条件不成立 | E NOT_RUNまたはHOLD。新規試験HOLD |
| 手動復旧・追加電源操作後 | 以前のB/C/Eの資格を再利用せず、同じ新bootで再採取・照合 |
| 日常の正常shutdown→正常boot | B/Cを確認し、別の性能確認必須事由がなければE NOT_RUNのまま次工程の承認対象にできる |

R4は異常イベント分類を実装した。異常をまたぐBの肯定、D/Eの自動承認・統計判定、モデル健全性ベンチの起動は今後の工程。上表を合成・実機証跡で個別に検証し、全項目の境界を別途レビューする。
