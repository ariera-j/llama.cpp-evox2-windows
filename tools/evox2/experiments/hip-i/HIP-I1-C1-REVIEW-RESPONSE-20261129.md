# HIP-I1-C-1 独立レビュー指摘対応

2026-11-29。独立レビューの CONDITIONAL GO に対し、実機 pre-audit 前の修正とオフライン回帰を実施した。対象は controller の監督ツール・mock・本記録と配布物。固定 handoff、A/B の自己レビュー、旧 ZIP とその SHA256SUMS、過去の HIP-2E-4・HIP-3D/E 成果物を保全した。

main `bfa34ee6d1a46a1ac193a09b68ea445d96132ccb`、累積 `ce6ce3646d7da98b028447b8f42697c78f26f897`、製品 `a650d641ee99198543697e1e3913c593059721f7`、実験 ref `codex/b12651-rocmfp4-hip3a-20261129`、worktree `w68`、通常版 `build-h3n` とテスト版 `build-h3t` を維持した。23ケースの実行順、許容誤差、経路判定、1 worker、60秒上限も前工程と同じ。

## High 1 実行中の資源枯渇

- 約2秒間隔の実行中サンプルに `CommitLimitGiB` を追加した。物理空きRAM **1 GiB以下**、またはコミット余裕 **1 GiB以下**で、そのサンプルと停止理由を残して既存の子プロセス停止経路に入る。起動時に保持したハンドルを使う。controllerはSSH reportと回収reportの両方に同じ閾値を適用する。サンプル0件は引き続きピーク未計測と記録する。
- D0-2A/2C、HIP検証計画、運用runbookは、枯渇や異常時に対象子だけを停止し、開始・終了に物理空き16 GiB以上、commit・WDDM Dedicated回復差4 GiB以内を確認する。資料には実行中の具体的な枯渇停止値がない。既知事例では空き1 GiB未満を20回観測し、最低3.691 MiBまで低下した。今回は小型fixture向けに、ゼロ到達より前に止める保守的な提案値として物理空きとコミット余裕を各1 GiBに設定した。コミット側の1 GiBは実測から導いた値ではなく、独立レビューで妥当性を確認する。2秒間隔の観測間に起きた短い枯渇やOS無応答時の停止成否には観測上の制約がある。 [D0-2A](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/bfa34ee6d1a46a1ac193a09b68ea445d96132ccb/docs/evox2/B12651-D0-2A-HIP-IQ4NL-GETROWS-20261126.md) · [D0-2C](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/bfa34ee6d1a46a1ac193a09b68ea445d96132ccb/docs/evox2/B12651-D0-2C-HIP-IQ4NL-GETROWS-20261127.md) · [HIP検証計画](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/bfa34ee6d1a46a1ac193a09b68ea445d96132ccb/docs/evox2/B12651-ROCMFP4-HIP-VALIDATION-PLAN-20261128.md) · [既知の問題](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/bfa34ee6d1a46a1ac193a09b68ea445d96132ccb/docs/evox2/automation/KNOWN-ISSUES.md)
- pre-audit はデバイス列挙とCPU参照の前後にRAM・commit・WDDMを取得し、前後16 GiB、commit余裕あり、commit・Dedicatedの前後差各4 GiB以内を遠隔とcontrollerで確認する。ケース前後でもcommit余裕ゼロは拒否する。

## Medium 1 GPUエラー

既存のbackend error判定をstdoutとstderrに適用した。両方の出力へ `HIP error`、`ROCm failure`、`out of memory`、`GGML_ASSERT` を注入して拒否を確認した。通常のGPU列挙、数値誤差、FP3経路診断、allocation-onlyの出力も確認した。

## Medium 2 実行環境

既存の8項目の許容条件を維持した。以下は pre-audit と各ケースで採取し、値を完全照合する。監査対象の変数は既存のプロセス内ROCm 7.2整理処理の対象から外した。既存のPATH整理は維持する。

