# HIP-5 PP 準備と非GPU適格化

[累積記録](../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-PP-PREPARATION-20261206.md) · [原本対応表](SOURCE-MANIFEST.tsv) · [公開版 SHA-256](SHA256SUMS)

| 成果物 | 用途 |
|---|---|
| [static-pp](static-pp/HIP-5A-REPORT.md) | HIP-5A の静的分析、コスト算出器・CSV、参照ソース |
| [pp-a0-offline](pp-a0-offline/HIP-5B-1-REPORT.md) | HIP-5B-1 のオフライン実装、fixture、CPU テスト、未実行 Windows 手順 |
| [history/2a](history/2a/README.md) | 初期実装の HOLD 履歴、回復誤 PASS の再現用ソース |
| [supervisor-r1](supervisor-r1/HIP-5B-2A-R1-REPORT.md) | **現行採用候補 R1**。監督ソース、差分、合成回帰、無害な子の試験 |
| [windows-qualification](windows-qualification/HIP-5B-2B-REPORT.md) | 非GPU適格化、項目別判定、RAM 再解析と live 接続要件 |
| [live-adapter](live-adapter/HIP-5B-3A-R1-REPORT.md) | **HIP-5B-3A / 3A-R1**：live 観測接続、run-root 排他ロック、mutex 同期とオフライン試験 |
| [windows-live-build](windows-live-build/HIP-5B-3B-R9-REPORT.md) | **HIP-5B-3B〜R9**：Windows live 適格化経緯、Opus R3 独立調査、R9 独立 EXE ビルド・静的検査（EXE 本体は非同梱） |
| [r10-qualification](r10-qualification/README.md) | **HIP-5B-3B-R10A〜R11D-2-R2F-B-R1・HIP-5C-1**：R3A/R3B（案 A PASS）、R4（HOLD）＋設計調査 4 件、R11A〜R11C（後継 EXE `162,304 B`）、R11D-1-R1（実 SSH 切断 PASS）、R11D-2-R2A〜R2E（案 B・R2E 初 GPU 演算 exit 0/HOLD）、**R2F-A〜R2F-B-R1（既知 WER 限定分類・`small-2-valid` 正式適格化 PASS）**、**HIP-5C-1（`balanced512-fixed` 初回正式 PP 計測 PASS: steady 欄 `46.5488 ms`）** |
| [pp-optimization-2a](pp-optimization-2a/REPORT.md) | **HIP-5C-2A**：FAST HIP PP 高速化候補のオフライン静的調査（PASS、コード経路比較・候補整理・次工程 `HIP-5C-2B` 計測計画） |
| [fast-mmq-proto-2c](fast-mmq-proto-2c/README.md) | **HIP-5C-2C-A〜B-5**：FAST MMQ 限定試作（設計・Opus/Neon レビュー・Linux 実装・Windows ビルド・GPU 数値検証 7/7・独立 3 対 steady 120 点 **`7.1024×`** PASS） |
| [fast-mmq-product-2c-c](fast-mmq-product-2c-c/README.md) | **HIP-5C-2C-C-1〜C-4-R7**：FAST PP MMQ 限定製品統合（`c161aacf5`）・Windows ビルド・HOLD 累積・在席 32k 実モデル探索（PP `268.68 → 508.33 tok/s`, **`1.892×`**） |
| [fast-mmq-d5-20261215](fast-mmq-d5-20261215/README.md) | **HIP-5C-2C-D5A〜D5B-2B-R1**：独立レビュー（`F-A01` 特定）・限定修正（`b77fb184`）・`w72` (`b12708`) ビルド・GPU 数値回帰 6/6 PASS・32k PP 非退行 PASS（`0.999526`） |
| [uma64-save-20261222](uma64-save-20261222/README.md) | **HIP-5C-UMA64-SAVE**：2026-12-21 UMA64 有人計測（B08 Original `mmap`・B04/B05 UMA64 vs UMA96 比較）、残留 PowerShell 事例、`M-19` 追加・次工程引継 |

## 参照 SHA と適用関係

