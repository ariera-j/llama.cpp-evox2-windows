# HIP-I3-B2-1 外部安全監督

**実モデルロードは HOLD。** このパッケージは controller の実行管理、Windows 用監督の非モデル経路、B1 接続と総合判定のオフライン検証、実監視への接続設計を収録する。

| モード | 処理 | 結果 |
|---|---|---|
| `pre-audit` | 将来の Windows 読み取り専用監査。承認済み実行物の SHA、RAM/commit、WDDM、paging、ディスク、P-MODE、起動時刻、イベントカーソルを取得 | `HOLD` または取得失敗 |
| `non-model` | 将来の Windows 非モデル試験。固定 Python dummy、Win32 イベント、合成監視 | `NON_MODEL_PASS monitor_source=synthetic`、`FAIL`、`UNCONFIRMED` |
| `offline-mock` | Linux プロセスと合成ログ。SSH をローカルパイプに置換 | `MOCK_PASS`、`FAIL` |
| `model` | controller、PowerShell、supervisor の実行入口で拒否。監査 CLI の model scope は保存済み証拠のオフライン再生 | `HOLD` または再生証拠の `FAIL` |

`NON_MODEL_PASS` は非モデル監督、通信、イベント、保持対象childの管理、raw回収の合格。監視値は `monitor_source=synthetic` で、実測RAM・WDDM・ADLXとして扱わない。pre-auditは `HOLD verified_scope=read_only_pre_audit` を返し、実機健全性や実モデル容量の合格判定を発行しない。

## 構成

- `run_hip_i3_load.py` は一回の plain SSH 呼出し、lease 応答、状態取得、明示ファイル名での SCP 回収、監査結果の保存を担当する。I1/I2 の SSH オプション、厳密な JSON、実機提示 SHA とローカル原バイト照合のパターンを引き継いだ。fixture 実行経路から独立した。
- `Invoke-HipI3LoadSupervisor.ps1` は固定 staging、既存ユーザー SID、Python と7本の staging ツールのハッシュを確認する。 `hip_i3_supervisor.py` は Win32 とポータブル mock で同じ deadline 状態機械を使う。 `Get-HipI3PreAudit.ps1` は標準 Memory、OsStartup、P-MODE モジュールを利用する。
- `hip_i3_contract.py` と `approval.schema.json` は承認の構造、scope、run ID、型・範囲・来歴を定義する。重複キー、非整数、未知のキー、大小文字で同じ Windows パス、期限、ハッシュを検査する。承認ファイルと期待 SHA-256 は実行の外から渡す。
- `hip_i3_b1_interface.py` は B1 の argv と設定展開、最初の `limits` / `driver_ready` の照合を提供する。 `audit_hip_i3_load.py` は回収済み証拠の再生と固定 B1-1 `audit.py` の呼出しを担当する。
- Windows向け異常注入は `windows_dummy_fault_harness.py` と `Invoke-HipI3DummyFaultHarness.ps1`。通常入口と別に、`fault-approval.schema.json` のダミー専用一回承認を要求する。`WINDOWS-NON-MODEL-TEST-PLAN.md` に実行案と確認条件を記録した。
- `MONITOR-INTEGRATION.md` は標準監視器の実 Windows 接続と必要な追加インターフェース、`BUILD-HANDOFF.md` は次工程の承認順序を記録する。

## オフライン再現

