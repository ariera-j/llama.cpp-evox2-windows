# EVO-X2 エージェント運用ルール

Codex、Antigravity、OpenCode などが ThinkPad から EVO-X2 の専用 clone を操作するときに適用する。作業前にリポジトリの [AGENTS.md](../../../AGENTS.md)、現行状態の入口 [STATUS.md](../STATUS.md)（本書以下の詳細な安全規則に優先しない）、および今回の依頼範囲を確認する。

## SSH と Windows ACL

- 接続先は `evox2-runner@192.168.240.38`。SSH オプションは `-F /dev/null -o BatchMode=yes -o ControlMaster=no -o ControlPath=none -o StrictHostKeyChecking=yes`。ホスト鍵や認証の検証に失敗したら停止して報告する。認証情報は文書やログに記録しない。
- 作業 clone は `C:\llama-build\automation\llama.cpp-evox2-windows`。作業出力は `C:\llama-build\automation` 配下、ログは `C:\llama-build\_logs\codex`。2026-11-23 の ACL 確認では両領域への書き込みに成功し、`C:\llama-build\_archive` と `C:\llama\models` の直下ではディレクトリ作成が拒否された。
- 既存の r6/v1 worktree、共有依存キャッシュ `C:\llama-build\evox2-deps`、モデル、アーカイブ、SDK は保護対象。必要な読み取りや SDK の実行だけを行う。テスト用の一時ファイルには一意名を使い、その実行が作成したものだけを片付ける。

## Git と作業範囲

- `git status --porcelain` を確認し、更新やブランチ切替は作業ツリーがクリーンな場合に進める。指定された基準コミットを確認し、専用の作業ブランチを使う。main の更新は fast-forward のみ。競合、想定外の変更、ブランチ名の衝突があれば停止する。
- 既存のブランチを保持する。`git reset --hard`、`git clean`、force push は使用しない。commit と push は明示的に依頼された範囲でのみ行う。レビュー前は diff と status を提示する。
- ソースやビルドスクリプトの変更、configure・ビルド、依存の取得、ベンチマーク、モデル推論は、それぞれ依頼で認められた範囲で行う。モデル推論の際はバックエンド、モデル、入力、実行規模を個別に確認する。
- 両バックエンドとも自動検証は CLI のバージョン、デバイス列挙、マニフェスト照合まで。`test-backend-ops.exe` はビルド対象に含められる。自動実行と `-RunBackendTest` は禁止する。GPU 異常時の扱いは [既知の問題](KNOWN-ISSUES.md) を参照する。
- Codex 専用ラッパーの通常ビルドと configure-only は、レビュー済み b12651 の公式 BoringSSL / LLVM OpenMP が専用キャッシュにない場合に限り自動取得できる。preflight は検査のみで、`-Offline` は依存取得を禁止する。破損、取得元・ハッシュ・SHA 不一致、取得不能、未レビューの upstream 入力は configure 前に停止する。SDK や開発ツールの自動導入・更新は行わない。
- Codex 専用 clone のパスを維持し、ビルド先には短い未使用のディレクトリ名を選ぶ。長時間コンパイル時は Ninja の進捗、コンパイラのコマンドと PID、CPU 時間、メモリ、ログを保存する。変更を判断する前に同じ条件での再実行を避ける。
- 承認済みの完全 SHA を指定する場合は、`C:\llama-build\automation` 直下の短い登録 worktree でも外側ラッパーを使える。`-Worktree -SourceCommit <完全SHA>` を付け、先に `-PreflightOnly -Offline` で絶対パス長、Git、ACL、依存キャッシュを検査する。中断後は実機の状態ログと PID・開始時刻を照合し、再開は運用者が判断する。 [標準の実ビルド検証](BUILD-VALIDATION-20261126.md)

## GitHub 書込み認証と転送（2026-11-29 運用者方針）

