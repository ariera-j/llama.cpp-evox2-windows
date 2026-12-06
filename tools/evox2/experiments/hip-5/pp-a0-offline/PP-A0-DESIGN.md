# PP-A0 設計

## 演算と配置

対象は HIP-2/3 累積 `ce6ce3646d7da98b028447b8f42697c78f26f897` の通常 h3n ビルドによる FAST down `GGML_OP_MUL_MAT_ID` 1 演算。TG-A0 の独立 EXE、staged DLL の絶対パス、単一 ROCm0、no-alloc graph、device arena、割当前後の支持照会、W の expert 単位生成を踏襲した。TG-A0、直接 dot、診断 v2 は参照資料。通常 h3n の SHA-256 をコードで固定し、外側の監督で全依存を照合する。 [TG-A0 正本](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/6e0c36e2d1f9b551c07e2005adf85cdb970702c0/tools/evox2/experiments/hip-4/tg-a0-bench)

| Tensor | GGML 形状 | Byte stride | Span と割当 |
|---|---|---|---|
| W FAST 101 | `[640,2560,E,1]` | `[17,340,870400,870400E]` | span `870400E`、root allocation は末尾 padding 204 B を加算 |
| X F32 | `[640,10,T,1]` | `[4,2560,25600,25600T]` | 独立 root、span `25600T` |
| Y F32 | `[2560,10,T,1]` | `[4,10240,102400,102400T]` | 独立 root、span `102400T` |
| ID parent I32 | `[P/4,T',1,1]` | `[4,P,PT',PT']` | root、`T'=T`。compact の 40 B offset ケースでは `T'=T+1` |
| IDs I32 | `[10,T,1,1]` | parent と同じ | view、span `(T−1)P+40`、固有割当 0 B |

`P=2048` で小規模 view offset 4 B、`P=40` では先頭行を飛ばす offset 40 B を用意した。標準配置の T=1024 は parent 2,097,152 B、view 2,095,144 B。compact の同条件は 40,960 B。ID の穴と未使用領域は `-99` で埋め、論理 ID に対しては `-1..E−1` を強制する。GPU には root 全体を upload し、演算が読む ID は view の stride と offset で指定する。

