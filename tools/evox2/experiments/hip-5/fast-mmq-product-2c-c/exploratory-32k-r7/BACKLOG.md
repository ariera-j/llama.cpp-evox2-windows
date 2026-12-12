# EventAudit改善候補

Microsoft Learnは、BITSの開始種別がアクティブなジョブの有無に応じて遅延自動開始または要求開始になると説明している。SCM 7040は設定変更の証跡として保存し、実転送や更新負荷は別の証跡で判定する。今回の正式EventAuditと過去HOLDを保全した。[BITS Startup Type](https://learn.microsoft.com/en-us/windows/win32/bits/bits-startup-type)

バックグラウンド転送はジョブ状態と通信量を別途観測する。サンプル間の短いジョブは見逃し得る。将来の恒久ルールを審査する場合は、実際の転送・更新・GPU障害の区別、イベントの構造と連続性、時刻、監視鮮度、試験中の性能外乱の判断を合わせて検討する。[About BITS](https://learn.microsoft.com/en-us/windows/win32/bits/about-bits)
