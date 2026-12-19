# HIP-5C-2C-D5C 64k 有人 MMQ 比較の確定記録

2026-12-18～19 JST。w72 / b12708、`b77fb184453124bb4e0d7173417548b0d70f928f`、tree `1b44f4dd4ae7993139f4b09256db0bf0ee3acb47`。ROCmFP4 FAST v2 PLE16 と 12/18 の FAST 派生 QSA ドラフトを使用。61,789 入力 tokens、512 生成 tokens、context 65536、batch 2048 / ubatch 1024、seed 1234、f16 KV、ROCm0、Draft Max 2、900 秒 wall。切替は FAST PP MMQ。有効な各 3 件の集計で PP **124.19 → 161.93 tok/s（+30.38%）**。製品採用は品質 HOLD、既定 OFF。

[12/18 中間保存・実行条件](ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-INTERMEDIATE-20261218.md) · [集計 JSON](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/runs-summary.json) · [CSV](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/runs-summary.csv) · [証跡と再集計](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/README.md)

## 実行順・採用計測

| 順 | Run ID | JST 開始 | Boot | MMQ | PP | TG | 採択 | wall 秒 |
|---:|---|---|---:|---|---:|---:|---|---:|
| 1 | d5c3b-64k-p1-on-001 | 12/18 22:55:59 | 76742 | ON | 161.89 | 11.11 | 304/413 | 502.81 |
| 2 | d5c3b-64k-p1-off-003 | 12/18 23:06:09 | 76742 | OFF | 123.94 | 11.12 | 303/413 | 608.73 |
| 3 | d5c3b-64k-p2-off-002 | 12/19 19:34:21 | 77301 | OFF | 124.36 | 11.29 | 303/413 | 707.32 |
| 4 | d5c3b-64k-p2-on-001 | 12/19 19:51:49 | 77301 | ON | 161.85 | 11.11 | 304/413 | 505.07 |
| 5 | d5c3b-64k-p3-on-001 | 12/19 20:07:56 | 77301 | ON | 162.04 | 11.14 | 304/413 | 584.73 |
| 6 | d5c3b-64k-p3-off-001 | 12/19 20:26:39 | 77301 | OFF | 124.28 | 11.12 | 303/413 | 604.72 |

Boot 76742 は `luid_0x00000000_0x0000d618`、77301 は `luid_0x00000000_0x0000d668`。いずれも phys_0、各 run の前後で同一。JST の秒表示は小数を省略。wall は launcher の開始から収集完了までで、CLI の PP＋TG とは異なる。

| MMQ | PP平均 | PP標本SD | PP CV | PP最大−最小 | TG平均 | TG標本SD | TG CV | TG最大−最小 | 採択率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| OFF | 124.1933 | 0.2230 | 0.1796% | 0.42 | 11.1767 | 0.0981 | 0.8782% | 0.17 | 909/1239 = 73.3656% |
| ON | 161.9267 | 0.1002 | 0.0619% | 0.19 | 11.1200 | 0.0173 | 0.1558% | 0.03 | 912/1239 = 73.6077% |

CLI 最終 `slot print_timing` の各速度を等重みで集計し、CV は標本 SD / 平均。採択率は合計採択 / 合計生成で差は +0.2421 ポイント。チャット参考値と丸め範囲で一致。生成本文差の品質評価は独立の残件。

## 有人レビュー、監視、除外

- 採用 6 件は運用者の採用指定。各 exit 0、STOP なし、Job 残留 0、target 49/49 と draft 50/50 を ROCm0 に配置。全件 ADLX GPU 回復 WithinTolerance、WDDM dedicated 差 0。RAM Detail の native 欠測・process failures、監視 stderr、ADLX 非ゼロ result は全 6 件で 0。Resource の GPU per-process counter は各 run の 2 行で取得できず、欠測として保存。最低空き RAM は 22.28–22.96 GiB。
- **p2-off-002 は性能集計に含めるが、RAM Detail は AboveTolerance**。post − pre 使用 RAM +154.14 MiB（許容 128 MiB）、GPU は回復。Windows イベントも System 77467→77470、Application 52586→52601。生ログにあるカーソルと運用者の採用指定を保存し、個々のイベント種別・追加回復点検の独立証跡は未入手。全6件の監視無条件 PASS を意味しない。
- p1-on-001 の Application 52226/52227 は 12/18 保存時の原 XML で既知の Security-SPP 16394/16384 と確認された。p1-off-003 は両カーソル差 0。12/19 p2-on は System +1 / Application 0、p3-on は +1 / +2、p3-off は +1 / 0。12/19 の個別イベント詳細と転送確認の原本は今回の run ZIP に含まれない。各カーソルと preflight/収集結果は集計に保存した。
- p1-off-001 は旧壁時計 480 秒で停止（exit 125、PP 53,248 tokens まで進行）。p1-off-002 は完走した参考値 PP 124.05 / TG 11.10、Windows Update と既知 WER 再掲の外乱可能性で除外。RAM +188.61 MiB / AboveTolerance。12/19 の `p2-off-001` の run 一式は提供資料に見当たらず、終了理由と値は未確定。8k 診断および無人監視 HOLD は別枠。
- 12/18 は保存済みログの保管コピー 144 ファイルを当時の SHA-256 リストと再照合。12/19 の4件は共有 ZIP を参照。原本の所在、ハッシュと再集計方法は [保存索引](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/README.md) に記載。
