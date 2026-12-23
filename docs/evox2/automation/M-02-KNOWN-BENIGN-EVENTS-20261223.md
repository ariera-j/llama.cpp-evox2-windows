# M-02 既知無害イベント厳密分類 採用・検証記録（2026-12-23）

- **状態**: **`CLOSED`（修正採用・非 GPU 検証完了）**
- **基準 GitHub `main`**: `5b0ca44446e18baba4b946bb5f07460a3e03bc35`（tree `51c4f0f6fbed047f3f777029e90c084bc0840e84`）
- **対象ファイル（最終採用版・M-02-A と M-02-B でバイト同一）**:
  - `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/Read-PpEventDelta.ps1`（UTF-8 BOM 維持、18,282 B、SHA-256 `a2d3d3c9594cccdd04362bf75885da88699b22eff9344c0b20415205bba99a1f`）
  - `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/Invoke-Attended.ps1`（UTF-8 BOM 維持、40,296 B、SHA-256 `f1aa9cc0c14afbc1ef8edc7af76d06a6062927037ed653100566805b1405be74`）
  - `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/tests/Test-M02EventAudit.ps1`（UTF-8 BOM、18,765 B、SHA-256 `d9d1cbaf5d77128d82adcf817542e6e98edcd8ee511f66cebafa6750edce3361`）
  - `tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher/tests/fixtures/`（保存済み実 XML 5 件＋`provenance.json`）
- **入力レビュー ZIP**:
  - `M-02-A-REVIEW-20261223.zip`（SHA-256 `f7e7a3dfddae1cd629f5aec94e1b01eb41b055bacf554d0f0b779155f876296f`）
  - `M-02-B-REVIEW-20261223.zip`（SHA-256 `818638e48d42a2cd4f6fefe29ee5fd509baafcf58b2c93b6220ee28733cd8169`）
- **M-02-B における追加変更**: **なし（0 件）**。M-02-A の候補ソースをそのまま実機回帰検証した。

---

## 1. 厳密な XML 分類条件

既存のサイズ制限付き DTD 禁止 XML パーサーを再利用し、以下をすべて満たす場合のみ既知無害イベントとして分類する。プロバイダー単位や部分一致での除外は行わない。

1. **前提条件**: `Application` チャネルのクエリ対象と `Get-WinEvent` の `LogName` が一致し、ID / Level プロパティが存在し、ソート済み Record ID が連続していること。
2. **ルート・名前空間**: `Event` 直下は単一の `System` と単一の `EventData`。名前空間は `http://schemas.microsoft.com/win/2004/08/events/event`。必須ノードの重複は名前空間にかかわらず拒否する。
3. **共通 `System` 要素**:
   - `Provider`: 内容なし、唯一の属性 `Name` が完全一致。
   - `EventID`: 唯一の属性 `Qualifiers='0'`。
   - `Level=4`、`Channel=Application`、`EventRecordID` が実レコードの十進 Record ID と一致。
   - `Version=0`、`Task=0`、`Opcode=0`、`Keywords=0x80000000000000`。
4. **個別条件（Ordinal 完全一致）**:
   - **`SecurityCenter` ID `15`**:
     - `EventData` 無属性、直下に無属性・各 1 テキストノードの `Data` が 2 件、順序・値が `Windows Defender`, `SECURITY_PRODUCT_STATE_ON` に完全一致。
     - `Message` が `Updated Windows Defender status successfully to SECURITY_PRODUCT_STATE_ON.` に完全一致。
   - **`edgeupdate` ID `0`**:
     - `EventData` 無属性、直下に無属性・1 テキストノードの `Data` が 1 件、値が `Service stopped` に完全一致。
     - `Message` が `Service stopped.` に完全一致。
5. **原証跡の保持**: 原 XML、表示本文（`Message`）、Record ID、件数、個別の `classification_reason` をすべて保持する。

---

## 2. 新規分類ラベルと既存安全判定への影響

- **新規ラベル**:
  - `Read-PpEventDelta.ps1`: 条件成立行に `classification = 'benign_known_m02'` と個別 `classification_reason` を付与し、既存の benign 集計に含める。stdout JSON のスキーマ形状は不変。
  - `Invoke-Attended.ps1`: M-01 の終了ライフサイクル修正を維持したまま、新規行を含む清浄な区間でのみ `event_clean_mode = 'benign_known_only'` を設定（空差分 `zero_delta` および既存 `benign_security_spp_only` は従来どおり）。
- **既存安全判定の維持**:
  - 上記条件を 1 つでも満たさないイベントは既存の `unqualified` 分岐に流れる。
  - 整形式でない XML、取得件数欠損、範囲違反、カーソル巻き戻りは既存のリーダー終了コード `1`。
  - 既存のフレーム、区間境界、水位照合、`stop_reason`、起動・アダプター照合、回復・最終判定はすべて維持。
- **過去記録の保全**: 過去の HOLD は一切再分類しない。公式イベントカーソルは未更新。

---

## 3. 検証結果（M-02-A オフライン / M-02-B Windows PS 5.1 x64 非 GPU）

