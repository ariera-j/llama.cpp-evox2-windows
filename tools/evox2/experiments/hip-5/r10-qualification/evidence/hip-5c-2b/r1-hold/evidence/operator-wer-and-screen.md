# 運用者提出の読み取り専用証跡

Application 48866／48867（Event ID 1001）のReportIdと保存先末尾は `a2a8749e-1358-4043-aaab-74c04fce316b`。運用者が対象の `Report.wer` を管理者PowerShellで読み取り、同じReportIdentifierを確認。IntegratorReportIdentifierは欠測。EventTypeは `crashpad_log`、EXEは `MicrosoftEdgeUpdate.exe`、版 `1.3.327.23`、署名 `OnLogonLaunchError|edge-stable`、`0x80070002`、AppPathは `C:\Program Files (x86)\Microsoft\EdgeUpdate\MicrosoftEdgeUpdate.exe`。

EventTime `134414581024398576`（2026-12-11 19:21:42.4398576 JST）は、boot FILETIME `134414579665000000`（19:19:26.5000000 JST）の **135.9398576秒後**。現boot原発生として記録。厳格分類は48866が `new_wer`、48867が `indeterminate_wer`。既知再掲の補完手順の処置条件から外れる。通常権限側では原報告の独立ハッシュ照合なし。

R2F-B-R1のApplication 48477／48479では同じ署名の事象を、既存分類を維持して運用者による実験前の個別処置として承認した。今回は既存のその経路で、48866／48867の2レコードを特定し、記載の実験前の個別処置を承認。最新範囲の追加WERは0件。Updater本体は存在するが実機のファイル版は `1.3.319.41` で報告時と差がある。Edge Updateサービス個別照会はexit 5。再発やサービスの動作への影響は今後の実行前に再確認する。

運用者の画面確認ではWindows Update追加なし、StoreでHEIF画像表示オプションとStart Experiences Appの更新完了、Defender更新・スキャン停止、タスクマネージャーに目立つ異常なし。CPU 1%、使用中メモリ6.6 GB（21%）、利用可能RAM 25.1 GB、commit 8 / 128 GB、キャッシュ7.9 GB、ページプール465 MB、非ページプール841 MB、ハードウェア予約96.4 GB、ディスク1%、GPU 0%、19℃。実機ログではHEVC拡張とStore本体も更新成功。画面確認に併せて固定経路の観測、preflight、イベント差分を別途取得した。
