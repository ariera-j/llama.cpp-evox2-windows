# HIP-5B-3B-R11C-R1 オフライン限定修正・検証報告

**判定：R11C-R1 オフライン PASS（Windows 実機適格化 PASS / HIP-5C 開始許可ではない）。R11D への引き継ぎ候補を確定した。**

## 1. 固定入力と基準照合

- **GitHub `main`**: `a111fd7d32ad23ac30c894899e129a31c4744535`（Tree: `76b7231717e4db91ef59f39fce01cf3a322cc2ae`）— ローカル参照リポジトリ `./rules-main` と一致。
- **基準 R11C レビュー ZIP**: `HIP-5B-3B-R11C-REVIEW-20261209.zip`（`557,673 B`、SHA-256 `d97024b2ba91d116c7d14c7b267c1247d275f0065d686da17a721301aae9cd03`、CRC エラー 0、内部 `SHA256SUMS` 143/143 一致）。
- **固定 R11C 後継 EXE（参照固定・変更/再ビルド/起動 0 回）**:
  - Windows 配置先: `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`
  - サイズ: `162,304 B`
  - SHA-256: `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`（R11C ZIP 収録 EXE と一致確認済み。本 ZIP には重複収録しない）
  - PE32+ x64、直接 HIP import なし、Delay Import Directory 空、直接依存 DLL 14 本は R9 と一致。
- **変更範囲**: `candidate-source/` 配下の限定 4 ファイル修正（`r1/run_pp.py`, `live/connect.py`, `live/external_lease.py`, `live/Invoke-PpConnection.ps1`）および新規 1 ファイル追加（`live/ssh_control_driver.py`）。`pp-source/`、GPU 観測、P-MODE、安全閾値、回復 30 秒窓、`internal-census-v1` 検証、R11C 修正済み成果はすべて無変更・維持。

## 2. 終端判定の一元化と単一終端確定点（Commit Point）

### 2.1 R11C での問題と R11C-R1 での解消

- **旧問題（R11C で再現済み）**: `connection_token` 経由の実行でも R1 (`run_pp.py`) が単独で `run_dir/outcome.json` に `state: "pass"` を書き `pp-a0-admission.lock` を先に解放していたため、その後の `external-lease-summary.json` 書込み失敗や lease 失効で connector が `hold` になった際に「connector=`hold`・connection lock 残存・admission lock 消失・R1=`pass`」という不整合が生じていた。また `run_pp.py recover` は `run_dir/outcome.json` しか見ず、connector 側の `hold` を反映していなかった。
- **R11C-R1 の修正**:
  1. `connection_token is not None` のとき、R1 (`run_pp.py`) は `pp-a0-admission.lock` に `{"run_id", "connection_token", "owner_mode": "connector_deferred", "pid", "created_utc_ns", ...}` を記録し、**R1 終了時に admission lock を一切解放しない**。
  2. R1 の `run_dir/outcome.json` には正式 `pass` ではなく **最終成功候補**（`state: "candidate_pass"` / `"candidate_perf_disturbance"`, `candidate_state: "pass"` / `"perf_disturbance"`, `final_authority: "connector"`, `admission_lock_deferred: true`）を記録する（異常時は `state: "hold"`）。R1 の `outcome.json` を後から上書きすることはしない。
  3. `connection_token is None`（connector を使用しない既存単独経路）は従来の正式契約（`state: "pass"` + admission lock 解放 + `recover` 従来動作）を無変更で維持する。

### 2.2 単一の終端確定点（Single Terminal Commit Point）と前後境界

connector (`connect.py`) における正式結果の確定手順と確定点を以下で固定する。

1. **確定前監査**: R1 の実プロセス退出（`released=true, exit=0`）・R1 候補結果（`candidate_pass` / `candidate_perf_disturbance`, `process_released=true`, `post_clean=true`, `recovery_points>=3`, `external_control_lost=false`, `internal-census-v1` 証跡）・全 observer の正常退出と `gpu-host` 終了時監査・両 lock（`pp-a0-admission.lock` と `pp-a0-connection.lock`）の所有権・identity（`st_dev, st_ino` + 内容 + symlink/reparse 非該当）を検証する。
2. **ローカル証跡の先行永続化**: 外側 lease 使用時は `external_lease.poll(r1.tick())` を確認した上で `external-lease-summary.json` を排他作成＋`fsync` する。
3. **staging 永続化と直前 lease 再検証**: 正式結果候補を `log / "outcome.staging.json"` へ排他書込み＋`fsync` し、その**直後**（公開直前）にもう一度 `external_lease.poll(r1.tick())` を実行する。staging 永続化中に lease が失効・revoke された場合は `outcome.staging.json` を削除して HOLD 経路へ落とす。
4. **単一確定点（Commit Point = `connector_outcome_publish`）**: `publish_exclusive_file(staging, log / "outcome.json")`（Windows は宛先既存時失敗の `os.rename`、POSIX は `os.link` + `unlink`）により、`log / "outcome.json"` が排他公開された瞬間を **唯一の終端確定点** とする。
   - **確定点前の失効・切断・書込み失敗**: `log / "outcome.json"` に `state: "hold"` を記録（または不在＝未確定 `hold`）。両 lock は一切解放せず保全する。
   - **確定点後の結果回収切断**: `log / "outcome.json"` に既に正式 `pass` / `perf_disturbance` が確定済みであり、確定前切断と明確に区別される（ただし確定後の lock 解放完了は別途 `recover` で検証される）。