実行環境（M-02-B）: Windows PowerShell Desktop `5.1.26100.10248` x64、通常権限 SSH セッション 0、UMA 96 GiB、Boot FILETIME `134424987895000000` / System Boot Record ID `79628`、Radeon LUID `luid_0x00000000_0x0000d5c6`（PCI `197:0:0`）。

| 検証項目 | 結果 | 詳細 |
|---|---|---|
| B1 構文・互換性 | **PASS** | PS 5.1 版・ビット数・UTF-8 BOM・AST・予約変数・ステージ入力ハッシュ照合 |
| B2 保存 XML と境界条件 | **PASS** | **候補 168 チェック、基準 167 チェック PASS**。`application-50944.xml`（edgeupdate 0）、`application-50965.xml`（SecurityCenter 15）、`application-51888.xml`（edgeupdate 0）の保存済み実 XML による陽性試験 PASS。混在、反復、重大／未知混在、表示文不一致、Boot/LUID、独立水位、M-01 `stop_reason` 等を確認 |
| B3 実 `Get-WinEvent` 監査 | **PASS** | 実ログ **6 件**（System `79856`–`79858`: Time-Service 158 / DCOM 10016 ×2、Application `54459`–`54461`: WER 1001 / VSS 8231 / VSS 8224）。両版で厳密 UTF-8 JSON、本文解決 6/6、キャプチャ時刻を除くフレーム同一。未分類 6 件により既存 HOLD 維持（WER Application `54459` も両版で未分類） |
| B3 実ログ陽性試験 | **SKIP** | 監査した実ログ 6 件に対象 2 イベント（`SecurityCenter 15` / `edgeupdate 0`）なし。陽性は B2 の保存済み実 XML で確認 |
| B4 収集不完全・カーソル | **PASS** | スタブの欠損、重複、XML 欠損・破損・DTD・矛盾、水位不一致を両版で拒否。ライブ Application oldest `38291` に対する試験専用 start `38290` を両版で終了 1・stdout 0 B で拒否 |
| B5 監査出力互換性 | **PASS** | 保存 `Security-SPP` 16384/16394（`application-53501.xml`, `application-53502.xml`）の既存分類・旧 clean-mode・空差分ラベル・証跡列を維持。`benign_known_m02` / `benign_known_only` は該当試験入力でのみ出力 |
| M-01 決定的回帰 | **PASS** | 基準・候補 **各 54 チェック** PASS、stdout バイト一致 |
| 旧 Python WER 回帰 | **PASS** | R2F-A/B 保存済み fixture **39 テスト** PASS（controller オフライン） |
| 無残留・RAM・commit 回復 | **PASS** | 関連 **67 PID** 照合しすべて不在。空き物理 RAM `26,799,267,840 -> 26,765,762,560 B`（`-31.95 MiB`）、commit 使用量 `9,135,493,120 -> 9,166,782,464 B`（`+29.84 MiB`）、commit 余裕 `127,924,731,904 -> 127,893,442,560 B`（`-29.84 MiB`）。非 GPU 回復床 16 GiB・128 MiB 許容内。試験一時ファイル 36 件とディレクトリ 15 件を削除確認 |

- **オフライン追加確認（M-02-A）**: Linux PS 7.4.22 / Python 3 で Startup Check Python 27 テスト、M-19 23 チェック、HIP-4 旧 Event Gate 7 チェック、MatrixComparison / 背景活動 5 チェック、MonitoringQuality / MatrixQuality（Linux fixture）が PASS。
- **運用実績（M-02-B）**: 実機操作 30 回（SSH 25、SCP 5）、タイムアウト 0、GPU 計測 0。

---

## 4. 未確認事項・残存課題と引き継ぎ

1. **E2C2 当時の原 XML 未照合**: E2C2 当時の `Record ID 53455`〜`53457` の原 XML は未照合（追跡項目として保持）。
2. **ライブ実ログでの陽性未確認**: B3 で監査した実ログ 6 件に対象 2 イベントが存在しなかったため、ライブ陽性試験は `SKIP`（保存済み実 XML で陽性確認済み）。
3. **正式配置・有効化・GPU 実測は未実施**: 正式ランチャー（`Invoke-Attended.ps1`）、`Read-PpEventDelta.ps1`、監視ツール（`Monitor-LlamaProcess.ps1`）の実機配置・有効化、`TOOL-PINS.json` 更新、有人対話セッションでの正式 Run、GPU 実測は **`M-01`〜`M-03` の累積検証** に引き継ぐ。
4. **M-03 開始条件**:
   - `M-19`（`CLOSED` 初期対策完了）、`M-01`（`CLOSED` 修正採用・非 GPU 検証完了）、`M-02`（`CLOSED` 修正採用・非 GPU 検証完了）がすべて GitHub `main` に保存済みであること。
   - 運用者が M-03（r6 `Invoke-BenchmarkMatrix.ps1` を参考にした複数ケース連続計測上位コントローラー最小版）の実装を承認すること。
   - 厳格な有人計測・事前点検・終了監査・Job 無残留・RAM/VRAM 回復・温度・イベント確認を省略せず、安全性確認済み構成の範囲を明示する設計を守ること。