`SHA256SUMS` を確認する。隣接する `hip-i3b1/` がある環境では次で再現できる。

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v
```

単独展開したレビュー ZIP では同梱の B1-1 ZIP を下記 SHA に照合し、別ディレクトリに展開する。 `HIP_I3_B1_DIR` にそのディレクトリを指定して同じテストを実行する。

```text
HIP-I3B1-1-REVIEW-20261129.zip
db6b81d68f2bdd497530b9e1efe0ca06c04654557dad4b4b331b3ca3521bfeb2
```

Linux fixture は `/proc` の PID と start tick、排他的ファイルを使用する。Windows イベントと creation FILETIME の動作確認は別工程。テストは生成した合成条件を一時ディレクトリで扱う。仮想tickの境界試験と実子試験は期限を分離した。実子用はready 5,000 ms、heartbeat 6,500 ms、wall 12,000 ms、上流lease 1,600 ms、grace 700 ms。1,100 msの起動遅延も一時コピーで試験する。Windows承認の値はこのfixtureから採らない。

## 実行契約

`new-id` は UUID v4 の32桁を生成する。将来の Windows 試験で承認が成立した場合、承認記録を controller 用と staging 用に同一バイトで用意する。記録に run ID、scope、有効期限、1回、絶対パスとハッシュを含める。JSON schema に加え、Python の validator がパスの同一性と項目間の制約を検査する。非モデル試験と将来の実モデル実行には別々の scope と承認が必要。

Windows Python はレビュー済みの64-bit CPython を既存ポリシー下で選ぶ。対応ランタイムの可用性、実行物の write ACL、DLL/標準ライブラリ、OpenSSH からの親子標準入出力の継承は次工程で確認する。明示の staging は `C:\llama-build\automation\hip-i3b2`、その下の `approvals\<run-id>.json` は承認済み入力。出力は `C:\llama-build\_logs\codex\hip-i3b2\<run-id>` と controller 側の新規ディレクトリ。既存のルートと安全ポリシーを運用者が確認する。同一 ID の出力ディレクトリが存在すれば実行拒否。ローカルとリモートの証拠を保全し、終了時に SCP は1回だけ明示ファイルを回収する。切断などで terminal レコードが得られない場合は `UNCONFIRMED` とし、保全・終了確認は運用者判断となる。dummy supervisorは閉じた原ログのmanifestをrunディレクトリの隣に保存する。

## B1 接続

固定 argv は `evox2-model-load-diag.exe <absolute-model> <absolute-new-jsonl> <absolute-config-json> <absolute-reference-json> none <lease-prefix>`。初回の候補は明示 `none`。B1 の `mmap` / `auto` インターフェースは維持する。supervisor PID、creation FILETIME を外部の承認限界に加え、独占作成で設定を保存して閉じ、バイトハッシュを採る。run 由来の `Local\Evox2I3Load-<32hex>` に manual-reset の start/stop と auto-reset の heartbeat を未通知で作り、衝突を拒否する。Win32 作成時は既存の実行ユーザー SID を owner/保護 DACL に設定する。

将来の B1 接続では絶対 bin、新規出力、標準出力/標準エラー分離、依存ファイルと環境を固定する。監督の保持ハンドルで照会した PID/creation FILETIME と、B1 の `limits` および `driver_ready` を照合する。start 条件が揃うと heartbeat を set し、続けて start を set する。実装済み非モデル経路は同じイベント制御を使う。モデル起動前に必要なライブ監視については接続設計を参照。

## 時間と停止

- **上流 lease**。Windows supervisor が各 challenge の nonce と `GetTickCount64` による絶対満了を決める。未応答 challenge は一つ。controller が同じ SSH パイプで challenge を読んで応答する。実機は以前の満了と新しい challenge 満了の両方より前に到着した応答だけを受理する。遅延で届いた応答に新しい期限を付けない。EOF と通信障害には stop、到達確認できない断線には lease 失効で stop。通信スレッドはイベントや監督状態を書き換えない。
- **下流 heartbeat**。監督ループが上流 lease、監視サンプル鮮度、wall、ready、下流期限を確認して発行する。stop に遷移すると発行を終了する。B1 は auto-reset の通知を自分の協調点で消費する。
- **wall**。監督側は子作成呼出し直前を起点にし、子のブロック状態から独立して期限を判定する。driver の boot tick 差分も監査する。wall、上流 lease、下流 heartbeat、監視最大欠測、協調 grace、終了確認は別の期限。
- **cleanup**。stop を最初に set し、PID と creation FILETIME を保持ハンドルから再確認した場合だけ、grace 後にそのハンドルを `TerminateProcess` に渡す。子終了はハンドルの終了状態と実終了値で確認する。Windows CPython の `Popen._handle` を使うため対応 CPython は非モデル試験で固定する。Job Object は使っていない。監督自体の強制終了、OS やドライバーが停止して終了を確認できない場合は運用者確認待ち。B1 の supervisor ハンドル監視と heartbeat は協調点の防御として残る。生存 child がいる場合、書込み中のファイルは確定済み manifest から除外する。

期限のレビュー候補は上流 5,000 ms／更新 1,000 ms、下流 7,500 ms／発行 250 ms、ready 5,000 ms、RAM 最大欠測 1,000 ms、通常監視と ADLX の最大欠測 各 4,500 ms、grace 5,000 ms、追加終了確認 5,000 ms、wall 900,000 ms。B1 API サンプル最大値は取得時間の実測で定める。合成 fixture の数値は短時間再現専用。

## 総合判定

実行外の承認、来歴、PID/FILETIME、監督履歴、B1 時系列、実終了コード、監視と回復、既知 GPU/OS 障害、両端の原バイトを全て検査する。B1 `PLACEMENT_PASS` と FAST 50/50・FP3 16/16・全1,239件は配置証拠。監督側の spawn/exit の全時間と実 deadline、driver 最初・最後の単調時計差をそれぞれ `wall_ms` と比較する。壁時計の相互差や driver の `checks.lease` だけで認定しない。期限や経路が不明な run、途中停止、強制終了、原ログ不一致は成功判定から外す。本版は標準監視 adapter と実機証拠の独立レビューを残しているため model の成功を発行しない。