### 2.3 `run_pp.py recover`・connector・launcher の統一解釈と lock 異常時判定表

`run_pp.py` に読取り専用の統一解釈関数 `interpret_run_outcome(root, run_id)` を実装し、元 run のファイルを 1 バイトも変更せず正式結果を返す。`Invoke-PpConnection.ps1` も `lock-release-hold.json` 存在時は必ず exit 1 とし、`connExited && connExitCode == 0` かつ `outcome.json` が `pass`/`perf_disturbance` の場合のみ exit 0 とする。

| ケース | `conn/outcome.json` | `conn/lock-release-hold.json` | `admission.lock` | `connection.lock` | `recover` 正式判定 | 次回起動 |
| --- | --- | --- | --- | --- | --- | --- |
| 正常確定＋両 lock 解放 | `pass` / `perf_disturbance` | なし | 解放済 | 解放済 | **`pass` / `perf_disturbance`** | 許可 |
| 確定前異常（lease 失効・summary/audit/候補失敗・確定点直前切断） | `hold` | なし | **保全** | **保全** | **`hold`** | **拒否** |
| 確定前 `outcome.json` 書込み失敗 / R1 候補のみ存在 | なし | なし | **保全** | **保全** | **`hold`** (`connector_unconfirmed`) | **拒否** |
| 確定後 `admission.lock` 解放失敗 | `pass` | **あり** (`partial_release: false`) | **残存** | **残存（保全）** | **`hold`** (`connector_lock_release_hold`) | **拒否** |
| 確定後 `connection.lock` 解放失敗（部分解放） | `pass` | **あり** (`partial_release: true`, 虚偽報告なし・作り直しなし) | 解放済 | **残存** | **`hold`** (`connector_lock_release_hold`) | **拒否** |
| 確定後・片方解放直後にプロセス異常終了（クラッシュ） | `pass` | なし | 解放済 | **残存** | **`hold`** (`connector_post_commit_cleanup_incomplete`) | **拒否** |
| lock 置換・所有権不一致（確定前） | `hold` | なし | 残存 | 残存 | **`hold`** | **拒否** |
| 確定後・両 lock 解放済後の結果回収切断 | `pass` | なし | 解放済 | 解放済 | **`pass`**（確定後回収切断として区別） | 許可 |

## 3. 実 SSH 制御の寿命に結び付けた heartbeat 設計（§6）

現行（R11C）の `Invoke-PpConnection.ps1` は自身のタイマーだけで 1 秒ごとに `lease.json` を更新していたため、SSH 切断後に launcher が生存すると lease が更新され続ける恐れがあった。R11C-R1 では最小・有界な **1:1 同期チャレンジ・レスポンス (`pp-a0-control-hb-v1`)** を採用した。

- **ThinkPad 側単発制御プロセス (`live/ssh_control_driver.py`)**:
  - SSH コマンドを 1 本起動する有限の単発プロセス（常設 daemon / サービス / タスクなし、Codex 推論継続や手動追加コマンド不要）。
  - stdout から 1 行最大 4,096 B で読み取り、`schema == "pp-a0-control-hb-v1", kind == "challenge"` を受信したときのみ即座に 1:1 の JSON `ack`（最大 512 B）を stdin へ書き込んで `flush` する（無制限キューなし）。
- **Windows launcher (`live/Invoke-PpConnection.ps1`, `-ExternalLease`)**:
  - `Evox2BoundedStdinReader`（C#、`ReadToEnd` 不使用、1 行 512 B 上限、有界 8 行バッファ、`Stopwatch.StartNew()` によるラップアラウンド耐性タイムアウト待機）を実装。
  - 初回 handshake (`seq=1`) および 1,000 ms 周期ごとに Windows 単調時刻 `challengeTick = Get-LeaseTick` と新規 128-bit `nonce` を含む `challenge` を stdout へ送信し、`MaxAckRttMs`（既定 2,000 ms）かつ現期限内に一致する `ack` を受信した場合に限り、`issued_tick = challengeTick` に拘束した `lease.json` を更新する。
  - EOF・欠測・タイムアウト・遅延 ACK・再送・古いバッファ済み ACK・別 run/generation・オーバーフローでは `lease.json` を更新せず、不可逆停止および `<= 5,000 ms` 上限での失効を維持する。
