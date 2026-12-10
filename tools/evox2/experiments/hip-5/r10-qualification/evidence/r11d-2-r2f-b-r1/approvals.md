# 承認記録

運用者から boot 73551／DXGI LUID d876、System 73527–73763 と Application 48332–48557 の事前評価をB3-2の1回に限って処置し、固定read-only probeを最大3起動する承認を取得。回答は「事前処置と B3-2 を承認」。small-2-validの基準点・起動承認は別に記録する。

B3-2 PASS後、boot 73551／LUID d876／PCI 0000:c5:00.0、System 73763／Application 48557をsmall-2-validの開始基準点に確定し、Windows正式checkを実施する承認を取得。回答は「新基準点と正式checkを承認」。

元のチェック開始直前に System 73764が1件増加。既存EventAuditで safety_hold、個別評価はTime-Service 158の同内容の情報通知。元の条件で正式check・起動は0回。運用者の回答「73764の個別処置と再拘束を承認」を記録し、System 73764／Application 48557に再拘束した。

Windows正式check exit 0、capsule SHA-256 37752db703a91341a632f055acedc945d5416c8f5e0c1c04c56a1f972fe43a0e、boot 73551／LUID d876／73764・48557、seed 1、T=2、E=32、worker上限60秒に対し、運用者回答「正式GPU起動を1回承認」を取得。