- 文書・ツール基準 main — `6e0c36e2d1f9b551c07e2005adf85cdb970702c0`。
- HIP-2/3 累積実装 — `ce6ce3646d7da98b028447b8f42697c78f26f897`。PP-A0 はこの版の通常 h3n を参照する独立 EXE。h3n の相対インベントリ 11 DLL / 250 data、固定 include、独立 HIP2A decoder の参照は [HIP-5B-1 の来歴](pp-a0-offline/SOURCE-MANIFEST.tsv) に記録。
- 固定製品 — `a650d641ee99198543697e1e3913c593059721f7`。HIP-5 の成果物は製品・共通ツールに未統合。
- [PP-A0-AUDIT.patch](supervisor-r1/PP-A0-AUDIT.patch) は HIP-5B-1 の `pp-a0/pp_a0_io.py` に適用する。初期 2A と R1 は同じ修正を使用済み。監督側の `pp-a0/pp_a0_io.py` は適用済みコピー。
- [R1.patch](supervisor-r1/R1.patch) は初期 2A の `run_pp.py`、`supervisor.py` と関連文書 3 件に適用し、`test_recovery_r1.py` を追加する。R1 の成果物は適用済み。監督を別のステージに用意するときは R1 をコピーし、元 ZIP と同じ配置になるよう HIP-5B-1 の `pp-a0/fixtures.json` と `pp-a0/h3n-expected-runtime.tsv` をステージの `pp-a0/` に追加する。
- HIP-5B-2B は R1 を変更せず Windows 非GPU適格化に使用した。 [ステージの来歴](windows-qualification/SOURCE-MANIFEST.tsv)

## オフライン再現

このディレクトリで `sha256sum -c SHA256SUMS` を実行する。下記の出力は専用の一時フォルダに作成する。Python 3 と C++17 対応の g++ が必要。

```bash
set -euo pipefail
root=$PWD
out=$(mktemp -d)

python3 -B static-pp/hip5a_cost.py --output "$out/HIP-5A-COST.csv"
cmp static-pp/HIP-5A-COST.csv "$out/HIP-5A-COST.csv"

curl -fsSL https://raw.githubusercontent.com/ariera-j/llama.cpp-evox2-windows/ce6ce3646d7da98b028447b8f42697c78f26f897/tools/evox2/hip2a/fixtures.py -o "$out/fixtures.py"
printf '%s  %s\n' 2d9ff8e25e132f903504fcc5240af5415393bac3963e0a531d4fd82c3751ac45 "$out/fixtures.py" | sha256sum -c -

cd "$root/pp-a0-offline"
flags=(-std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off)
g++ "${flags[@]}" pp-a0/{fixture,main}.cpp -o "$out/pp-a0-cpu"
g++ "${flags[@]}" pp-a0/{fixture,report,test_cpu}.cpp -o "$out/pp-a0-test"
python3 -B pp-a0/test_offline.py "$out/pp-a0-cpu" "$out/pp-a0-test" "$out/fixtures.py" "$out/fixture-summary.csv"
cmp results/fixture-summary.csv "$out/fixture-summary.csv"
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -ffp-contract=off \
    pp-a0/{fixture,report,test_cpu}.cpp -o "$out/pp-a0-sanitized"
"$out/pp-a0-sanitized"

cp -R "$root/pp-a0-offline/pp-a0" "$out/pp-a0"
(cd "$out" && git apply "$root/supervisor-r1/PP-A0-AUDIT.patch")
cmp "$out/pp-a0/pp_a0_io.py" "$root/supervisor-r1/pp-a0/pp_a0_io.py"
python3 -B "$out/pp-a0/test_offline.py" "$out/pp-a0-cpu" "$out/pp-a0-test" "$out/fixtures.py" "$out/fixture-audited.csv"

cp -R "$root/supervisor-r1" "$out/r1"
cp "$root/pp-a0-offline/pp-a0/"{fixtures.json,h3n-expected-runtime.tsv} "$out/r1/pp-a0/"
cd "$out/r1"
python3 -B test_supervisor.py "$out/pp-a0-cpu" "$out/pp-a0-test" "$out/supervisor.csv"
python3 -B test_recovery_r1.py "$out/recovery-r1.csv"
cmp "$root/supervisor-r1/results/recovery-r1.csv" "$out/recovery-r1.csv"
python3 -B qualify_driver.py "$out/qualification"

PYTHONPATH="$out/r1" python3 -B "$root/windows-qualification/helpers/qualify_windows.py" gate
cd "$root/windows-qualification"
python3 -B helpers/analyze_ram.py results/ram-replay.txt > "$out/comparison.json"
cmp results/b4-comparison.json "$out/comparison.json"
```