- ThinkPad上の各エージェントからのGitHubへの書込み（push）はEVO-X2側の既存の認証済み環境を経由する。ThinkPadからの公開リポジトリの認証不要な読み取りは可。ThinkPadに新しいGitHub用SSH鍵、PAT、credential helper等を追加・設定せず、既存のSSH鍵、パスフレーズ、ACL、sandbox、ホスト鍵検証を維持する。認証失敗時は停止し、運用者の判断を待つ。認証情報のコピー・内容表示・公開は禁止。
- controller側だけで作成した文書やツールを保存する場合、既存コミットを再生成せず、必要に応じてgit bundleでEVO-X2へ転送する。転送前後のSHA-256、bundleの前提・対象コミット、変更範囲、GitHub側refを照合し、既存worktreeを変更せずfast-forward pushする。具体的な手順は[ランブック](RUNBOOK.md#controller-で作成したコミットの-evo-x2-経由-push)を参照する。
- 実機SSH/SCP禁止の作業とGitHub保存の依頼が両立しない場合、ローカルコミットを保全して停止し、文書転送・pushだけの許可範囲を確認する。実機ビルド・推論等の許可に拡大しない。通常のSSHやpush失敗に対して認証設定を自己判断で変更せず、自動再試行・自動再接続を行わない。

## 文書の正本と同期

- GitHub の `main` を共通ドキュメントと確定済み調査記録の正本とする。作業前に GitHub の `main` の SHA を確認し、[運用ルール](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/main/docs/evox2/automation/AGENT-RULES.md)、[実機環境](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/main/docs/evox2/automation/EVOX2-ENVIRONMENT.md)、[ランブック](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/main/docs/evox2/automation/RUNBOOK.md)、[既知の問題](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/main/docs/evox2/automation/KNOWN-ISSUES.md) と対象の検証記録を読む。必要な運用文書を確認できなければ停止して報告する。
- GitHub 側の対象 ref が指定 SHA と一致し、実機 clone の remote-tracking ref だけが古い場合は、承認範囲内で該当 ref を fetch し、指定 SHA と再照合できる。GitHub 側の SHA が異なる場合、fetch 後も不一致の場合、または作業ツリーに想定外の変更がある場合は停止する。main の一括 merge と強制 reset は行わない。
- 性能計測の計画・実行前に GitHub の `main` にある [BENCHMARK-RULES.md](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/main/docs/evox2/automation/BENCHMARK-RULES.md) を必ず確認する。
- 共通の計測ツールは GitHub の main を正本とする。実験ソース、実験固有の計測・検証スクリプト、未採用パッチは作業ブランチに置く。確定した Markdown、結果 CSV、マニフェスト、実行ログの必要な部分を文書専用コミットで `main` に反映する。実験で使用したブランチ、ソース SHA、ビルド識別情報、実行条件、生ログの所在を記録し、実装やスクリプトの参照は実行時のコミットに固定する。
- 共通のビルドツールは GitHub の `main` を正本とする。現行製品と実験ブランチへは採用コミットと対象パスを固定し、差分を確認して取り込む。ビルド元の製品 SHA とツールの採用元を記録する。詳しい手順は [ビルドツールの統合記録](BUILD-INTEGRATION.md) を参照する。
- 計測結果の後日検証に必要な集計・解析スクリプト、再現手順、重要な派生データは、報告書と併せて GitHub の `main` に保存する。実験専用の解析スクリプトは報告書にひも付け、汎用ツールは共通ツールとして管理する。重要な成果物が ThinkPad の一時領域にしかない状態で作業を完了しない。
- 巨大な生ログや公開に適さない情報は GitHub に直接保存せず、報告書に公開可能な範囲で保全先と再解析方法を記録する。
- 同期前に、GitHub の `main`、作業ブランチ、実機 clone の HEAD・作業ツリー・追跡先と ahead/behind を確認する。既存の未コミット変更は退避して内容を照合し、取り込み済みと確認できた差分は同期後の blob で検証する。競合や採否を判断できない差分は保持し、対象パスと理由を報告する。
- 共通の運用文書は `main` の該当ファイルを現行作業ブランチに文書専用コミットとして反映する。同期前後で文書以外の差分が空であることと、実機の HEAD が対象の追跡先と一致することを確認する。過去の実験ブランチと固定 SHA の記録は当時の状態を保持する。世代別の調査記録は [EVO-X2 文書索引](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/main/docs/evox2/README.md) を参照する。

## P-MODE 管理者タスク

- 計測側はMethod ID 2の読み取りだけを行い、直接取得に失敗したら既存の `\Evox2\PModeProbe` をCOMで引数なしで起動する。
- 管理者タスクは `C:\Program Files\Evox2\PModeProbe` の保護済みコピーを実行する。Codexはこの配置のファイル、タスク定義、DACL、ユーザー権限を変更しない。GitHub上の変更を反映する場合は、管理者が差分・SHA-256・ACLを確認する。[P-MODE 読み取り運用](PMODE-PROBE.md)

## PowerShell コマンド承認ルール

1. 実機操作の承認画面では、人間が内容を確認できる平文コマンドを優先する。
2. 未レビューの長い `-EncodedCommand` を直接承認させることは原則禁止する。
3. 複雑な操作はレビュー可能な PowerShell ファイルに分離する。
4. PowerShell ファイルは UTF-8 BOM 付きとし、予約変数 `$input` を使用しない。
5. 転送前後の SHA-256 を照合し、平文の `-File` 呼出しを優先する。
6. エンコードが不可避の場合は、事前にエンコード前の全文、目的、対象、実行範囲を提示し、実際のエンコード済みバイト列との一致を確認する。
7. 既に独立レビュー・ハッシュ固定された監督ツール内部のエンコード処理は許容する。
8. 承認回数削減のために認証・権限・sandbox・恒久許可リストを変更しない。
9. 操作集約時も個別コマンドの終了コード、停止条件、ログ回収を省略しない。

## 実機調査の負荷と中断時の確認

- Codex と Antigravity は読み取り専用の調査でも CPU・RAM・commit を消費する前提で実行する。既存ログは必要なファイルに絞り、現行の SCP 許可範囲で ThinkPad へ取得して解析する。既存 ZIP がある場合はその ZIP を取得する。実機側での再圧縮は避ける。
- 実機上での大量 CSV 読み込み、ログ全件取得、PowerShell の複雑なオブジェクトの直接 JSON 化を避ける。JSON は必要なプリミティブ値を明示的に抽出して組み立てる。実行前に取得・出力の件数、文字列長、出力バイト数の上限を用途に応じて決める。超過時は明示的に中断するか、不完全と記録する。
- SSH クライアント側のタイムアウト後は無条件に再試行しない。終了コードに加え、対象と親子プロセスの同一性、残留、空き RAM と commit の回復を確認する。残留が疑われる場合、または判定に必要な情報を取得できない場合は計測開始を HOLD とする。[確認手順](RUNBOOK.md#実機調査の中断と計測直前の確認)

## 長時間・多段階タスクの途中成果保存ルール（2026-12-15 追記）

利用枠枯渇等に備え、**長時間・多段階の独立タスクに限り**以下を標準適用する（短時間の単純タスクには過剰な記録を要求しない。チェックポイントごとの共有 ZIP 作成や GitHub push も要求しない。既存の承認・権限・実機安全ルールと整合させること）。

1. **開始時**: 作業ディレクトリの絶対パスを提示し、`PROGRESS.md`、`RESUME.md`、`FINDINGS.tsv`、`SOURCE-MANIFEST.tsv` を用意する。
2. **実行中**: 重要な確認結果を得た時点で随時保存し、利用枠枯渇直前の一括保存に依存しない。状態は `DONE` / `IN_PROGRESS` / `TODO` / `BLOCKED` を区別し、次の具体的作業・参照パス・固定 SHA・未解決事項を記録し、事実と仮説を分離する。
3. **引継ぎ時**: 既存成果を削除・初期化せず、固定入力と重要な結論を再確認した上で正常な取得済み資料を再利用する。先行エージェントの結論を無条件に追認しない。
