# FAILURE-REGISTER：HIP-I3-B1-2E-B2 失敗・不整合記録

本ファイルは B1-2E-B2 実施中に観測された失敗・注意点を事実ベースで記録する。

---

## F-B1-2E-B2-01：公式独立リプレイ `FAIL / HOLD`（ADLX postflight 行82 の 1 ms クロックスキュー超過）

- **重要度**: High（公式リプレイ `independent-result.json` が `FAIL / model: HOLD` となった直接原因）
- **発生時刻**: `ticks_ms = 5794375`（`evox2-model-load-diag.exe` の `exit_code = 0` 終了時刻 `5682859` から **111.5 秒後** の postflight 待機中）
- **観測事実**:
  - `raw/monitor-evidence.jsonl` 行438:
    - `source: "adlx"`, `index: 82`, `anchor: 2515`, `visible_after_ms: 5794312`, `received_ms: 5794375`, `missing: "future monitor capture"`
  - `raw/adlx.csv` 行82:
    - `timestamp_local: 2026-12-05T10:46:36.772`, `adlx_timestamp_ms: 5794410`, `gpu_vram_mb: 365`, `adlx_result: 0`
  - `raw/clock.jsonl` 行2514 (`received_ms` 対応アンカー):
    - `{"lo": 5794375, "hi": 5794375, "qpc": 57944104029, "frequency": 10000000, "utc": 1796435196772}`
  - 差分計算:
    - `adlx_timestamp_ms (5794410) - received_ms (5794375) = +35 ms`
    - 68 ms 許容幅の片側（34 ms）を **1 ms 超過**（`5794410 - 34 = 5794376 > 5794375`）。
    - 全 111 行の ADLX サンプルのうち、上位は `+35 ms`（行82、FAIL）、`+34 ms`（行56、行19、境界ギリギリ PASS）、`+33 ms`（行90、行69、PASS）であり、`qpc / 10000` (`5794410.4 ms`) と `GetTickCount64()` (`5794375 ms`) の定常的な約 35 ms の tick 量子化オフセットが 1 ms だけ閾値を跨いだもの。
- **波及経路**:
  1. `hip_i3_supervisor.py:783`: postflight (`active = False`) 中に `row["missing"] is not None` を検知し、`self.failed = True` をサイレント設定（`supervisor.jsonl` にはエラー行は出力されない）。
  2. `hip_i3_supervisor.py:1083`: `complete = (not self.failed and ...)` が `False` となり、`raw/lifecycle.json` に `"candidate_complete": false` を記録。監督プロセス終了コード `1`（`transport-result.json`: `ssh_code: 1`）。
  3. `audit_hip_i3_c3.py:562-565`: `lifecycle["candidate_complete"] is not True` により `"supervisor reported incomplete"` を送出し、`audit_model_driver` および `audit_live`（`pid_gpu` 検証）を実行する前にリプレイ終了。
- **モデルロード自体への影響**:
  - **なし**。モデルロード・配置・解放・全8プロセス終了（全て `code = 0`）・イベント監視（重大イベント 0 件）はすべて正常完了済み。
- **対処状況**:
  - 規則により自動リトライ・固定コード改変は行わず、全生ログを回収して独立レビューへ提出。

---

## F-B1-2E-B2-02：Pre-check 補助スクリプト `b12eb2_precheck.py` のキー名・日付形式の誤判定（非ブロッカー・生 JSON 検証で解消）

- **重要度**: Low（ローカル確認用補助スクリプトのサマリ判定のみ。実機状態は全項目 GO）
- **観測事実**:
  - 実行前確認用に作成した `b12eb2_precheck.py` のサマリ表示で以下3点が誤って警告側に分類された：
    1. GMKtec P-MODE 出力キーを `ModeName` で参照したが、実キーは `Mode`（実測値: `"Mode": "Performance"`, `"ProbeSucceeded": true`, `"MethodId": 2`, `"RawValue": 1`）。
    2. System イベント抽出で `Kernel-Power ID 125`（レベル `情報`、ACPI サーマルゾーン列挙の通常起動ログ）が `bad_sys` に入った。
    3. WER 1001 の過去ダンプ判定正規表現が `YYYYMMDD` のみ対象だったため、`MMDDYY` 形式の古い Minidump（`081526`–`112126` の15件）が最新扱いになった。
- **解消**:
  - `b1-2e-b2-precheck.json` 全文（13,626 B）をローカル回収・精査し、現 boot（`2026-12-05`, `boot_record_id = 71535`）に GPU / Display / WHEA / BugCheck / 電源異常が 0 件であること、P-MODE が `Performance` であることを確認の上で本実行へ進んだ。
