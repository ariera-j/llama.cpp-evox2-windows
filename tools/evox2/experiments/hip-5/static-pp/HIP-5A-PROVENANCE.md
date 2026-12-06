# HIP-5A 引き渡しと来歴

成果物は `<HIP-5A 作業先>` に保存。実行可能な新規コードは理論コスト算出用 Python のみ。既存 worktree と製品・実験コードは読取対象として扱った。GitHub への書込みと共有ディレクトリへの公開は 0 件。

| 役割 | ソース |
|---|---|
| main 文書・ツール | `6e0c36e2d1f9b551c07e2005adf85cdb970702c0`、GitHub `refs/heads/main` と一致。指定されたルート AGENTS、STATUS、運用ルール、環境、ランブック、既知問題、計測規則、最新4文書を同 SHA で参照 |
| HIP-2/3 累積ソース | `ce6ce3646d7da98b028447b8f42697c78f26f897`、GitHub `refs/heads/codex/b12651-rocmfp4-hip3a-20261129` と一致 |
| 固定製品 | `a650d641ee99198543697e1e3913c593059721f7`、GitHub `refs/heads/codex/vulkan-manifest-cpu-variants-20261124` と一致 |
| HIP-4 候補 | main の `tools/evox2/experiments/hip-4/direct-dot/hip-fast-tg-direct-dot.patch`。元ソースとの hunk/context を `git apply --check` で検査。診断 v2 は別パス、別ハッシュで照合 |
| Vulkan 参考 | 32k b11588 `1c3167fb6e0cf4ab16be49fe0b817fad0960cbdb`、64k b11561 `bddcbf2f1be06a5b8121e89fc28f7cbfc80fe451`。両 SHA を GitHub から直接取得 |
| Tensor と一次ログ | main の HIP-I3A tensor-targets と ThinkPad B1-2E の同名 CSV をバイト照合。ThinkPad の全 tensor CSV、HIP-4A 既存分析、先行 B1-2E-D 32k/64k と E 32k の stderr を参照 |
| 直接 dot 実測証跡 | main の HIP-4 `README.md`、`SOURCE-MANIFEST.tsv` 50 行、`results/` 全 8 TSV。公開版 hash、run 成績、原アーカイブの保全記録を照合。ZIP は新規に展開していない |

公開の生ファイル 136 件（main 76、HIP 36、Vulkan 各12）を取得 SHA の Git tree に対し blob hash で照合。各 SHA-256 とローカル入力の SHA-256 は [HIP-5A-INPUTS.tsv](HIP-5A-INPUTS.tsv)。ローカルログはワークスペース相対パス、公開ファイルはその commit 内のパス。`reference/` と `github-refs.tsv` は作業用参照。

### ローカルで再読した元ログ

| RunId 末尾 | ローカルの既存証跡（先頭は `../hip-4a-20261205/evidence/`） | 主に参照した行 |
|---|---|---|
| `3d563c61b6e7` | `HIP-I3-B1-2E-D-32K-64K-BENCHMARK-20261205/runs/20261205-122317-823-cli-rocm-b12705-ctx32768-3d563c61b6e7/stderr.log` | 182–215 条件と予定、262–333 callback/進捗、340–351 数値と警告 |
| `8c9c14f5147d` | `HIP-I3-B1-2E-D-32K-64K-BENCHMARK-20261205/runs/20261205-124302-984-cli-rocm-b12705-ctx65536-8c9c14f5147d/stderr.log` | 182–215 条件と予定、262–398 callback/進捗、403–414 数値と警告 |
| `560001919e54` | `HIP-I3-B1-2E-E-OLD-IQ3-32K-CONTROL-20261205/runs/20261205-131702-385-cli-rocm-b12705-ctx32768-560001919e54/stderr.log` | 185–217 条件と予定、302–末尾 数値と同警告が無いこと |

純粋な PP 分解の原トレース、候補 DLL の 32k/64k 各 run の非公開原 stderr・イベント原 JSON・実機固有 runtime pin/adapter 配置は、現ワークスペースに確認できたファイルからは取得不能。公開集計と検証記録を候補版の証跡として使用。元 raw を閲覧できた先行版の測定値・時刻と混合していない。

### 実施コマンドの分類

| 分類 | 実行内容 |
|---|---|
| 公開読取 | web による GitHub/AMD 公式資料の参照、認証なしの `git ls-remote`、隔離先の shallow・blobless `git clone --no-checkout`、Vulkan SHA 固定 fetch、raw HTTPS read |
| ThinkPad 読取 | `rg`、`nl`、`sed`、`cat`、`git ls-tree`、`git status`、候補パッチの `git apply --check --no-index`、ローカル原ログと公開 TSV の照合 |
| 成果物作成・検証 | 隔離先で Markdown、Python、CSV、来歴 TSV を作成。Python 標準ライブラリで log 集計、4,096 復号値の binary16 exactness 検査、blob/manifest と入力 tensor 検査、コスト再生成、`cmp`、`sha256sum` |
| 承認・実機・書込み | 手動承認要求 **0**。EVO-X2 接続・操作・状態確認、ビルド、GPU、モデルロード、推論、backend-op、製品/実験ソース変更、GitHub commit/push 各 **0** |

初回の web commit ページ表示は Internal Error になり、HTTPS の GitHub ref/raw と Git tree で照合した。トップディレクトリの `git status` は Git checkout が無いため失敗し、新規の隔離 clone を使用。そこは no-checkout なので通常の status は空 worktree と HEAD の差を表示する。任意のソース探索で `ggml/rocmfp4/rocmfp4.cpp` は HTTP 404。固定ツリーにある `rocmfp4.c` を同じ SHA で取得した。他の SHA への代用、実機再試行は 0。未確認の実機・計器条件は [次工程](HIP-5A-NEXT-STEP.md) に記載。

### 成果物

- [HIP-5A-REPORT.md](HIP-5A-REPORT.md)
- [HIP-5A-SOURCE-TRACE.md](HIP-5A-SOURCE-TRACE.md)
- [HIP-5A-COST-MODEL.md](HIP-5A-COST-MODEL.md)
- [HIP-5A-NEXT-STEP.md](HIP-5A-NEXT-STEP.md)
- [hip5a_cost.py](hip5a_cost.py) と [HIP-5A-COST.csv](HIP-5A-COST.csv)
- [HIP-5A-INPUTS.tsv](HIP-5A-INPUTS.tsv) と本書
- [原版の SHA256SUMS](../SOURCE-MANIFEST.tsv) に上記8ファイルの SHA-256 を収録
