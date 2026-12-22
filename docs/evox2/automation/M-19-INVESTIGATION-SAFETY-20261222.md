# M-19 実機調査コマンド安全性改善 記録（2026-12-22）

- **状態**: **`CLOSED`（初期対策完了）**
- **基準 main（保存前）**: `873845b1bb662a18217a5c9ea1357aeafc9238a0`（tree `dcb028e602b0d2fd49d35270cca2b6a3a582280d`）
- **対象工程**: `M-19-A` -> `M-19-B` -> `M-19-B-R1` -> `M-19-SAVE`
- **正式採用ツール**: [tools/evox2/experiments/m19-investigation/Read-Evox2InvestigationState.ps1](../../../tools/evox2/experiments/m19-investigation/Read-Evox2InvestigationState.ps1)（[README](../../../tools/evox2/experiments/m19-investigation/README.md) / [回帰テスト](../../../tools/evox2/experiments/m19-investigation/tests/Test-InvestigationState.ps1)）
- **更新運用文書**: [AGENT-RULES.md](AGENT-RULES.md) / [BENCHMARK-RULES.md](BENCHMARK-RULES.md) / [RUNBOOK.md](RUNBOOK.md)

## 1. 背景

2026-12-21 の B08 過去ログ調査中に、以下の残留 PowerShell プロセスによる異常メモリ消費が発生した。

- **PID**: `7448`（親 PID `8580` `cmd.exe`、起動 `21:36:58 JST`）
- **Working Set**: `28.418449 GiB`
- **Private Bytes**: `43.244728 GiB`
- **CPU 時間**: `2420.265625` 秒

このプロセスは B08 初回計測と競合し、メモリ逼迫（最小空き RAM `0.1882 GiB`、終了後の再計測では `7.7872 GiB`）に影響した。`UMA96GB` 環境で同種の異常メモリ消費が発生した場合、ホスト RAM 不足により実機が応答不能となるリスクがある。

なお、**根本原因は未特定**であり、**SSH タイムアウトとの因果関係は確定していない**。対象 `resources.csv` は `7,615 bytes` であり単純な大容量 CSV 展開とは断定できないが、`ConvertTo-Json -Depth 10` 等を含む複雑な PowerShell オブジェクト変換が原因候補として記録されている（[KNOWN-ISSUES.md](KNOWN-ISSUES.md), [UMA64 比較記録](../ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md)）。

## 2. 各工程の経緯と検証結果

### 2.1 M-19-A（独立診断の限定実装・ThinkPad オフライン検証）

- 入力レビュー ZIP: `M-19-A-REVIEW-20261222.zip`（SHA-256 `a256b50ad4c30a43909e20d35708a08677175891719b090c7046657097f8ef25`）
- 既存の `tools/evox2/benchmark/Evox2.Memory.psm1`（`Get-Evox2SystemMemory` / `GetPerformanceInfo`）を再利用し、非 CIM 手段（`System.Diagnostics.Process`）による独立診断ツールを限定実装した。
- 出力バイト数・ランキング件数（上位 10 件）・候補件数・実行時間の制限、および `AGENT-RULES.md` / `BENCHMARK-RULES.md` / `RUNBOOK.md` への安全規則追記を実施した。
- ThinkPad（PowerShell `7.4.22` / Linux）でオフライン模擬テスト **17 件合格**、関連する既存回帰テスト **58 件合格**（起動点検 Python 27、バックグラウンド活動 PowerShell 5、HIP-I3 同一性 4、live adapter 終了・RAM 回帰 22）。
- 過去の ADLX 記録再生 1 件は指定コミットに同梱されない入力の不足により未検証。
- 実機操作なし（SSH 0、SCP 0）。

### 2.2 M-19-B（Windows PowerShell 5.1 実機非 GPU 検証）

- 入力レビュー ZIP: `M-19-B-REVIEW-20261222.zip`（SHA-256 `cdf28097a276c3107afe69da456d8a1566ca1f9ce8ca542cc7c86a383f8b30be`）
- Windows PowerShell `5.1.26100.10248` x64 で、`Sort-Object` にハッシュテーブルのキー名を文字列プロパティ名として渡す互換性不具合を発見し、値を明示的に読む式へ修正した（回帰テストは Linux PowerShell 上で 18 チェック実施）。
- 通常診断で選択 17 PID 中 15 PID の起動時刻を取得できず、明示 `HOLD`（終了コード 2）となった。
- 通常診断が `HOLD` のため実施条件を満たさず、SSH タイムアウト試験は **`SKIP`** とした。
- 実機操作: **計 39 回**（SSH 31 回、SCP 8 回）。実機操作の手動承認 **0 回**、共有公開の手動承認 **1 回**。

### 2.3 M-19-B-R1（スキーマ 2 分離・実機再検証・SSH タイムアウト試験）

- 入力レビュー ZIP: `M-19-B-R1-REVIEW-20261222.zip`（SHA-256 `c2f611c121565114ea9df03d3ac949561fde157370df26e5d77d9c2311ae7e95`）
- **全 Phase PASS**（A 限定修正 / B オフライン回帰 / C 実機限定再検証 / D SSH タイムアウト / E 初期対策完了判定）。
- **スキーマ 2** で以下を明確に分離した。
  - `memory_observation`: `complete` / `incomplete`（RAM・commit、プロセス列挙・名称・メモリ値で判定）
  - `candidate_state`: `none` / `review_required` / `identity_unavailable` / `incomplete`
  - `target.state`: 明示 PID の一致 / 同一性不一致 / 同一性不明 / 採取時点の不在 / 取得中の終了
  - `status` / 終了コード: メモリ観測完了・候補なし・明示対象なしで `observed` / `0`、候補照合・観測欠損・明示対象・出力上限のいずれかで `HOLD` / `2`
