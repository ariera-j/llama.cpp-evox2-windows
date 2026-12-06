# HIP-5B-1 作業記録

実行は ThinkPad の controller / 隔離ディレクトリ。GCC 15.2.0、Python 3.14.4。EVO-X2 関連コマンドの起動回数は 0。GitHub 書き込みは 0。実装・検証の手動承認要求は 0。共有 ZIP の公開に限り workspace 外へのコピー承認を 1 回要求する。公開成否は ZIP 外の最終報告に記録する。

## 実行したコマンド

| 作業 | 実行コマンドと結果 |
|---|---|
| controller / 入力の探索 | `ls`、`rg --files`、`rg -n`、`cat`、`sed`、`head`、`tail`、`stat`、`git remote -v`。controller に有効な Git checkout がないため `git remote -v` は exit 128。公開 ref の直接照合へ切り替え |
| 公開 GitHub | `git -c credential.helper= ls-remote https://github.com/ariera-j/llama.cpp-evox2-windows.git refs/heads/main refs/heads/codex/b12651-rocmfp4-hip3a-20261129 refs/heads/codex/vulkan-manifest-cpu-variants-20261124`。3指定 SHA 一致。Web tool の API/raw 直接表示は Internal Error。 `curl -fsSL --max-time 20` を使い固定 SHA の raw と GitHub API の recursive tree を取得。 `cmp` と Python の Git blob SHA-1 / SHA-256 で確認 |
| HIP-5A 取得 | `cp /srv/evox2-handover/HIP-5A-STATIC-PP-REVIEW-20261206.zip input/`、`sha256sum`、`unzip -l`、`unzip -q … -d input/hip5a`。manifest 自身を照合後、双方で `sha256sum -c SHA256SUMS` |
| 参照ソース探索 | 既存 HIP-5A snapshot の `rg` で HIP2A Python decoder と `getrows.cuh` が未収録と判明。固定 SHA を指定した raw HTTPS で取得。TG-A0、direct-dot、launchers、HIP-I3 監督候補、固定 GGML ヘッダ・backend と BLAS fallback を確認 |
| 実装と手元の反復 | 新規隔離先の `mkdir`、`cat`、Python 標準ライブラリでソースと出力を作成。CPU-only g++ ビルドと `pp-a0-cpu plan` の小規模/hot8 確認を反復。最初の JSON 結果監査は手製レコードで試験し、その後、共有 report writer を CPU テストから直接呼んで再試験 |
| h3n ABI 静的照合 | SHA-256 確認済みの HIP-4B-2 の `dumpbin` 保存ログから GGML API 名と import/exports を照合。UTF-8 固定の初回読み取りが UTF-16 BOM で失敗し、BOM 判定を追加して成功 |
| 記録・封印 | Python 標準ライブラリで source manifest、ZIP と archive 内容の照合、`sha256sum -c SHA256SUMS`、`unzip -t`。新規 ZIP のパスと SHA-256 は最終報告 |

限定した公開読み取りの再試行は、API/raw の表示エラー後の HTTPS 取得と、証跡保存の ref 再照合。sandbox/認証/PATH の永続変更は 0。Windows の PowerShell ファイル新設は 0。GPU・Windows 側の再試行は 0。

## CPU の再現コマンド

次のコマンドはレビューのルートから実行する。HIP2A oracle は `SOURCE-MANIFEST.tsv` の ce6 固定 URL・SHA-256 を照合済みのパスを渡す。CPU コンパイルには GGML、HIP、Windows SDK を使用しない。以下の `results-local` は再実行用の新規フォルダ。

```bash
mkdir results-local
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
    pp-a0/fixture.cpp pp-a0/main.cpp -o results-local/pp-a0-cpu
g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off \
    pp-a0/fixture.cpp pp-a0/report.cpp pp-a0/test_cpu.cpp -o results-local/pp-a0-test
results-local/pp-a0-test
python3 -B -u pp-a0/test_offline.py results-local/pp-a0-cpu results-local/pp-a0-test \
    /absolute/path/to/pinned/hip2a/fixtures.py results-local/fixture-summary.csv
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -ffp-contract=off \
    pp-a0/fixture.cpp pp-a0/report.cpp pp-a0/test_cpu.cpp -o results-local/pp-a0-sanitized
results-local/pp-a0-sanitized
python3 -B pp-a0/pp_a0_io.py plan results-local/pp-a0-cpu pp-a0/fixtures.json small-2-valid \
    > results-local/approved-plan.json
sha256sum -c SHA256SUMS
```

ローカル確認では CPU EXE をレビュー外の隔離先に置き、テストログを `results/` に記録。Python の schema 正常系は CPU テスト用レコードと実 worker と共通の writer の組合せ。GPU の結果は含まない。実機未確認の項目は [未実行手順](WINDOWS-HANDOFF.md) と [監督ゲート](HIP-5B-2-TOOL-REQUIREMENTS.md) に記載。
