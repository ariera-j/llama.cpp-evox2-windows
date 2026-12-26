# Codex 再開（B01）への引継ぎ

- **作成日**: `2026-12-26 JST`
- **対象**: `M-01-M-03-CUMULATIVE-B01-20261226` 再開（Codex 5 時間枠 `16:15 JST` 自然リセット予定後）
- **Codex 既存作業先**: `/home/agent/codex-evox2-controller/M-01-M-03-CUMULATIVE-B01-20261226`（**本保存工程では一切変更なし**）

## 1. 基準コミット・固定ハッシュ

| 項目 | 値 |
|---|---|
| A1 実装基準 `main` | `b4f8949635992b6d45ec50b99882c547ba86cea0`（Tree `494cb22f0158384ebfcb8fba2762f2d65bee7aaf`） |
| 保存前 `main`（AUDIT-SAVE） | `42e33a7c555b0a22e538304399f8e3d8669c9b22`（Tree `f8b1680855a5c728860e82b1ac09ba642f64d28b`） |
| A1 保存後 `main` | 本保存コミット（push 実績はレビュー ZIP 内 `GITHUB-PUSH-EVIDENCE.txt` に記録） |
| リポジトリ内候補ソース保存先 | `tools/evox2/experiments/m01-m03-cumulative-a1-20261226/candidate-source/`（101 点） |
| リポジトリ内独立レビュー・引継ぎ先 | `docs/evox2/automation/m01-m03-cumulative-a1-save-20261226/` |
| 配置候補 ZIP SHA-256 | `d58f5e4468957c4d20e5bd5a980638eaea4151c6c566a242f66c6f3e33363b43` |
| `DEPLOYMENT-MANIFEST.tsv` SHA-256 | `218d1c86ef87e80009452afcb0d4d81a6d6435851efde2d6bec146f4882dd394` |
| A1 レビュー ZIP SHA-256 | `61054aab85a200b8363810cf80d4126bebfd368de0872cce2124a3be1d0d4058` |
| A1 独立レビュー ZIP SHA-256 | `24d06ca52cd623f419822acef6224fdd1a6077c1177666a38aa9343be570e9c2` |
| AUDIT-R2 レビュー ZIP SHA-256 | `d02f0a7d75602cc8e78a2e0e46fa8936ba55981b3f0a11cf3bf20ece659fd693` |
| AUDIT-SAVE レビュー ZIP SHA-256 | `793c4deba78442a0a04c4fde3f4556fe2d123828b303dd3affe2034ac716b0b0` |

## 2. 再開時の必須確認

1. **新 `main` と A1 原本の差分確認**: 本 A1 保存により `main` が `42e33a7c...` から進むため、新 `main` が A1 保存コミットであることを `git ls-remote` で確認し、`candidate-source/` 101 点および配置候補 ZIP・`DEPLOYMENT-MANIFEST.tsv` が原本と完全一致することを確認する。
2. **B1 書込み前の SSH 側最終再点検**: 中断直前に未実行だった最新状態の再点検を実施する（BITS/DO 転送、更新ワーカー、Boot/FILETIME、新規イベント差分 `System > 80689` 等、空き RAM/commit、隔離先不在）。
3. **既存 B01 証跡の再利用条件**:
   - 入力 ZIP 4 本の検証結果、旧資産 142 行・未配置 5 行・過去 `runs` 19 件・F-05 計画補完は、**対象 SHA・Boot・環境が変化していない場合に限り** 再利用可。
   - **動的状態（BITS/DO、更新プロセス、イベント差分、RAM/commit、時刻同期、隔離先・owner 不在）は再利用不可**。再開時点で必ず再取得する。
4. **独立レビュー指摘 F-01〜F-08 の扱い**:
   - 本保存工程ではコード修正を実施していない。
   - F-01（`Flush` 無期限待機）、F-02（`MainModule.FileName` 一過性例外）、F-03（dispatch 例外時の子残留）、F-04（Windows 固有 API 実機検証）は **B2** で実機検証・必要時修正判断を行う。
   - F-05 は B01 にて計画補完済みと運用者報告あり（Codex 原本照合は再開時に Codex 側で実施）。
   - F-06〜F-08（低重要度）は後続改善候補として保持。

## 3. 継続制約（不変）

- `M-03` **OPEN**、M-19 原判定 **HOLD**、正式配置・GPU 検証 **HOLD**、承認済み計測ケース **0 件**
- 公式イベントカーソル: **`System 75226` / `Application 49460`（未更新）**
- 未承認事項（自動除外追加、公式カーソル更新、B2 開始、実 owner 作成、ACL 試験書込み）は別途承認なしに実行しない
