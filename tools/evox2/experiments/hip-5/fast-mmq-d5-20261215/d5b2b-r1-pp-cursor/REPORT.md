# HIP-5C-2C-D5B-2B-R1

`Invoke-PP.ps1` の末尾にオプション引数 `[long]$SystemBefore` と `[long]$ApplicationBefore` を追加し、内部の `Invoke-D5B.ps1 -Action Preflight` に渡す。既定値は従来の 76073 / 50772。運用者確認済みの 76074 / 50776 は手動コマンドで明示する。最新 RecordId の自動採用は行わない。差分は `Invoke-PP.patch` の引数宣言と Preflight 呼出しのみ。

| 実機配置先 | SHA-256 |
| --- | --- |
| `C:\llama-build\automation\d5b2a\Invoke-PP.ps1` | `e3de84f292f561d3bff10bd5cdeeed373b3749529f9cdc522664f07eb1c8ee3c` |
| `C:\llama-build\automation\d5b2a\Invoke-PP.before-D5B-2B-R1.ps1` | `faa08a023f9b1e31e377d838de9d290f4331cec3603fbc4e305a61f1fec6b2d1` |

配置前後に参照した `Invoke-D5B.ps1` の SHA-256 は `66992d7959296823d908e72320edf0d2abb652bb66636c568302537a1b9ef55d`。Windows PowerShell 5.1.26100.10248 のパーサーで新旧ともエラー 0、UTF-8 BOM は `EF BB BF`。Old / Fixed と既定値 / 明示値の4通りでテスト用の子 PowerShell が受信した引数を照合し、終了コード 42 で既存の Preflight HOLD に入ることを確認した。検証では既存のファイル照合にテスト値を返し、実 Preflight、GPU 起動、モデル推論、Windows ビルド、GitHub push は実施対象外とした。SSH セッション既定のスクリプト制限により、検証プロセスに限って `-ExecutionPolicy RemoteSigned` を指定した。

D5B-2A の成果物 `runs\*\f1-official-audit.json` を確認した。base、tiny、tail-002、compact、heavy、outlier は数値・安全監査とも PASS。運用者報告で Windows 更新関連の HOLD となった tail-001 は数値 PASS・安全 HOLD。tail-002 と数値項目が一致し、出力ハッシュは両方 `f926fa3e1632245e`。追加 DLL の承認記録は運用者が別途作成する。

## 運用者の手動コマンド

追加 DLL の承認を記録し、`PP.md` および `MANUAL.md` の事前確認を各試行で実施する。同一 boot / LUID であることを確認してから、対話型の Windows PowerShell 5.1 で計測コマンドを1行ずつ実行する。HOLD 時は後続を止める。

```powershell
Set-Location C:\llama-build\automation\d5b2a
powershell.exe -NoProfile -File .\Invoke-PP.ps1 -Variant Old -NumericAndSafetyApproved -SystemBefore 76074 -ApplicationBefore 50776
powershell.exe -NoProfile -File .\Invoke-PP.ps1 -Variant Fixed -NumericAndSafetyApproved -SystemBefore 76074 -ApplicationBefore 50776
```

## 後続改善

`Invoke-D5B.ps1` の `Invoke-PreEventAudit` は、`SaveDir` が空の場合、HOLD メッセージが参照する一時監査 JSON と生イベント JSON を `finally` で削除する。HOLD 時に監査証跡を保持し、実在するパスを表示する修正を後続項目とする。

参照した GitHub `main` の SHA は `f271c8bae3d876bd3d9682f4924a06b6e736e50f`。差分、検証ログ、この報告の実機保全先は `C:\llama-build\automation\d5b2b-r1-pp-stage-5fa4`。
