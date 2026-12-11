# HIP-5C-2B 定常ベースライン計測

**正式判定 HOLD。Phase Aで停止。B3-2 0起動、Windows正式check 0回、PP-A0 0起動、正式PASS 0、採用steady 0/60。** 実験間イベントの原発生時刻・帰属の照合と個別処置が未完了。観測したカーソルは開始値として未拘束。

## 正本・固定入力

GitHub mainは `b22116588463ac76ea1238bfc5cfa5ba7a162802`、treeは `819ddb538288fdcd4434410402f49893efe3889a`。実機 `origin/main` も一致。実機作業ブランチは `codex/b12651-rocmfp4-hip2-20261128`、HEAD `a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`、追跡先と同一で作業ツリーはクリーン。fetch不要。基準ソース `ce6ce3646d7da98b028447b8f42697c78f26f897` は既存capsuleと一致。

- HIP-5C-2A-SAVE ZIPの外側SHA-256 `87b112cb1b7e70a37e45f5b7ffdd32836973782f8958bd05f74c465fbdbdde99`、ZIP CRC、内部SHA256SUMS 4項目、内部post-push証跡のmain/treeを照合。ZIP内5ファイル。
- HIP-5C-1およびR2F-B-R1の外側ハッシュ、CRC、内部SHA256SUMS（それぞれ225項目と253項目）を照合。旧正式config、capsuleは実機側でも同じSHA-256。
- 固定ファイル53/53一致。後継EXE、監督候補30、probe本体と隣接3 DLL、必須16 DLL、PowerShell、Pythonを含む。監督候補4 import元は前回の固定パスに対応するファイルのハッシュ一致を確認。今回の正式プロセス内censusは未実施。
- 後継EXEは `C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe`、SHA-256 `b7f6ccbc41768f389a1b63da0bc92e1da7a051c402d373a9e1448723c9196ff5`。h3n `ggml-hip.dll` SHA-256 `0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37`。各ファイルの期待値・実測値は `evidence/fixed-inputs.json`。

## Windows Update後の実機

| 項目 | HIP-5C-1終了時 | 今回の観測 |
|---|---|---|
| Windows build | 26300.10248 | Windows 11 26H2 26300.10251 |
| boot RecordID / FILETIME | 73551 / 134413751685000000 | 74315 / 134414579665000000 |
| 起動時刻 | 2026-12-10 20:19:28.500 JST | 2026-12-11 19:19:26.500 JST |
| LUID | `luid_0x00000000_0x0000d876` | `luid_0x00000000_0x0000d880` |
| GPU・PCI | Radeon 8060S、`0000:c5:00.0`、gfx1151確認済み | Radeon 8060S、`0000:c5:00.0`、UMA 96 GiB。現bootのHIP probeによるgfx1151取得は未実施 |
| Driver | 32.0.32029.2010 | 32.0.32029.2010。SetupAPIとレジストリで確認 |
| P-MODE | Performance | Performance、Method ID 2。既存のタスク経由観測と終了監査が成立 |
| 空きRAM / commit / limit（B） | 25,939,660,800 / 10,262,499,328 / 137,060,225,024 | 27,419,635,712 / 8,459,214,848 / 137,060,225,024 |
| GPU Dedicated / Shared（B） | 404,897,792 / 69,001,216 | 412,348,416 / 64,335,872。固定GPU-hostによる1点 |
| System / Application | 73783 / 48568 | 差分取得時 74505 / 48928。補足観測直後 74505 / 48933 |

KB5143579のダウンロード開始はSystem 74014（ID 44）、インストール開始は74079（ID 43）、成功は74285（ID 19）。Defender KB2267602 1.465.39.0は74011・74012・74013。Store経由のWindowsAppRuntime.2は7つの更新GUIDについて開始と成功を照合。再起動待ちの対象レジストリ4項目はいずれも不在。更新サービスとDefenderは稼働中。抽出した競合候補はMsMpEngのみで、CPU時間は取得不可。Storeを含む更新の活動が静止したことや、競合負荷の安定は未確定。

