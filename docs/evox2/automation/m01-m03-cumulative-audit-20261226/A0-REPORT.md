# M-01-M-03-CUMULATIVE-A0-20261226　調査報告

**A0完了。正式起動はHOLD、M-03はOPEN。** M-19は初期対策完了でCLOSED、M-01とM-02は採用・非GPU検証済みでCLOSED。正式位置は System 75226 / Application 49460。過去HOLDと公式位置を維持した。

## 採用を止めている事項
1. 独立診断のメモリ観測は4回とも完了。最終空き25.163 GiB、commit余裕119.076 GiB。対話側のcmdの同一性が未確定でM-19はHOLD。有人担当による照合記録が必要。
2. System 80680、Application 55100までの11,094件を確認。再利用10,106件、追加988件。欠番・重複とも0。過去3件、AppX本文欠落31件、追加中の既知再掲273件と照合外4件を精査。差分にOpenSSHサービス異常終了と起動境界のエラー群。重大確認対象131件、未判定511件、運用者判断候補17件。全件を通した公式承認は保留。EVENT-REVIEW.md、EVENT-AUDIT-SUMMARY.tsv、OPERATOR-DECISIONS.mdを参照。
3. 実機の旧子と旧Readerの固定値は整合。mainの子は旧値 afe2b126… を要求し、新Reader a2d3d3c9… と食い違う。M01別名は未配備。既存TOOL-PINSは132件すべて実測一致。承認版の隔離先でReader・監視・TOOLから点検、子、Batch、外部manifestへ更新する。既存配置の実績と過去runsを凍結する。
4. Session間の排他は部分的。別セッションでのGlobal拒否とLocal不可視を前提に、共通所有記録、専有、本人監査、障害停止を重ねる。M-03-Bの制約は継続。C1は短文 b08-gemma-rocm、C2は同じ条件で明示承認された2セルを提案する。

## 入力と実施境界
main b4f8949635992b6d45ec50b99882c547ba86cea0 / tree 494cb22f0158384ebfcb8fba2762f2d65bee7aaf。AGENTS、rules、records参照。入力2本照合済。

リモート専用cloneのAGENT-RULESとAGENTS、STATUS、BACKLOG、EVOX2-ENVIRONMENT、RUNBOOK、KNOWN-ISSUES、BENCHMARK-RULES、M-19・01・02・03記録、対象ランブックとw74実績を参照。Windows側のGitHub mainをls-remoteで確認し、指定オブジェクトから内容とtreeを読んだ。SSHは専用runner、-F /dev/null、BatchMode=yes、ControlMaster=no、ControlPath=none、StrictHostKeyChecking=yes。zipはThinkPadにコピー後に指定値、CRC、全内部SHAを照合。Bの候補3件はFINAL-SHA256SUMS・SAVE・mainとの一致を確認。完全値はSOURCE-MANIFEST.tsv。運用者提供の点検は当日の先行観測として保持する。

今回の実施範囲はGit読取、実機の限定観測、監査再生、配置比較と文書化。正式ツール・既存ソース・固定値・既存計測証跡の書換、GPU計測、モデルの読込と推論、ビルド、Windows設定・権限変更、公式カーソル更新、GitHub pushは0件。WDDM登録名とアダプタIDのみ照合。正式ツールの実行モード、Plan/Check、実機のM-01〜03累積回帰は後工程。C1前にイベントと候補の運用者判断を要する。

## 操作台帳
実機操作は接続1回を1単位に数えて42回（SSH 42、SCP 0）。最初の文書・git・一覧7、診断4、イベント13、状態・配置・同一性と復旧確認等18。private には後半35件の送信内容を保管。実機操作に関する個別の人手承認1回（誤作成物1本の削除）、追加昇格0。共有公開については公開検証記録を参照。

- SSHクライアントの時間切れ0、SCP時間切れ0、自動再試行0、イベントページ失敗0。対象限定のCIM内部照会が4秒でタイムアウト1（SSH終了1）。M-19終了2は4回。Memoryの観測完了とHOLDを分離した。
- clone確認でcmdのキャレット解釈によりtree指定が崩れてgit終了128が1回。コミットの形式指定と後続の正しい構文でTreeを確認。cloneの最初の通常statusはクリーン。文書一覧を取得した際の出力リダイレクト誤りで実機の専用clone直下に未追跡tree.txtを1件作成し、読み取り専用指定を逸脱した。作成時刻、更新時刻、通常ファイル、未追跡、29,757 bytes、SHA一致を再照合。限定承認に基づき同ファイルを1件削除し、最後にcleanとHEAD一致を確認。照合先はSOURCE-MANIFEST.tsvとprivate/treecheck、cleanup。既存ファイルの削除0。
- 初期のSSHは必須オプションで接続。後半は診断専用関数でコマンド・出力・標準エラーを保存した。全試行共通で開始時の親子全員のパス・開始記録や事前RAMを揃えた台帳は欠測。最初のM-19は文書とblob等の確認後。計測前の監督証拠としては不足する。SSH接続時の定型暗号警告は制限側に保管。
- ローカルでは初回python別名不在、パス・構文・表の行対応・辞書形式の確認時に途中エラーがあった。python3と元の列順・Git blob・実測SHAで再検証。パス探索時の不在と作業先でのgit status（Git外）を区別した。校正後の表に監視別名の実体ハッシュと依存132件を収録した。

## レビューの読み順
運用者判断票 → EVENT-REVIEW.md → DEPLOYMENT-INVENTORY.tsv・PIN-DEPENDENCY-PLAN.md → EXCLUSIVITY-DESIGN.md → CUMULATIVE-TEST-PLAN.md → HANDOVER-NEXT.md。A1はオフラインに限った別承認待ち。以後の実機試験、採用、SAVEは段階ごとの判定を要する。

## 実行承認単位と開始判定
三段階の承認を別々に記録する。A1開始条件は基準SHAとtree、B/SAVE入力、M-19診断版の固定、隔離root、修正範囲、排他案と有人専有条件を運用者がレビューし、ThinkPad上の修正・パッケージ・回帰だけを明示承認すること。実機イベント・候補が未決の間も、この限定範囲を許可するかを判断票に残す。B開始には実機の未決事項、配置と非GPU試験の承認が別に必要。C1、C2の判断は独立する。

### 制限証跡の照合
A0の監査後の状態は System 80680 / Application 55100 で固定した調査スナップショットとして扱う。差分988件のうち、M-02と従来の厳格適合56件、既知再掲273件、残り659件はHOLDの監査対象。12/24の2件の158を機械判定で無害化していない。既知再掲は運用上の履歴レビュー向け分類で、有人子の実測中の自動許可ルールとは区別した。

末尾3接続はmainの文書blob・STATUS・BACKLOGと専用cloneのclean照合。調査用スクリプトは最大256 KiBまでの固定ツール、M-19用は各64 KiB未満のblob、STATUS・BACKLOGはそれぞれ128 KiB未満を対象とした。先頭文書の直接取得と初期文書リストは対象パスを限定したが、通信上限のラッパーを通す前に実行した。配布判断の再開前に専用cloneと公式mainを再取得し、作業ブランチ切替を避ける。
