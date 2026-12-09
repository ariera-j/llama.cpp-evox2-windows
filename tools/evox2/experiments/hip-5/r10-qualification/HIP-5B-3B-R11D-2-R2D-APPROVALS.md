# R2D 運用者承認

- 画面でP-MODE PerformanceおよびWindows Updateのインストール中・待ち・再起動待ちなしを確認し、正式pinとnative RAMを含むR2D隔離無演算試験1回を承認。GPU probe・PP-A0 workerの起動は対象外。
- 案B、DLL閉包、同bootのB3-2結果および既存イベントの承認範囲はR2B・R2Cの記録を参照。Application 48289／48290は既存のSecurity-SPP許容条件で処理した。
- 無演算PASSと正式check PASSの後、運用者が画面を再確認し、R2D新capsule SHA-256 `c01815ecfec962bbbd3cd99b965d5b2d94670d717e31026e5792a2c8323d8f1a` で正式small-2-valid 1回を承認。seed 1、T=2、E=32、1 op、worker上限60秒。