GGML graph は先頭の ID view と末尾の演算で構成される。割当前に型、4 軸形状と stride、span、alignment、root/view、支持結果、実効 allocation-size と arena 要求量を照合する。割当後は ROCm0 非 host buffer、root ごとの相対アドレスと境界、重複なし、view pointer、支持結果を再照合。X は `X[k,s,t]` を各 slot に与え、重複 expert の slot にも独立の activation を与える。 [固定 FAST 支持条件と実装](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-cuda/ggml-cuda.cu#L2560-L2684)

| ケース | 判定契約 |
|---|---|
| T=2/16 の有効 ID、重複 slot、混在 `-1`、全 slot `-1`、padded/compact と上記 offset | 固定ソースで条件を確認。小規模 GPU 検証候補。実機支持・数値は未実行 |
| pitch < 40、4 B 非整列 pitch・offset、root 外 span、view root 自体が view、FAST 不正 block shape | 支持拒否の CPU 負例。実行しない |
| ID が `-2` または `E` 以上 | CPU の値域拒否試験。GPU へ渡す経路なし |
| compact の余分な parent 領域なしで正 offset、性能条件の非ゼロ offset、未登録 shape | PP-A0 の設定拒否。許容範囲を拡大する場合は個別レビュー |
| host X/ID/Y、非連続 W、host staging、複数 GPU、他 op | PP-A0 の設定対象外。backend 本来の支持可否は固定ソースの条件に従う |

## Fixture

- balanced512 fixed は `n=10*t+s` につき `e=n mod 512`。T=1024 は全 expert が 20 列。
- balanced512 rotate は長さ `R=10T` の flat slot に全単射 `(a*n+b) mod R` を適用し、fixed 列から ID を取る。 `a` は `3+2*(seed mod 127)` から増やす最初の `gcd(a,R)=1` の奇数、`b=1+(seed mod (R−256))+step`。全512 expert と histogram を保持し、token/slot 割当が変わる。backend は expert 昇順で処理する。
- hot8 は slot 0–7 を expert 0–7 に固定。slot 8–9 の token-major 列で expert 10–511 を各1回、残りを expert 8/9 に交互に配る。 `n_e` は 1024 が8、773 が2、1 が502。
- U=10/128 の fixed は `n mod U`。U=128 の集合回転は同じ割当を `128*(step mod 4)` だけずらす。4 つの互いに素な bank 間で SGEMM の列数を保持する。W arena はいずれも E=512 全体を含む。
- 小規模では W の 16 個の scale 境界候補 `0,1,7,8,9,15,16,63,64,119,120,125,126,127,128,255`、両 nibble の全16 code、code 0/8、scale 0 と負 code による負ゼロ、X の負ゼロ、最初と最後の行を含める。重複 slot と sentinel は同居できる。

`fixtures.json` に主3条件と追加候補を含む17設定。step は 0–255、seed は uint32。各 op の seed は config に共通で、`schedules.json` が step、IDの全順序、expert別 count、実 U、valid、論理 ID と parent の hash を保持する。FNV-1a 64 bit は小端 I32/F32 または packed byte 順に処理する再現性指紋。成果物・DLL の整合性には SHA-256 を使用する。W/X は CPU `fingerprints` で事前生成した値と worker が実際の upload 用データから算出する値を突き合わせる。 規則の出典は照合済み HIP-5A アーカイブ内の `HIP-5A-NEXT-STEP.md`。

## 数値と計時

独立 decoder は UE4M3 scale の算術と FP4 codebook を使い、PP の expert/slot を CPU 上で直接引く。GPU の grouping、gather、BLAS、scatter から参照値を生成する処理はない。積は FP64 で加算し、`1e-7 + γ(2K) Σ|wᵢxᵢ|` を適用する。 `γ(n)=n·2^-24/(1−n·2^-24)`。sentinel はビット単位の `+0`。相対誤差の分母が 0 の点は相対最大から除外し、絶対誤差と pass/fail には含める。有限の比較点で RMS を計算し、全 Y を走査して非有限、全 sentinel、Y 全体の hash を記録する。比較点数、失敗点数、最初の不一致位置と最大絶対誤差位置を token・slot・row・expert で保存する。

小規模は全点。大規模では各 active expert の最初の出現の row 0 と決定的な中間行、その expert の最後の出現の row 2559、最終 token の全10 slot の両端行。hot8 の singleton 全502を含む。主3条件の最後の step では重複除去後 1,546 点。検証対象は verify モードの単発、または timing の最終 ID を用いた独立した数値再演算。回転の別 step や別 bank を検証する場合は `verify` と `first_step` を指定できる。

| 区間 | 測定 |
|---|---|
| fixture generation | ID 全 schedule、X と W chunk 生成・指紋計算。W 生成と upload は交互に行い個別に加算 |
| fixture upload | W, X, ID parent、初回 Y poison、ready の同期。各 op の ID upload は op の直前に完了 |
| cold、warmup、steady | `steady_clock` で ready 後から `ggml_backend_graph_compute` の戻りまで。cold 1、既定 warmup 5、steady 20。固定実装は enqueue 後に同一 backend stream を同期する。op 内 ID D2H、group、gather、展開、SGEMM、最終 scatter と同期を含む |
| validation replay | timing のみ、Y を NaN パターンで再初期化し同期した後、直前の ID で 1 op。steady 集計外で個別記録。verify は初回の Y poison をそのまま利用 |
| readback と CPU reference | D2H とホスト領域準備、FP64 参照と全 Y 走査を別計時 |
| ファイル出力 | schedules.json と ops.csv の書き出し・close。result.json 自身や最終マーカーは外側のプロセス計時に含める |
| プロセス全体 | 監督が OS の起動試行直前から対象 handle の終了確認まで単調時計で計測。worker の `main_to_summary_ms` は main 入口から要約作成途中まで。worker の `process_index` と `run_id` を監督の繰り返しに対応付ける |

`ops.csv` は cold/warmup/steady の各 raw wall と UTC 両端、step、hash を保存。定常の中央値、最小・最大を JSON に保存する。UTC はイベント窓との照合用。デフォルトは独立3プロセスを今後の計画とし、それぞれの in-process 反復と区別する。GPU Event、dispatch 単位の計器は後続。SGEMM-only と dequant-only は別 EXE/別承認の候補で、PP-A0 の `K/M`、packed fixture と `n_e` ヒストグラム、pin と出力監督インターフェースを接続点とする。 [同期ラッパー](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-backend.cpp#L809-L815)

## メモリ

T=1024 の論理要求は 683.328 MiB、T=2048 は 935.406 MiB（arena の alignment と末尾 padding を含む）。W=425 MiB、T=1024 の X/Y=25/100 MiB、ID parent=2 MiB。scratch は sort 用 X/Y、ID の双方向 map `8R`、直列に使う単一 expert 展開 `4KM`。pool 追加容量 64 MiB、BLAS workspace 256 MiB、runtime 128 MiB は初回設計の保守的な仮置きであり、計測値と上限保証は次工程で確認する。これらを加えた T=1024 の device ゲートは 1,131.328 MiB。host は全 schedule の ID bytes、X、単一 W expert chunk、Y readback、参照作業領域と backend grouping、128 MiB の runtime 枠を個別加算する。FP64 の Y 全 mirror は保持しない。UMA の OS commit と GPU の課金範囲は監督側で別に記録する。

設定上の host/device budget は各 2 GiB が既定かつ上限。チェック付き加算・乗算、許容形状、backend の indexing 制限、view 範囲、算定済み budget を CPU で確認する。Windows worker は backend load 後、tensor GPU arena の確保前に実効要求量を再照合する。runtime 内部初期化・workspace の実量、物理 RAM・DXGI の実予算・同期割当中の停止遅延は監督の検証対象。

## ファイル契約

- 入力は `fixtures.json` の catalog または `pp-a0-config-v1`。 `pp_a0_io.config_args()` が固定順の argv に変換する。検証モードは warmup/samples=0、性能モードは samples=1–100、warmup=0–100。
- CPU `plan` は `plan` と `schedules` を標準出力へ返す。 `pp_a0_io.py plan` は入力、型・範囲、layout、メモリ加算、各 expert 件数、ID/parent のハッシュを検証する。 `fingerprints` は W/X の内容を生成して指紋を取る。 `reference` は `token,slot,expert,row,value,bound` CSV を出力する。
- worker は既存ディレクトリへの記録を拒否し、新規 run-ID ディレクトリへ `ops.csv`、`schedules.json`、最後に `result.json` を出す。result.json は同一ディレクトリの一時ファイルから rename する。起動メタデータと phase は stdout、例外は stderr。両ストリームの外側保管は監督が担当する。
- `pp_a0_io.py audit <approved-plan.json> <worker-directory>` は schema、plan、schedule、配置、phase、統計と数値状態を照合する。合否に加え外部の実行・回復監査と W/X の期待指紋を確認する。 [監督契約](HIP-5B-2-TOOL-REQUIREMENTS.md)
