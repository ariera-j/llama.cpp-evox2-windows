# R2C 運用者承認

- R2Bで承認された案B契約を継承。同bootと固定入力、従来のイベント処置範囲を照合した。
- Application 48287（VSSスナップショット開始）と48288（VSSのidle終了）について、無演算試験およびsmall-2-validの開始前イベントとして個別処置を承認。
- 運用者が画面でPerformanceとWindows Updateのインストール中・待ち・再起動待ちなしを確認し、正式pin／PinnedFileGuard経路を使用する無演算試験を1回承認。GPU probeとPP-A0の起動は対象外。
- 画面再確認済みとしてR2Cのsmall-2-valid 1回実行承認を受領。正式開始直前にboot 73337、System 73526／Application 48288、空きRAM・commit、P-MODEタスク状態、残留と更新保留を確認した。launcher起動1回、worker起動0回。
