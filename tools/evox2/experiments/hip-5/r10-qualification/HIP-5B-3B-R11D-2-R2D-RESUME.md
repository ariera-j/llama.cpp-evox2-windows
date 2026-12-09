# 再開手順

R2Dの限定修正はオフライン回帰とWindowsの正式pin＋native RAM無演算試験でPASS。正式small-2-validはGPU probe応答のCreation FILETIME型検査でHOLDした。R2D候補を基準とし、 `REPORT.md` と `evidence/probe-filetime-reproduction.json` を参照する。

1. R2Dの正式HOLD root `C:\llama-build\automation\d53r11d2r2d\small-2-valid`、両lock、R2Cとそれ以前のHOLD、固定EXE・runtime・C++を保全する。
2. 取得済みの正式GPU probe応答と所有handleを使い、producerが出すJSON整数と正式connectorのFILETIME契約を照合する。桁精度、PID一致、所有handleの同一性検査を保つ。停止時にP-MODE sampleが処理中の場合の終了監査未成立も別途確認する。
3. 修正後に必要なオフライン・無演算検証を行い、固定入力・現boot・イベント・画面と開始条件を確認する。正式単発には新規root・capsule・configと別の運用者承認を使う。
4. 正式検証で全51,200点、内部DLL census、実効閉包、回復3点、終了監査、terminal-confirmation、両lock、recoverと残留を確認する。
5. HIP-5C-1はsmall-2-valid総合PASS後に `reference/HIP-5C-1-PREPARATION.md` を使って開始条件を確認する。性能計測は別承認。
