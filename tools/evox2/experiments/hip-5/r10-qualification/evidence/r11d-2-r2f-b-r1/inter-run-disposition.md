# 実験間イベントの事前評価

R2F-Bの元証跡は共有ZIP（SHA-256 `f7a38e392fb2734caf748419d3577a0a66345798a2470147626e817db777d957`）内の `evidence/delta-System-en.xml`、`evidence/delta-Application-en.xml`、`evidence/delta-classification.json`。元の厳格分類は414件、safety_hold 282、既知WER 117、allowed_info 15。今回は System 73760–73763 と Application 48513–48557 を追加し、連続した49件で厳格分類は safety_hold 6、既知WER 39、allowed_info 4。全463件のRecordID、発生UTC、Provider、EventID、Level、厳格分類、元XML、評価グループを `inter-run-event-assessment.tsv` に記録した。

| グループ | 件数 | 事前評価 |
|---|---:|---|
| WER-R3B | 156 | 既存固定台帳39件と識別子・時刻が一致。R2F-B範囲117件と追加区間39件。新しい障害の根拠は見つからなかった。 |
| SHUTDOWN-ISSUES | 4 | System 73528のDCOM待ちと73531のOpenSSH終了、Application 48334のSearch通知不達と48335のVSS失敗。終了要求とKernel-General 13の間に発生。VSSの0x8007045bはシャットダウン中を明示。現bootのSSH接続は成立し、Search起動とVSSのスナップショット作成開始・アイドル終了が後続する。元の異常終了記録は保持。 |
| SHUTDOWN-AND-LOG-TRANSITION | 23 | 明示的な電源断要求、ログオフ、イベントログ停止・再開、DHCPと無線停止、正常終了のbootフラグ。起動と終了の境界をRecordIDに加え元時刻で確認。 |
| BITLOCKER | 2 | 73572、73574はboot開始約1.4秒後の鍵取得エラー。以降のNTFS正常、TPM正常、現在のBitLocker無効という従来設定を照合。原因は不明。状態変更と反復は観測していない。 |
| GOOGLE-UPDATER | 2 | 73680、73681はバージョン固定先が欠けた2つのUpdaterサービス。該当バイナリは現在も欠けている。第三者Updaterの残件で、対象GPU・監督・Windows保護サービスの依存ではない。 |
| BOOT-SECURITY | 3 | 73684のWESP読み込み失敗は旧bootでも73470に記録。73690、73691はFirewall設定読取エラー。現在はMpsSvcとWinDefendが稼働し、Firewall全プロファイルON、WdFilter RUNNING、Defenderの定義更新が成功。運用者も保護画面を確認。WESP自体のロード状態は照会権限不足で未取得。繰り返す起動時症状として保全する。 |
| MAPS | 1 | 73725はMapsBrokerがコード50で停止。現在も同コードで停止している。地図サービスの残件で、対象ワークロードや監督機能への依存は確認されない。 |
| EDGE-UPDATE | 2 | 48477と48479は同じReportId、同じEdge UpdateのOnLogonLaunchError、0x80070002。48479のStorePathはNULL。WERの厳格分類はそれぞれnew_wer、indeterminate_wer。Edge Updateの実行ファイルは現在存在し、後続区間に同一障害の再発はない。GPU・OS障害の裏付けなし。 |
| SECURITY-UPDATE | 12 | KB2267602 1.465.30.0 と KB5007651 10.0.29700.1004 のダウンロード・開始・成功を元タイトルで別々に照合。Defender Operationalにも定義更新成功。最後の事前確認ではwuauserv停止、競合・再起動待ちなし。 |
| DCOM-ACTIVATION | 5 | 現boot開始に近い10016はCOMのローカル権限要求拒否。対象クラスの設定修正や例外は導入せず、後続のSSH・P-MODEタスクCOM・観測が成立することを確認。 |
| APPX-STATE | 10 | AppRuntime／SecHealthUIの旧フォルダ削除とAppModelの状態保存・作成エラー。Windows Securityの画面確認とサービス・Firewallの観測は成立。後続取得区間で同種の再発なし。 |
| VSS-INFORMATION | 2 | 48514のスナップショット作成開始と48518のアイドル停止。現bootではVSS Level 2再発なし。開始ログ単独からバックアップ完了までは判断しない。 |
| DATA-SHARING-RECOVERY | 6 | ESENTのDSTokenDB再生、回復成功、アタッチが同一系列。物理ストレージまたは対象RAM障害を示す記録なし。 |
| SPP | 33 | ライセンスサービスの起動、状態確認、ポリシー重複・除外、RulesEngineによる時刻指定、移行成功。関連する障害の連続発生、GPUまたは監督処理への影響は観測していない。 |
| SERVICE-START-STOP | 8 | User Profile、WMI、Edge Update、EventSystem等のライフサイクル記録。EventSystemの重複出力抑制通知はログ契約を変更した証拠には扱わない。 |
| TRUSTLET-TIME | 4 | 73760、73761、73763はSTATUS_SUCCESSの分離プロセス起動・終了。73762は非Hyper-VゲストでのVMIC時刻プロバイダー停止。先行イベント73742はNtpClientの有効時刻受信。 |
| OS-BOOT-AND-HOST-STATE | 190 | 起動・電源・CPU能力通知、TPM/NTFS、FilterManager、成功や状態通知を伴うネットワーク・Hyper-V・HTTP・サービス処理等。新規WHEA、BugCheck、Displayリセット、異常電源断、資源枯渇を示す該当記録はない。 |
 
実験前に固有の記録を個別処置するR2Bの承認方式を適用する。既存EventAuditの厳格判定、WER台帳、過去のHOLDを変更しない。承認済み範囲は今回のboot内の明示カーソルまで。基準点以降のイベントに従来の厳格監視を適用する。

[MicrosoftのWESP概要](https://learn.microsoft.com/en-us/windows/win32/wesp/windows-endpoint-security-platform-portal)
