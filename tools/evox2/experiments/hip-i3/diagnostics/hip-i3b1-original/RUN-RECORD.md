# B1 作業記録

- 実施時刻は 2026-11-29 20:32 頃から 20:55 頃 JST。作業時間は約23分。
- 実機 SSH は4回。規則取得1、指定 main の runbook・環境・既知の問題と作業 clone の状態確認1、保存済み stderr 行の参照2。stderr 取得の1回目は PowerShell の引用が崩れてコマンドが失敗し、次は単純な `Select-String -SimpleMatch` で取得。SSH 認証・ホスト鍵確認の失敗は0件。SCP、追加承認要求、sandbox 変更、並列エージェントは各0件。
- GitHub の main / 累積 / 製品 ref を認証不要の読み取りで確認。実装は controller の隔離 clone で実施。ベース `ce6ce3646d7da98b028447b8f42697c78f26f897` の元ファイルを別の controller 一時領域へ展開し、patch の適用可否と適用後の一致を確認した。差分12ファイル、1,164行追加、5行削除。パス別の行数は `changed-files.tsv`。既存実機 worktree とビルドへの編集、実機ソース転送、ref 変更、commit、push は実施0件。
- オフラインの Python 判定テスト20件とソース静的検査3件が合格。CLI の追加スモークは生成済み参照 JSON と合成 JSONL を使用し、1,239 件の対応記録を出力した。固定 ZIP と4本の照合、パッチの再適用および一致は `input-verification.txt`。run の閾値を承認していない。
- configure、C++ ビルド、GPU 実行や割当試験、モデル本体の読み取り・ロードは実施0件。DLL の実 ABI・export・HIP symbol/LUID・DXGI/Budget・stop の到達時間・cleanup/grace と GPU/OS 回復は未検証。静的テストは C++ 実行結果を含まない。判定は引き続き **実モデルロード HOLD**。

再現時は patch を固定基準の独立領域に適用した上で、成果物ディレクトリから以下を実行する。すべてオフラインで、Python 3.9 以降の標準ライブラリのみ。

```bash
PYTHONDONTWRITEBYTECODE=1 HIP_I3B1_SOURCE=/path/to/patched/source python3 -m unittest discover -s tests -v
python3 make_reference.py /tmp/fast-reference-reproduced.json
cmp reference/fast-reference.json /tmp/fast-reference-reproduced.json
sha256sum -c SHA256SUMS
```

実行環境で `audit.py` を使う手順と後続の権限境界は [B2-HANDOFF.md](B2-HANDOFF.md) と [APPROVAL.md](APPROVAL.md) に記載。