今回のbootとLUIDが変化したため、旧B3-2、binding、開始カーソルの流用条件は不成立。過去のオフラインPASSと既存数値参照は保全。現bootで独立したGPU-hostとP-MODEの単発観測および両終了監査は成立したが、B3-2資格は未取得。GPUホスト・RAMの値は事前の観測点であり、監視のサンプリング間隔によって短時間の演算中の瞬間最大値を捕捉できない場合がある。

[Microsoft KB5143579](https://support.microsoft.com/en-us/servicing/os/windows-11/2026/12/kb5143579-windows-11-24h2-25h2-26h2-security-update)

## イベントと停止理由

最新の取得済み範囲はSystem 73784–74505の722件、Application 48569–48928の360件。元のEventAuditによる分類は `safety_hold` 824、`allowed_info` 24、`known_wer_repost` 234、`perf_disturbance` 0。これは実験間の判定。補足観測後のApplication 48929–48933はカーソル確認のみで本文・分類未取得。各Event ID、RecordID、本文、既存分類、暫定処置は `evidence/inter-run-event-assessment.tsv`。

| Application RecordID（Event ID 1001） | 内容と既存分類 | 処置 |
|---|---|---|
| 48719、48720 | Edge Update起動時エラー、0x80070002。前者 `new_wer`、後者 `indeterminate_wer`。同じReportId | 原報告の帰属確認までHOLD |
| 48727、48728 | Edgeのsetup.exe、EdgeInstallerError、0x21f。前者 `new_wer`、後者 `indeterminate_wer`。同じReportId | 原報告の帰属確認までHOLD |
| 48804、48805 | Edge Update起動時エラー、0x80070002。前者 `new_wer`、後者 `indeterminate_wer`。48719とは別のReportId | 原報告の帰属確認までHOLD |
| 48866、48867 | Edge Update起動時エラー、0x80070002。前者 `new_wer`、後者 `indeterminate_wer`。先行2組とは別のReportId | 原報告の帰属確認までHOLD |

対象4ファイルの限定読み取りは通常権限で `Select-String` の `ProcessingFile` となり、EventTimeと識別子は未取得。補完手順に沿って運用者が対象を1原報告ずつ読み取った。内容と識別子の照合結果は `evidence/operator-wer.md`。OpenSSH終了、DCOM、BitLocker、Firewall、Updater、Maps、VSSにも個別確認の要る記録がある。端末の運用状態や本文との突合を要する記録は未承認のまま台帳に残した。Windows Update起因としての包括処置は適用していない。承認履歴は `evidence/approvals.md`。

運用文書取得中のSSH切断は運用者が読み取り専用の再接続を承認。最初の2回の事前照会はサービス指定とサービス一覧取得で途中終了。3回目にイベントと固定ファイルを取得したが、DXGIの呼出しでプロセスの所定の `RemoteSigned` 指定が漏れていた。承認済みの補足接続でその引数を指定し、固定観測経路を使ってDXGI・SetupAPI・P-MODE・RAM・GPUメモリを取得した。

## 計測結果と再現

各runのcold、warmup、steady、replay、worker wall、統計、A/B代表値は未取得。HIP-5C-1の過去値はcold 187.2162 ms、steady欄の単発46.5488 ms、replay 46.9705 ms、worker wall 1210 ms。今回との差分は算出不可。今回のFP64照合、全要素有限性、output hash比較、安全監査、lease、回復3点、内部census、terminal-confirmation、lock解放監査はいずれもrun未起動につき未実施。

原本の保存先とSHA-256は `evidence/source-evidence.json`。既存PASS/HOLDは保全した。レビュー用イベント台帳は本文の公開不適切な箇所を省略。以下は原本を保持するコントローラーで、指定コミットの `tools/evox2/experiments/hip-5/r10-qualification/candidate-source/r1/events.py` を用いた再解析手順。

```sh
python3 -B evidence/classify-inter-run.py <phase-a-3.raw.jsonl> <固定events.py> <分類先.tsv>
python3 -B evidence/make-event-register.py <分類先.tsv> <レビュー用台帳.tsv> --prior-register <R2F-B-R1の実験間イベント台帳.tsv>
```

GitHub commit/push 0。configure・ビルド 0。追加GPU計測 0。HIP-5C-2C未着手。再開条件は `HANDOVER-HIP-5C-2C.md`。
