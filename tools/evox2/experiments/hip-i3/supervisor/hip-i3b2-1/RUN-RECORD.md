# HIP-I3-B2-1 作業記録 2026-11-29 JST

22:12頃から22:23頃まで、約11分。実機SSH/SCP、追加承認要求、転送、並列エージェントは各0回。今回の実行と計測はcontrollerのオフライン検証に限った。実機・GitHubの変更操作は0回。固定main・w68・既存ビルドの照会は前回記録を使用。B1-1の固定ZIPと収録対象を再照合した。実機用の承認記録は作成していない。

修正前B2 ZIPは元のパスに加え `HIP-I3B2-REVIEW-20261129-original.zip`、マニフェストは `SHA256SUMS.B2-original` に同一バイトで保全した。

# 作業記録 2026-11-29 JST

- 21:34頃から21:57頃まで、約23分。SSH 4回、SCP 0回、追加承認要求 0回、並列エージェント 0回。SSH/SCP の失敗 0回。SSH は固定文書、ソース・ref・worktree の読み取りと既存マニフェストのハッシュ照合。
- controller ローカルの失敗は3回。初回 PowerShell 起動は既定キャッシュへの書込み制限で失敗し、既存 pwsh に一時領域の XDG キャッシュを指定して構文検査を完了。ローカル clone の固定 main object 検索は object 不在で、実機から読んだ固定コミットに切り替え。初回 Python suite は7エラーで、CPython 終了時の daemon 入力を修正。以後の完走でエラーなし。
- GitHub main の照会値は開始側、終了側とも `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`。対象 clone と w68 の status に出力なし。w68 は detached の `ce6ce3646d7da98b028447b8f42697c78f26f897`。既存 h3n/h3t の以下のマニフェストを I1/I2 handoff と照合した。全 build tree の再ハッシュは今回の範囲外。
  - `build-h3n/bin/Release/evox2-build.json` の SHA-256 `259ec11f5b4be34218b6737a2b14f7a71dd2f83f5d04d66f79e42cda88478824`
  - `build-h3t/bin/Release/evox2-build.json` の SHA-256 `76b71bee23c3a806ae51bd61a86460aecc5a2d1d009b4163bebaa30d7c3eac59`
- 作業成果物は controller の `review/hip-i3b2/` に作成した。実機への転送、監督/pre-audit の実機起動、モデル本体の読取り・ロード、GPU allocation、configure/build、推論/ベンチマーク、実機障害注入、backend test、ref 更新、GitHub push、認証/権限/sandbox の変更はいずれも0回。
- B1-1 の ZIP と21ファイルおよび SHA256SUMS を照合し、固定成果物を保持した。実行用承認ファイルは作成せず、試験用の合成値は一時 fixture 内だけで使用した。
