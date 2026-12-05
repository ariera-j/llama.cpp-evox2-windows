# FAILURE-REGISTER

B1-2C の原本 `FAILURE-REGISTER.md` は固定 ZIP に保持。既登録の FR-B12C-01（HIP properties ABI シンボル、修正版の Phase 1 は成功）と FR-B12C-02（ADLX パス誤り、未取得）に以下を追記する。

| ID | B1-2C で観測した事項 | 今回の状態 |
|---|---|---|
| FR-B12C-03 | `run_b12c_all.py` は B-5 監督本体を経由せず独自の簡易ランナーを使用 | 固定 B-5 本体に限定 scope を接続する候補。Windows 未検証。 |
| FR-B12C-04 | `prepare_limited_gpu_probe()` は簡易実機ランナーの起動経路に未接続 | 新候補は待機 child 起動時と start 直前に呼ぶ。 |
| FR-B12C-05 | stdout `readline()` と反復がブロックすると `wait(timeout=35)` へ到達しない | B-5 のファイル tail を別 worker に置き、壁期限を監督側が管理する。 |
| FR-B12C-06 | heartbeat と PDH を同じスレッドで実行 | 監督の lease/heartbeat と PDH 取得を既存の別 worker/プロセスで実行。 |
| FR-B12C-07 | RAM 安全床の計測はあるが保持中の外部停止なし | B-5 の RAM/commit floor、鮮度、stop/terminate を使用。 |
| FR-B12C-08 | PDH は PID prefix wildcard で、厳密な PID/LUID/phys、Status、作成 FILETIME の照合不足 | 限定候補は raw PDH と held PID/FILETIME の照合。実機では採取期限と raw instance を要検証。 |
| FR-B12C-09 | ADLX 前後とも参照先の誤りで欠測（FR-B12C-02 の実行経路） | 固定実機 ADLX exe/pin と既存 B-5 引数・時計契約を使用する候補。 |
| FR-B12C-10 | summary の binding は r4b-2-deploy-transfer 内のコピー | B-5 固定原本を直接 pin 検査し、実機 boot を照合。 |
| FR-B12C-11 | 簡易 runner の最終 PASS は ready、exit、event 解放、残留件数に限られ、監視・回復・全イベント条件を必須にしていない | B-5 replay に監視/回復/イベント・限定 raw audit を統合。 |
| FR-B12C-12 | 限定 probe EXE サイズが本文 194,048 B、summary 186,368 B | summary のサイズと SHA を候補で固定。実機原ファイルとの照合まで未解消。一致しなければ起動しない。 |
| FR-B12DA-01 | 分離した初回 B1-2C オフライン試行で ADLX 原観測 fixture が不足し 1 error | 既存 B3 manifest の raw CSV と anchors を確認・補完し、全回帰成功。 |
| FR-B12DA-02 | B1-2 追加 audit テストの初回組立で B1-1 `make_reference.py` が不足 | B1-1 固定参照生成器とメタデータ CSV を補完。45/45 PASS。 |
| FR-B12DA-03 | B1-2B の rocBLAS data 台帳は 150件の集計で per-file SHA を含まない。全 DLL の import/export 出力も部分的。 | [残余ゲート](MODEL-LOAD-REMAINING-GATES.md) に明記。R2 EXE/DLL の再ビルドを要する証拠はない。 |
| FR-B12DA-04 | R2 ハンドオフに旧 BDF c3:00.0 と TimeCreated FILETIME が混在 | B1-2C/R4B-2/C3-D 裏付けの c5:00.0 と XML StartTime に統一。 |

B1-2C の 64 MiB `hipMalloc/hipFree` の実測と `LIMITED_GPU_PROBE_PASS` の再生を保持する。B-5 の正常・停止 live PASS は host-only の証跡。今回の限定 GPU live 判定は Windows で未取得。