- ThinkPad オフライン模擬テスト **23 件合格**（PowerShell `7.4.22`）。
- Windows PowerShell `5.1` 通常権限（Boot FILETIME `134424140155000000`）で以下を確認した。
  - メモリ観測完了（`memory_observation=complete`）、メモリ列挙取得不能 0 件。
  - 起動時刻取得不能 **15 件** を明示し、未確認候補（`candidate_state=identity_unavailable`）に対する終了コード `2` の **`HOLD` を維持**。
  - 候補 3 件のうち 2 件は今回起動した計測用 cmd と Python で診断後に不在を確認。残る `cmd.exe` PID `17368` は `AMDRSServ` 子の系譜・同一 Boot・CPU 観測値 0・継続した低メモリ使用を記録し、運用者確認により AMD 常駐処理と照合した。
  - Working Set / Private Bytes の両ランキング上位 10 件と降順を確認（別採取との PID 一致: Working Set 10/10、Private Bytes 9/10）。
  - 出力上限 256 bytes 指定で 140 bytes の有効な UTF-8 HOLD JSON（終了コード 2）を確認。
  - 明示 PID 同一性 4 ケース（一致 / 不一致 / 不明 / 期限後不在）を実機確認（FILETIME を 1 変えた不一致試験は入力模擬であり、OS の PID 再利用は誘発していない）。
- **SSH タイムアウト試験 1 回**:
  - 固定待機時間 5 秒の無害な Python 待機プロセスを起動し、識別情報受信から約 0.5 秒後にローカル SSH を強制終了（開始から 829 ms、クライアント終了 `-9`）。
  - 切断直後の別接続で、同一 PID（`11760`）・実行パス・Creation FILETIME を持つ待機プロセスと親（`cmd.exe` PID `3964`）の残留を確認。
  - 自然終了期限後の再確認で関連プロセス（PID `11760`, `3964`, `17384`, `15612`）の不在を確認。
  - RAM・commit 回復を確認: 空き RAM / commit 余裕は試験直前 `23.725 / 118.128 GiB` -> 期限後初回 `23.554 / 118.060 GiB` -> 追確認 `23.762 / 118.136 GiB`。
  - 検証領域（15 ファイル・7 ディレクトリ）をハッシュ確認後に整理済み。
- 実機操作: **計 22 回**（SSH 20 回、SCP 2 回、意図的タイムアウト 1 回含む）。実機操作の手動承認 **0 回**、共有公開の手動承認 **1 回**。

## 3. 診断負荷比較（M-19-B / M-19-B-R1）

| 指標 | M-19-B（通常診断） | M-19-B-R1（通常診断） | 備考 |
|---|---:|---:|---|
| 実行時間 | `512 ms` | `513 ms` | 単一実測値 |
| 標準出力 | `3,861 bytes` | `4,002 bytes` | UTF-8 厳密デコード可 |
| 最大 Working Set | `105.77 MiB` | `108.48 MiB` | R1: `113,750,016 bytes`（約 50 ms 間隔・10 サンプルの最大値） |
| 最大 Private Bytes | `86.69 MiB` | `89.72 MiB` | R1: `94,081,024 bytes`（約 50 ms 間隔・10 サンプルの最大値） |

> **注意**: R1 の最大 Working Set / Private Bytes は約 50 ms 間隔の 10 サンプル中の最大値であり、サンプル間に発生した厳密な瞬間ピークではない。

## 4. 採用範囲と制約

正式採用する対象は以下のとおり。

1. 独立診断ツール `Read-Evox2InvestigationState.ps1`（スキーマ 2）と回帰テスト 23 チェック。
2. 読み取り専用調査コマンドの安全規則（`AGENT-RULES.md`）。
3. 計測直前の RAM・commit・メモリ上位プロセス確認（`BENCHMARK-RULES.md`）。
4. SSH タイムアウト後の残留確認・同一性照合・回復確認手順（`RUNBOOK.md`）。
5. メモリ観測の完了（`memory_observation=complete`）と運用上の `HOLD`（終了コード 2）の分離。

- **`memory_observation=complete` や終了コード `0` は正式 GPU 計測開始許可ではない。**
- 既存の `tools/evox2/benchmark/Evox2.Memory.psm1`、正式ランチャー、既存監視ツール、製品ソース、安全閾値、正式 PASS/HOLD 判定、`EventAudit`、preflight は無変更で維持する。

## 5. 残存課題（解決済みと扱わない項目）

> **注意**: 無害な固定待機プロセスで残留検出を実証したことと、PID `7448` の異常メモリ消費を再現・解決したことは別の事実である。

1. PID `7448` の異常メモリ消費の根本原因（未特定・再現禁止）。
2. SSH タイムアウトと異常メモリ消費の因果関係（未確定）。
3. 別ユーザー・保護プロセスに対する起動時刻・実行パス等の同一性情報取得制限。
4. 有人通常権限セッションでの独立診断の実機検証。
5. 単発スナップショット採取における短命プロセスの見落とし。
6. 正式ランチャーへの統合（`M-01` 終了保証、`M-02` イベント分類、`M-03` 連続実行制御との境界を後続レビューで決定。統合先は `M-08` と連携）。

## 6. 次工程への接続

`M-19` は初期対策完了として `CLOSED` とする。次工程順序は以下とする。

**`M-01` -> `M-02` -> `M-03`**

`M-01` は `monitor_ended` 競合の修正と、非 GPU ダミー子プロセスによる回帰検証を対象とする。