- **状態機械のオフライン検証**: 同一契約を `external_lease.py` の `ControlHeartbeatSession` に実装し、実コードで全異常系を検証した。

## 4. オフライン検証結果

### 4.1 新規 R11C-R1 実コード試験（`tests/test_r11c_r1_terminal_and_lease.py`）

- **22 / 22 PASS**（Warning 0、`tests/r11c-r1-terminal-and-lease.log`）
  - 終端競合・lock 保全（`test_01`〜`test_15`）：正常 PASS＋両 lock 解放、`r1.live(qualification=True, connection_token=...)` 実実行での admission lock 解放保留、R1 終了後〜connector 確定前の lease 失効、最終 summary 書込み失敗、R1 候補欠落/破損/旧形式/早期解放拒否、observer 終了監査失敗、確定点公開失敗、確定点直前切断、確定後回収切断、admission/connection 各 lock 解放失敗（部分解放の虚偽なし・再作成なし）、片方解放直後クラッシュ、lock 改ざん、`recover` 読取り専用不変性、単独経路互換性。
  - 外側 lease・実制御 heartbeat（`test_16`〜`test_22`）：発行 QPC 拘束更新、制御信号途絶＋launcher 生存時の 5,000 ms 失効（無音/EOF なし含む）、遅延/再送/キュー滞留/別 run/別 generation 拒否、初回期限超過・失効後復活拒否、停止後回復 3 点＋HOLD および真の内部 EOF 回復 0 点＋HOLD、`ssh_control_driver.py` 実プロセス E2E、`Invoke-PpConnection.ps1` 静的契約（UTF-8 BOM・`$`+`input` 不在・`ReadToEnd` 不在）。

### 4.2 関連回帰と旧 fixture 差分の区別

| スイート | R11C-R1 上の結果 | 差分の内訳（旧終端契約 fixture との区別） |
| --- | --- | --- |
| legacy DLL (`test_census.py`) | **17 / 17 PASS** | `baseline_errors: []`（後退 0） |
| R11A 内部証跡 (`test_internal_census.py`) | **42 / 43 PASS** | 1 件 (`extra:connection_accepts_verified_internal_census`) は旧 fixture が早期 `admission.unlink()`＋旧形式 `state:"pass"` を書くため新契約で意図通り `HOLD` 拒否。新契約正常系は `test_01` で PASS。 |
| R11B 外側 lease (`test_r11b_external_lease.py`) | **18 / 19 PASS** | 1 件 (`r11b:normal_single_shot_with_external_lease`) も同様に旧 fixture の早期 `admission.unlink()` による意図通り拒否。新契約正常系は `test_01` で PASS。 |
| R11C 故障注入原本 (`test_r11c_faults.py`) | **10 / 11 PASS** | R11C 境界 9/9 PASS。旧競合再現 fixture 1 件は新契約により summary 書込み前に旧形式 R1 outcome を拒否。実コード解消は `test_03`/`test_04` で PASS。 |
| RECOVERY-DESIGN (`test_recovery.py`) | 接続 `missing_outcome` の `recover` 出力のみ契約更新 | connector 経由 run の `recover` が旧 `in_progress_or_unconfirmed` ではなく新契約 `hold (authority: connector_outcome)` を返す仕様変更に一致。単独経路は `test_15` で従来通り維持。 |

C++ オフライン 9 件・既存監督回帰 41 件は未変更領域のため R11C 保存済み証跡を再利用。

## 5. 今回修正した問題と Windows 実機で未実証の事項

- **今回オフラインで修正・検証した事項**:
  - R1 と connector 間の終端判定競合（早期 admission lock 解放と結果不整合）の解消。
  - 単一終端確定点（staging fsync -> 最終 lease 検証 -> 排他公開）の固定と確定前後切断の区別。
  - 両 lock の所有権・identity 検証、部分解放時の虚偽なき記録・再作成禁止、`recover` での統一解釈。
  - 実 SSH 制御信号（1:1 チャレンジ・ACK）に結び付けた heartbeat 契約と ThinkPad 側単発ドライバの実装。
- **Windows 実機で未実証の事項（R11D で順次確認）**:
  - 実 SSH 切断時の Windows OpenSSH Job Object 挙動・launcher 寿命・独立 connector/supervisor/observer の実生存。
  - `Evox2BoundedStdinReader` と `ssh_control_driver.py` の実 SSH 経由動作。
  - 実効 DLL（CRT 3 本・UCRT 実ホスト・OpenMP・COMGR）のロード確定、`PinnedFileGuard` (`FILE_SHARE_READ`) と Windows loader の互換性、`internal-census-v1` の実機採取。
  - 現 boot（`73110`）のイベント個別処置（旧 System `72606`〜`72608` 含む）および GPU 適格化、`small-2-valid` 実機実行。

引き継ぎ手順の詳細は [R11C-R1-TO-R11D.md](handover/R11C-R1-TO-R11D.md) を参照。
