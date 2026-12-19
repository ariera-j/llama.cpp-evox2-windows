# HIP-5C-2C-D5CD 保存索引

- [D5C 確定](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-D5C-FINAL-20261219.md) と [D5D 調査・結果](../../../../../docs/evox2/ROCMFP4-FAST-PLE16-HIP-5C-2C-D5D-20261219.md)。
- [JSON](runs-summary.json) は 19 run の結果、CLI 抜粋、実引数・環境、イベントカーソル、監視・回復、計算を保持。[CSV](runs-summary.csv) は同じ run ID の表。included は運用者の採用と今回の探索比較の集計対象を示す。12/19 p2 OFF は RAM AboveTolerance を保持。
- [ZIP 一覧と SHA-256](input-archives.json) は `/srv/evox2-handover` にある 15 アーカイブのサイズ・ハッシュ・内部ファイル名。個々の run の result、CLI stdout/stderr、監視 CSV/JSON、preflight/conditions は元 ZIP に保持。12/18 の 8 run は `C:\llama-build\_logs\codex\d5c3b-raw-logs-20261218` の読み取り用コピーで、[当時の 144 SHA-256](d5c-20261218-raw-sha256.txt) と再照合済み。実機の元プロファイルへの権限変更は不要。公開対象は集計と必要な行、元ファイルへの照合値。
- [候補 runtime](evox2-build.json)、[実行定義](launcher/ATTENDED-RUNS.json)、[固定モデル・入力](launcher/RUNTIME-MODEL-MANIFEST.json)、[当時の有人手順](ATTENDED-MANUAL.md)。手順書と PowerShell は実行時点の記録。保存タスクでは起動していない。
- [GGUF 再現スクリプト](prepare_qsa_gguf.py) は D5D-B 当時のパス・ヘッダハッシュを前提とする。新規出力のみ作成し、既存派生を保持。原本と派生の検証は [GGUF 照合結果](gguf-verification.json) を参照。モデル本体とバイナリは共有元に保持する。
- w73 は `experiment/d5d-b-20261219`、commit `08153a684da59ff3087802477802f380ccd7ec7f`。これは実行時ソース。 [次回引継ぎ](HANDOVER-NEXT.md)

オフライン再集計は、一覧の SHA-256 に一致する ZIP を作業領域にコピー・展開し、12/18 の読み取り用コピーを同じ入力ルートに用意して実行する。元のアーカイブに含まれる `result.json` と `slot print_timing` を照合する。

```text
python3 summarize_runs.py /path/to/verified-inputs /path/to/output
```

12/19 のイベント／転送の個別原本、`d5c3b-64k-p2-off-001` は今回の入力にない。WER 39件の内容と照合は運用者報告であり、[保存した報告と未確認項目](operator-observations.json) を参照。
