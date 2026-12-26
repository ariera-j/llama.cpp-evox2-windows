# B　実機・非GPU検証の判断票

開始ゲートは未承認。M-03 OPEN、実機状態と正式配置・計測はHOLD。A1からの自動進行を禁止する。各行に担当、UTCとJST、実行上限、端末・session、期待値、実測、成否、証跡の格納先とSHA、未解決事項を残す。

## B0　開始前

1. 別調査の終了と最新の運用者記録を照合する。A0の別session cmdの同一性、親子、残留、RAMとcommit両ランキング、異常履歴・更新・再起動・保護状態を確認する。調査を継続するHOLDと新規隔離試験の許容範囲を明記してから、接続、書込み先、期間、非GPU dummyの別承認を得る。不明なら停止。
2. 最新のGit管理文書、基準commit、tree、入力とZIPの外部SHA・CRC・SHA256SUMSを再照合する。受け取り側の自分の空作業先にコピーして検証。既存ツリー、旧runs、batches、owner、stop、バイナリ、モデルの事前台帳を記録する。稼働中の他作業を確認し、未説明の残留やロック時は中止する。
3. M-19を通常権限で小さく区切る。Top、出力量、時間を固定。PID、生成FILETIME、実行絶対パスを既知の生成記録と比較。短命親、子孫、同名別PIDも扱う。未知、通信途絶、期限超過なら再送を止め、対象・残留・RAMとcommit回復を有人照合。イベントはA0の末端・Boot・保持範囲から小ページで自然増分だけ監査する。正式位置を保存し、旧HOLDの判断票を保持する。

## B1　配置照合と静的準備

- 対象は有人通常ユーザー、Windows PowerShell Desktop 5.1 x64。新規空root C:\llama-build\automation\cum-a1-1226、通常権限で親の C:\llama-build\automation\Evox2-Attended.owner を新規作成できること、全祖先の再解析点、別名、短縮名、UNC、リンク、権限、NTFS、パス長を確認。衝突したら停止。隔離承認後、M-01-M-03-CUMULATIVE-A1-DEPLOY-20261226.zip だけを新規rootへ展開する。証跡と台帳をroot外に保管。配布用と試験用のツリーを分離。
- SHA-256は d58f5e4468957c4d20e5bd5a980638eaea4151c6c566a242f66c6f3e33363b43 。別経路で承認された DEPLOYMENT-MANIFEST.tsv のSHA-256は 218d1c86ef87e80009452afcb0d4d81a6d6435851efde2d6bec146f4882dd394 。offline/Verify-Stage.ps1 のソースと外部SHA確認後、StageRootに新root、Manifestに台帳、ManifestHashに上記値を渡す。130ファイル、通常属性、重複・追加・欠落0、BOMと5.1 ASTを照合する。別途全パスとpinを照合。外部329件は許可した読み取り方法で実体・長さ・SHA・パスを確認。ロード、センサー実行は対象外。未許可の読取り、旧配置依存、実体差はHOLD。
- launcher/Test-Preparation.ps1 -Mode Plan、単独21件、Invoke-AttendedBatch.ps1 のPlanで順序、上限、空白、引用、未定義、重複拒否と明示重複を確認。OFFLINE-PLAN.tsv と対照しREADY17、HOLD4を要求。実行前後の全ファイルに差分0、runs/batches/owner作成0。点検は別途、許可範囲でTargetLuidを渡さない静的CheckとStaticOnlyの実際の呼出先を確認してから行う。実行前にバイト・外部依存を検証する。新rootのHOLD列を維持。正式入口のRunとResumeはBの試験対象外。
- 検証用の別空ツリーで専用dummyのSHAを固定する。OFFLINE-MANIFEST.tsv、Windows専用修正とその差分・新SHAを記録。子とモデル・GPUへの経路が物理的に存在しないこと、試験Global・所有ファイル・pipe名・出力先が実環境と異なることを二者で確認。試験専用の置換を配布・承認ファイルに適用しない。

## B2　Windows限定の合否項目

|試験|受入条件|
|---|---|
|M-01 54、WindowsResource、C07|合成低負荷のJob。即時終了、境界前後、監視先行死、PID再利用、Job残留、期限、CSVゼロ・末尾不一致、死活、停止を独立採点。生成時に親子PID、時刻、絶対パス、Job、期限を保存。exit、receipt、samples、最終CSVが揃わなければ後続0。|
|M-02 168|保存XMLを用い、未知混入、同じID別内容、二重ノード、時刻、provider、本文欠落、再起動、128件と129件、後退、片側欠損を注入。System増分0、Application連続性、適格件数、preflight・解放直前・事後の継承を照合。|
|M-19 23|合成と承認範囲の読取を区別。Top制限・最大出力と時限、対象消失・同一性未確定を確認。危険な実障害や実メモリ枯渇を起こさずに注入する。|
|M-03 174、C10|Single対Single、Single対Batch、Batch対Batchを順逆、別root、同一・別sessionで競合。Global拒否・放棄・busy、所有ファイルの拒否・残留・reparse、親消失、旧入口併存を確認。許可は最大1、競合側の新規子0。有人が旧参加外を排除できなければ停止。ACLと権限を維持。|
|委譲|5.1のAdd-Typeと両端Win32 PID、session、FILETIME、path、binding、active、slotと親子証跡を確認。偽peer、短縮転送、接続遅延、PID・nonce・親子変更、予告STOP、生成直後・許可直前・解放前・Job中の親断を注入。誤release 0、異常後の後続0、残存を独立検査。|
|原子保存 C18|修正済みdummyで成功系と失敗系を分ける。NTFS Flush、Move、Replace、bak、tmp、読戻し、active、所有記録、記録不能を注入。HOLD保存成功時2、保存不能時1と残留、再入0を確認。|
|STOP・Resume C22|先頭・中間・最終でHOLD、停止と異常同時、生成境界、ラッチ除去、監督者切断、時間超過を注入。batches/<id>/stopは後続を止め、現在子の停止はruns/<run_id>/stopも使う。0はレビュー待ち、1は拒否・障害、2はHOLD、3は運用停止。二重Resume、boot・ID・列・SHA・承認・prefix・カーソル差を拒否する。正当な停止だけを証拠付きで再開し、進めた位置の理由を保持する。|
|セル間|RAM、commit、温度、CSV、間隔、期限、監視・Job、終了、残留、M-19、両ログ回復の欠落を合成。子の判定と必要な有人確認が次セルに間に合うことを実証。固定秒経過での通過、HOLDの自動再試行・飛越は失格。|

## B3　退出と引継ぎ

再度M-19とプロセス系譜、メモリ両ランキング、基準回復、両ログ、旧資産ハッシュと新規差分を照合する。停止、失敗、未知、別セッション拒否を記録し、未知対象の一括終了や所有欄の削除を禁止する。回復と全項目の有人審査でBを閉じる。C1、C2、SAVEは毎回別承認。未解決の項目はHOLDを引き継ぐ。
