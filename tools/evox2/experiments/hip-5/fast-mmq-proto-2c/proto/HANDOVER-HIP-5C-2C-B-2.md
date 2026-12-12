# Neon / Hydrogen への引継ぎ

B-1 は Linux オフラインまで。Windows 作業・GPU 実行・数値契約の正式適用は未承認。自動移行しない。変更一覧・hash は MANIFEST.json、全体照合は SHA256SUMS。BUILD-WINDOWS.md の順に転送、別配置、ビルド、静的監査を実施。診断版と計測版を混在させない。

1. 現在の boot・LUID・カーソルを再取得。レビュー記載の boot 75002 は履歴。旧 boot の binding や許可は流用不可。既存 B3-2 適格化、正式 EventAudit（前回正式 System 74533 / Application 48988 以降の未監査差分全体）、更新関連プロセス、正式 check、Performance Method ID 2、既存安全・lease・期限・回復契約を確認。手動点検で代替不可。正式監督は固定 main の candidate-source/live と r1、PMODE-FRESHNESS-2。権限・監督変更や DLL 強制ロードでの回避禁止。
2. 運用者の数値契約承認と各実機工程の承認取得後、診断用 PP_A0_MMQ_DIAG=1 で verify small-valid → small-edges → small-sentinel を個別に実行。T=2, active=32, seed=1, warmup=samples=first_step=0。valid と sentinel は pitch=2048 offset=0、edges は pitch=40 offset=40、追加の境界確認は 2048/4、T=16。既存18引数の承認済み capsule から実行する。各回の終端確認前に次を開始しない。
3. 診断は最終 op または replay 同期後、計時外に D4 と map を読み戻し、全有効列について expert、重複・欠落、src=dst、20ブロックと12 padding ブロックの全 q および scale bits を検査。最初の差で stderr に n、block、i（-1 は scale）、cpu、gpu を出して失敗。全 sentinel の場合は有効列0を検査。別承認で balanced-fixed T=1024 active=512 verify も確認し、26,416タイを含む直接照合を行う。診断版の時間を性能値に使わない。非診断版も別 pin、small 順次再確認後に A/B へ。
4. 各試作 run で監督 PASS、全点 Stage 1、内部 census H3N_ALL 11/11、外部5 DLL、safety_hold=0、新規イベント0、回復3点、terminal-confirmation、両 lock 解放を確認。BLAS 計算を通らないため遅延 DLL の実ロード状況に注意。欠落は停止。保存済み run を監査する例を示す。

~~~powershell
$work=Join-Path $runRoot "worker\$runId"
python verify_mmq_sidecar.py "$runRoot\capsule.json" "$work\result.json" "$work\mmq-numeric.json"
if ($LASTEXITCODE -ne 0) { throw 'FAST MMQ FAIL' }
~~~

5. 初回は同一 boot・同一監督・同一 P-MODE・同一 fixture で baseline 1プロセス完了後 prototype 1プロセスのみ。balanced512-fixed の実引数は timing balanced-fixed 1024 512 2048 0 1 5 20 0 2147483648 2147483648。cold 1、warmup 5、steady 20、replay 1。baseline は C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe、SHA-256 b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5。既存正式値 46.4916 ms、CV 1.081%、F32 FP64 1546/1546、hash 1cf617311d189595。試作の hash は別系列。明確な改善と正式検証成立を確認してから追加各2プロセスを判断。6件一括起動禁止。追加時は交互に実施し系列内 hash 再現、各60点 median/mean/IQR/CV、プロセス中央値の中央値、同一 boot 比と既存値比を記録。単 op の結果をモデル全体に外挿しない。
6. 異常時は既存停止・回復手順を優先。ビルド manifest、argv、dry run、dumpbin、ISA、stderr/stdout、HIP API 名・エラー番号、sticky bit（1 不正 ID、2 列上限）、診断差、run identity、plan、schedules、ops、両 JSON と tmp 状態、監査出力、census、イベント範囲、回復・終端証跡を保存。秘密情報を除外し実装担当へ返す。閾値緩和や無断再実行は禁止。
