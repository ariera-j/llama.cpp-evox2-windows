# 運用者承認

Windows正式check exit 0の後、運用者の回答「正式GPU起動を1回承認」を取得。対象はboot 73551、LUID d876、PCI 0000:c5:00.0、System 73764／Application 48557、capsule SHA-256 f33957d060a12705c944e3dace2810b9c5d9fe61a22648f9185b0687f0fffd1d。balanced512-fixed seed 1、T=1024、E=512、warmup 0、samples 1、device 1,186,283,776 B、host 339,935,272 B、charge 1,526,219,048 B、worker上限60秒、PModeTaskLimit 74。

前回の手動画面確認と現boot B3-2を、同一boot、同一機器・pin、現況観測、イベント差分0の照合で再利用した。今回の起動承認はsmall-2-validの承認とは別に取得した。

最初のcheck PASS後、GPU起動直前にSystem 73765を検出し、最初のcapsuleでのlauncher起動は0回。EventAuditはsafety_holdと分類。メッセージ、provider、EventIDが前回個別評価済みの73764と一致するTime-Service 158。運用者の回答「73765の個別処置と再checkを承認」を得て、今回のSystem 73765／Application 48557の開始基準点に再拘束する。

再拘束の正式check前に、さらにSystem／Applicationのカーソル増加、TiWorkerとTrustedInstaller、Windows Updateサービス稼働を検出した。再拘束版の正式checkとGPU起動はまだ行っていない。更新を待つ間は読み取り専用で観測する。

Microsoft Store関連の4更新の成功と競合プロセス終了を確認。追加29件（System 73766–73783／Application 48558–48568）の厳格分類はsafety_hold 27、allowed_info 2。運用者はWindows UpdateとMicrosoft Storeの画面でダウンロード・インストール・再起動待ちなしを確認し、回答「画面確認OK・個別処置と再checkを承認」を提示。今回限りの最終基準点をSystem 73783／Application 48568に再拘束する。以前の2つのcapsuleではGPU起動0回。

最終再拘束でWindows正式check exit 0。運用者の回答「新capsuleの正式GPU起動を1回承認」を取得。capsule SHA-256 5d3b5eff628046bf739187bcc9a363d1e3d6b931a6b69bd36cafc74f3eb83a72、System 73783／Application 48568、同一boot／DXGI／PCI、同一ケースと予算、60秒／PModeTaskLimit 74。
