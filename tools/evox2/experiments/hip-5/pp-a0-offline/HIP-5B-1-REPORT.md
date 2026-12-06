# HIP-5B-1 FAST PLE16 PP-A0 実装・オフライン検証

**ThinkPad オフライン検証 PASS。Windows ビルド、GPU 数値・性能、実行監督の適格化は未実行。** PP-A0 のソース、fixture、独立 FP64 参照、テスト、次工程の限定手順をこのレビューに収録した。

## 基準と実装

- 公開 GitHub の main `6e0c36e2d1f9b551c07e2005adf85cdb970702c0`、HIP-2/3 累積 `ce6ce3646d7da98b028447b8f42697c78f26f897`、固定製品 `a650d641ee99198543697e1e3913c593059721f7` の ref を確認。main の STATUS、運用ルール、ランブック、計測ルール、環境・既知問題、BACKLOG と HIP-4 記録を照合した。
- HIP-5A の共有 ZIP を隔離入力へコピーし、SHA-256 `cd6446214ccfe307f9007ac48c908612d58eb8cb9f997d1634af5348fa35b950` に一致してから展開した。ZIP と既存の HIP-5A ディレクトリの `SHA256SUMS` は `53df1788dd2b66cfc5d72942e9222e5614d698d8f3a490fabecf477053fedb26` に一致し、双方の8件が検証済み。REPORT、SOURCE-TRACE、COST-MODEL、NEXT-STEP、PROVENANCE を参照し、レビュー済み PASS を継承した。
- 既存 TG-A0 から通常 h3n 固定 pin、単一 device と絶対パス、no-alloc graph、arena/配置検証、独立 decoder の根拠を引き継いだ。新しい展開先は `pp-a0/`。h3n の F32 展開＋SGEMM を呼ぶ単一 op を構成し、GPU Event 計器、直接 dot、診断 v2、高速化カーネルの組み込みは 0 件。 [実装と設計](PP-A0-DESIGN.md)

## 検証結果

| 項目 | オフライン結果 |
|---|---|
| scale / nibble | 256 scale × 16 code、全4,096 値が固定 HIP2A Python decoder と F32 bit 一致 |
| 小規模数値 | E=32/T=2,16 の6件。整数スケールによる別積和と FP64 参照を全 valid 出力で照合し、sentinel を含む計 1,024,000 点を検証。負ゼロ sentinel、同一 expert の slot 入れ替え、非有限を検出 |
| 主3条件 | T=1024/E=512。fixed/rotate は U=512、全512が20列。hot8 は 1024列×8、773列×2、1列×502。1 op は valid 10,240。最後の schedule の数値抽出範囲は各 1,546 点 |
| 追加条件 | U=10/128、U=128の4 bank 集合回転、T=349/512/885/2048、compact を含む、全17設定・292 schedule。fixture ID の順、実 U、分布、valid、ID/parent/W/X の再現性指紋を記録 |
| 拒否 | shape、stride、span、offset、root、ID 範囲、整数 overflow、host/device 予算直下、モード/反復不整合と不正 JSON を CPU で拒否。GPU assert を起こす負試験は 0 |
| h3n ABI 静的照合 | SHA-256 確認済み HIP-4B-2 の保存済み import/export 記録で使用 API を確認。現機のファイルと PP-A0 のリンクは未確認 |
| 出力 | CPU 側で同じ report writer を使い、verify/timing の JSON/CSV を生成して監査。phase、比較点数、配置、指紋、異常データの否定テストを確認 |

[CPU 結果](results/offline-cpp.log) · [独立テストと入出力検証](results/offline-python.log) · [fixture 集計](results/fixture-summary.csv) · [ABI の静的照合](results/abi-static.log) · [ASan/UBSan](results/offline-sanitizers.log)

## 判断と未確認

- 通常性能計時は入力準備済みから同じ backend stream の最終同期まで。cold の後に warmup 5 と steady 20。数値照合は timing の最終 ID で別 replay を1回行い、定常集計から除外する。独立プロセスの計時・回復は監督に委譲した。
- fixture は初期 case を明示した。両端行を含む主条件の数値抽出は active expert 全体と最終 token の全 slot を対象とする。offset 付き compact は 40 B の余分な parent 行を使う。2 GiB の host/device 設計予算には pool 64 MiB、BLAS 256 MiB、device runtime 128 MiB と host runtime 128 MiB の仮置きを区別した。実メモリ上限、同期中の停止可能性、性能は未測定。
- Windows のコンパイルとリンク、DLL/SDK/driver/boot と gfx1151、GPU 配置・supports-op、sentinel scatter、FP64 基準への一致、同一 stream の実効境界、cold・定常性能、host/device 実量、監督故障注入と回復は今後の実証。 [Windows 未実行手順](WINDOWS-HANDOFF.md) · [HIP-5B-2 限定修正案](HIP-5B-2-TOOL-REQUIREMENTS.md)

EVO-X2 への SSH/SCP・実機操作、製品・GPU ベンチの configure/build、GPU 実行、モデル・推論・backend-op、製品・既存 worktree・共通監督ツールの変更、GitHub commit/push は各 **0 件**。レビュー引き渡しで停止する。 [実行記録](COMMANDS.md) · [来歴](SOURCE-MANIFEST.tsv) · [原版の SHA256SUMS](../SOURCE-MANIFEST.tsv)
