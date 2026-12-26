# 配置契約と再計算記録

新しい空の C:\llama-build\automation\cum-a1-1226 に限定して launcher と tools を並べる設計。旧ツリー、既存の計測結果、実行ファイル、モデル、入力は保存する。異なるrootに置く場合は全絶対パスと上位ハッシュを作り直し、回帰から再審査する。

1. tools/evox2/benchmark/Monitor-LlamaProcess.M01.ps1 はM-01の原版から別名でバイト複製。監視とJobの責務、PID再利用、最終標本、CSV、receipt、wallと強制停止期限を保持。M-19の tools/evox2/experiments/m19-investigation/Read-Evox2InvestigationState.ps1、Memory、Safetyもバイト照合。M-02の Read-PpEventDelta.ps1 は保存版を使い厳格XML条件を保持した。
2. 旧ツール132行を LEGACY-TOOL-MAPPING.tsv に対応付けた。23同一、94 BOM追加のみ、監視別名1、試験専用12、外部2。更新後のTOOL-PINS.json 121行のうち119件は隔離先のパス、サイズ、SHAを確認し、外部2件は既存定義を維持。Windows用125本のUTF-8 BOM、JSON 5本のBOMなしを確認した。親と子の配置先は launcher 直下、ツールはその兄弟の tools 以下。点検・監視・安全ガードの旧root参照を外した。
3. ケース21件、実行環境、固定入力のJSONをバイト保存。TOOL-PINSを点検に埋め込み、その点検、M-02、M-01、ゲート、承認列、ケースを子で固定。親は子と点検、M-02、ゲート、承認列、ケースを固定。親自身は外部台帳で照合しResumeのidentityにも含める。既存のRAM、commit、温度、監視間隔、watchdog値とイベント分類は保持。Planは構成表示で終了する経路がある。初回には必ず外部台帳も照合する。
4. PIN-VERIFICATION.tsv は埋込16件とツール121件。135件をローカル実体と照合、外部2件をDEFINEDで区別。EXTERNAL-DEPENDENCIES.tsv の329件はROCm 274、Vulkan 19、共通23、モデル3、入力8、センサー等2。実機再照合はBの範囲。モデルと入力は定義中の掲載順、パスは配置JSON参照。外部EXE、DLL、モデル本体、実行履歴、テストは配置ZIPから除外。
5. 承認内容を変更する際は新しいレビュー版で承認列 → ゲートと親子の承認値 → 子のゲート値 → 親のゲート・子の値 → 台帳 → 配置ZIP → 外部SHAの順で固定。固定入力の変更は対応する葉へ戻る。承認後に配布先で直接ピンを書換える運用を禁止する。

## 入口の照合値
- Monitor-LlamaProcess.M01.ps1  f77292f7907e624b94ae72014ca5f05da50555c8854eacf8a600a38a634e7423
- Read-PpEventDelta.ps1  a2d3d3c9594cccdd04362bf75885da88699b22eff9344c0b20415205bba99a1f
- Read-Evox2InvestigationState.ps1  d5aee8c95edc5de2fb4e1ba924b3f27af95d7fb7a494f7165f6e9e8bda23d4cc
- Evox2.SafetyGuard.psm1  1c8d9b80e006aa53eb650e2e4f077e290414efc974cc2b810f4a6b1d3768d9fb
- TOOL-PINS.json  116b81b4ba1da50b0e09b40abd397343c22c24964b64e974fde4949f03babf90
- Test-AttendedInputs.ps1  eb97b108eae11a6d8f29f3700bf4ace9ea4e44cd231d159c478404e726f32fad
- Evox2.AttendedGate.ps1  85baf48d129553162aede3c60511686cb690f419edc405a924f6fa7d57d22b2b
- Invoke-Attended.ps1  d947c053070f5e40ec869187a54f32523f6cbaf6cd19a124e19f20041f355882
- Invoke-AttendedBatch.ps1  876f64d7fc5735b7685f0f65675b3b60998cb62fa9e9191b871aca4984a063a0
  
台帳SHA-256 218d1c86ef87e80009452afcb0d4d81a6d6435851efde2d6bec146f4882dd394  
配置ZIP M-01-M-03-CUMULATIVE-A1-DEPLOY-20261226.zip  
SHA-256 d58f5e4468957c4d20e5bd5a980638eaea4151c6c566a242f66c6f3e33363b43