| 変数 | 累積ソース・ランタイムでの意味 | 初期実行の許容値 |
|---|---|---|
| `HIP_LAUNCH_BLOCKING` | HIPランタイムのkernel enqueue直列化。AMD資料では既定0、有効値1 | 未設定 |
| `GGML_CUDA_CUBLAS_COMPUTE_TYPE` | `getenv` で取得した文字列を比較。汎用BLASの精度を変え、FASTの支持判定も設定文字列を参照 | 未設定 |
| `GGML_CUDA_REGISTER_HOST` | `ggml_cuda_env_flag` で `atoi` が非ゼロならhost登録を有効化 | 未設定または文字列 `0` |
| `GGML_CUDA_DISABLE_FUSION` | 同じ `atoi` 判定で非ゼロならfusionを無効化 | 未設定または文字列 `0` |
| `GGML_CUDA_DEVICES` | `getenv` 後に `atoi` が正なら論理デバイス数を上書き | 未設定 |
| `AMD_SERIALIZE_COPY` | HIPランタイムでコピーを直列化。split copy条件を維持するため追加 | 未設定 |
| `GGML_BACKEND_PATH` | CLIの動的backend列挙で `getenv` が非nullなら別のbackendをロード。旧ビルド混入防止のため追加 | 未設定 |

過去のHIP-3D/E監査に保存された旧8項目はすべてnull。追加項目の当時の実値は保存記録から確定できない。初回はランタイム・ソースの既定動作を要求し、`atoi` 型の2項目に限って既定動作と同じ正規表記の `0` も許容する。監査から各ケースまでの null/0 の変化も拒否する。変数の値を実機で書き換える工程はない。 [累積SHAのGPU実装](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-cuda/ggml-cuda.cu) · [backend読込み](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/ce6ce3646d7da98b028447b8f42697c78f26f897/ggml/src/ggml-backend-reg.cpp#L594) · [AMD HIP環境変数](https://rocm.docs.amd.com/projects/HIP/en/docs-10.0.0/reference/env_variables.html#debug-variables)

## Low 1/2 個別PASSと日時

- SSH reportの結果を `live_status` に保存し、個別の最終 `status` は `UNCONFIRMED` のままにする。4原ログの回収・SHA-256・内容照合、同じ判定器による再判定、PIDと開始時刻の重複確認の後に `PASS` と集計を確定する。途中異常では総合を `STOP` とし、当該ケースを `UNCONFIRMED` または `FAIL`、確定済みの部分成功を `PASS` のまま保存する。
- `StartUtc <= ProcessStartUtc <= EndUtc` を同一WindowsホストのISO 8601 UTCとして照合する。末尾 `Z` と `+00:00`、小数秒0〜7桁を受理し、100 ns単位で比較する。PIDとの組では等価なUTC表記を同一時刻として扱う。60秒判定にはStopwatchを使い、ThinkPad側の時刻やwall clock差分と照合しない。

## オフライン検証と引き継ぎ

前回16グループを維持し、8グループを追加した。追加は、実行中の枯渇・境界・正常値、pre-auditの前後回復、両ストリームのGPUエラー、環境変数の拒否・変化、UTC形式・順序、等価UTC表記でのプロセス重複、回収中の暫定status、PowerShellの環境ガード。既存グループには、回収失敗時の `UNCONFIRMED`、生成PowerShellでの枯渇停止と値変化による起動前停止を追加した。

**24/24 PASS**。正常23件・数値19件・非数値4件・原ログ92/92・再判定23/23、pre-audit-onlyのGPU起動0件を再確認した。Linux PowerShell 7.4.11で25本をパースし、ダミー子の正常終了・非ゼロ終了・タイムアウト・正常サンプリング・枯渇時停止とログ保全を確認した。実機Windows PowerShell 5.1とGPU実行は未確認。Python構文、差分空白検査、ZIP展開後のSHA-256照合とmockを確認した。

公開済みHIP-3Eの9ケースのstdout・stderrを新しい判定器に再投入し、通常診断は9/9通過した。

独立レビュー・承認とUMA確認後の pre-audit-only 案。

```sh
python3 /home/agent/codex-evox2-controller/review/hip-i1/run_hip_i_suite.py \
  --pre-audit-only --uma-confirmed-gb 96 \
  --out-root /home/agent/codex-evox2-controller/review/hip-i1-runs
```

旧 `HIP-I1-REVIEW-20261129.zip` と `SHA256SUMS.HIP-I1-REVIEW-20261129` はバイト一致を確認した。新ZIPは `HIP-I1-C1-REVIEW-20261129.zip`。変更行数は監督ツール +99/−22、mock +186/−7。handoffのバイトとコード内SHA-256は前回と同じ。作業時間は約7分。実機SSH/SCP、手動承認要求、実機pre-audit・GPU演算・モデルロード・ビルド、GitHub書込み、既存実機worktree・固定成果物の変更は各0。累積回帰は未判定で、独立レビューを待つ。
