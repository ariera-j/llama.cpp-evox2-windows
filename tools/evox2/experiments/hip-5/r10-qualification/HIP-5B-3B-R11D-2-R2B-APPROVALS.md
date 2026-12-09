# 運用者承認記録

- 案B契約を承認。GPUとP-MODEの独立サンプリング、起動・終了時の固定監査、実行中の保護対象無変更を含む。実機runは個別承認。
- 現boot 73337の開始前イベントをGPUなし診断に限り個別処置することを承認。P-MODE Performance、Windows Updateのインストール中・待ち・再起動待ちなしを実機画面で確認。host-ready 1回とhost-task 3点1 runを承認。
- 同じ開始前イベントの無害CPU正常・切断試験限定処置を承認。専用overlayによる正常試験1回と、正常PASS後にmeasure・worker identityを確認して行う所有制御SSH子の切断1回をそれぞれ承認。

案BではGPUとP-MODEともに1,400 ms周期、鮮度4,500 ms、WRITE_AGE 250 ms。GPUはnative PDH、応答・合成幅1,000 ms。P-MODEは単一フライトで応答・観測幅2,500 ms、新規タスクインスタンスのMethod 2／Performanceを照合する。最初の直接WMI確認後はScheduledTaskOnly。新鮮なPerformance成立までworker起動不可。鮮度の起点は観測開始QPCであり、CapturedAtより保守的。4,525 msは設計上の検出時間で、Windows実行遅延は別途発生し得る。同じP-MODE鮮度窓に複数のGPU観測が入り得る。サンプル間の一時的なP-MODE変更と復帰、保護対象の一時的な変更と復元は観測できない場合がある。
- 同じ開始前イベントのB3-2限定処置を承認し、画面再確認後にread-only GPU probe最大3起動の1 runを承認。
- small-2-validの固定DLL閉包とプロセス内検索環境を承認。同じ開始前イベントのsmall-2-valid限定処置と、当初capsule SHA-256 `5d2bf02cfbe9c910225e4151a7d5b57e0901e334c47a9a48de975844f9f33291` の1回を画面確認後に承認。起動前のイベント差分により、このcapsuleでの起動は0回。
- 起動前に追加されたSystem 73523–73526（DistributedCOM 10016、レベル3）をsmall-2-validの開始前イベントとして個別処置することを承認。System 73526／Application 48284と別の隔離パスに拘束したcapsule SHA-256 `8d8c3c8b06224dad70df129584127e614a80451dc0553b033940ac1516a21216` の1回を画面再確認後に承認。
- その後のApplication 48285／48286は既存のSecurity-SPP許容条件に一致。設定したカーソルと承認済みcapsuleを保ち、開始前と正式runで既存EventAuditに処理させる。