`test_supervisor.py` の過去イベント原 XML 依存の 1 件は SKIP。 `qualify_driver.py` は無害な CPU 子を使い、正常 run の PASS と pipe EOF run の期待 HOLD を検査する。RAM 再解析は保存済み Windows 入力から比較結果を生成する。Windows PS5.1 parser、native API、Windows プロセスとイベントの再実行は Windows 環境を要する。

## HIP-5B-SAVE での再検証

| 検査 | 結果 |
|---|---|
| HIP-5A | コスト CSV の再生成がバイト一致 |
| HIP-5B-1 | g++ 15.2.0 / Python 3.14.4 で CPU、4,096 decoder 組合せ、17 設定・292 スケジュール、ASan/UBSan が PASS。fixture CSV はバイト一致 |
| PP-A0 audit | パッチ適用結果が R1 の同梱ファイルとバイト一致。オフライン回帰 PASS、fixture CSV 一致 |
| 初期 2A / R1 | 初期の誤 PASS 3 件を再現。R1 は追加 22 PASS、既存 54 PASS / 0 FAIL / 1 SKIP。正常子 PASS、pipe EOF の期待 HOLD と解放を Linux で確認 |
| Windows 補助試験・RAM | Linux で補助 gate 12 PASS。非公開の元 RAM 比較入力と公開リプレイ入力をそれぞれ再解析し、対応する保存結果とバイト一致 |
| Windows 専用試験 | SKIP。PS5.1、Windows native API、Windows のイベントとプロセスを要する。元工程の公式 14 PASS / 0 FAIL / 1 HOLD / 5 SKIP を維持 |

## Windows で残る検証

[PP-A0 の Windows ビルドと限定パイロット手順](pp-a0-offline/WINDOWS-HANDOFF.md) は未実行。Windows で済んだ試験は [項目別判定](windows-qualification/WINDOWS-QUALIFICATION-RESULTS.tsv) の範囲。cold presence は 327–347 ms で 250 ms 周期に未達（HOLD）。実効 DLL、GPU 観測の live 接続、GPU 割当、PP-A0 の Windows ビルド、実メモリ量・数値・性能は未確認。 [HIP-5B-3A 接続要件](windows-qualification/HIP-5B-3-REQUIREMENTS.md)

## 原本と公開版

原 ZIP 5 件は既存の共有引き渡し保管先 `/srv/evox2-handover/` に保全する。元の Windows 原証跡 42 件は HIP-5B-2B の ZIP 内 `results/windows/` にあり、内部 `EVIDENCE-SHA256SUMS` で照合できる。原 ZIP 5 件、内部 SHA256SUMS 収録 236 件（8 / 24 / 43 / 47 / 114）、Windows 内部 42 件を照合した。各ファイルの原本ハッシュ・公開ハッシュ・掲載判断は [原本対応表](SOURCE-MANIFEST.tsv) に記録。

公開版は Windows 原証跡、XML・WER 本文、接続 helper、実機固有の転送・preflight ログ、process capsule と実行ロックを除外した。合成試験の一時パスと報告中の実機固有識別子を伏せ、RAM については絶対時刻を外し、時刻差とメモリ値が再計算できる入力を公開した。h3n インベントリは相対パス・サイズ・ハッシュの参照用。実機固有の adapter binding と環境値は保全先で確認する。
