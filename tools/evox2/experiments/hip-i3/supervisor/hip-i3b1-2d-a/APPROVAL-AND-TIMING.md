# 承認と所要時間

## 今回の範囲

2026-12-04 JST の ThinkPad における設計、固定証拠再生、差分作成。EVO-X2 接続・配置、ビルド、GPU 割当、モデルアクセス、推論は各 0 回。GitHub は指定 SHA・固定運用文書とソースの公開読み取りのみ。6 入力 ZIP は workspace へコピー後に外部 SHA を照合し、安全なパスと通常ファイルを確認して展開した。内部一致件数は B1-2C 39、B1-2B 29、B1-2A-R2 29、B-5 59、R4B-2 97、C3-D 48。B1-2C 外部サイズは88,350 B。成果物の共有公開だけに sandbox の通常承認を使用する。

controller の `AGENTS.md` を確認。実機接続を伴わないため、前工程で取得済みの GitHub 管理版 `AGENTS.md`、`AGENT-RULES.md`、`RUNBOOK.md`、`BENCHMARK-RULES.md`、`EVOX2-ENVIRONMENT.md`、`KNOWN-ISSUES.md` を読み、固定 `93bab31cbd31f6338a5c9cbf1b90cad11776b557` の原バイトと再照合した。最新 main への追従は省略。base `ce6ce3646d7da98b028447b8f42697c78f26f897`、製品 `a650d641ee99198543697e1e3913c593059721f7`、C3-E 保存 `9789d94975fea9dc849b97366a1d8f1004d13a95` は公開 GitHub の固定 commit を照合した。

## オフライン検証

| 実施 | 結果 | 実測時間 |
|---|---|---:|
| B-5 固定 replay/回帰 | 63 PASS / Windows 専用 1 SKIP | 32.0 s |
| B-5 + B1-2C 既存候補 | 77 PASS / Windows 専用 1 SKIP | 31.9 s |
| B1-2D-A 差分適用後 | 87 PASS / Windows 専用 1 SKIP、追加 10 PASS | 31.5 s |
| B1-1/B1-2 diagnostic audit（固定 base に patch 適用した static 3 件含む） | 45/45 PASS、FAST 50/FP3 16 と固定参照を照合 | 6.3 s |
| 実機原証跡を B-5 で独立 replay | R4B-2 `LIVE_HOST_ONLY_PASS`、C3-D `LIVE_HOST_STOP_PASS` | 合計1 s 未満 |
| 実機 B1-2C Phase 1/2 raw 再生 | `RO_GPU_QUAL_PASS` / `LIMITED_GPU_PROBE_PASS`。厳密 PID 入力を与えない原 probe 単体再生では `pid_gpu_status=unverified` | 追加テスト内 |
| 適用確認と候補 pin | 固定 base の B1-2 patch と driver 単体一致、B-5→候補 patch の適用検査、6診断 pin、31候補 pin | ログ／pin 表 |

Windows 5.1 のパーサー、固定 probe の live 起動、5秒内の PID PDH 採取、限定 GPU replay 全体は次工程の確認事項。候補の限定 raw replay テストは B1-2C の probe 原文と合成監督 PID 試料を組み合わせ、後者を Windows 実測として採用しない。

## 独立レビュー後の最小承認単位

| 承認単位 | 条件と時限 |
|---|---|
| 1. 読み取り preflight と新規隔離先への配置 | 同一 boot、原 pin/ACL/reparse、exe サイズ差の確認、PS 5.1 構文、31品目の照合。候補・期限付き capsule のみ。保護対象に書き込まない。 |
| 2. 1 回の 64 MiB 限定 GPU 起動 | 表示する実引数、fixed node・PID、監視と stop/cleanup を承認。子 wall 30 s、ready 4.5 s、PID GPU 資格 4.5 s、停止猶予5 s＋確認5 s。B-5 の前監査は30 sまで、pre-window は20 sまで、ADLX は65 s固定、controller の SSH 対話は150 s上限。保持5 sでも外部監視・回復を含め1分程度以上を見込む。 |
| 3. 非実行の回収と独立 replay | 同一 RunId、manifest、SSH result を固定。既存 SCP 同等の timeout 180 s、異常時自動再接続・再実行なし。残留/回復未確認では運用者に引き渡す。 |

モデル、1 GiB 以上の割当、診断 OFF 比較、推論性能には別承認が必要。明示的な運用者決裁なしに上限や停止契約を変更しない。
