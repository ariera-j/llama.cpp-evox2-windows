# 再開手順

R2EのFILETIME限定修正、保存済み実応答を使った起動経路試験、Windows正式checkはPASS。正式small-2-validはworker exit 0と一連の出力を採取し、回復中のWERによりHOLD。R2Eの正式単発承認は消費済み。

1. R2E正式HOLD root `C:\llama-build\automation\d53r11d2r2e\small-2-valid` と両lock、既存HOLD、固定EXE、read-only probe、runtimeを保全する。
2. 新RecordIDのWER処置を確定する。 `evidence/wer-historical-match.json` で39件すべてのReportId、StorePath、種別、P1と前bootの原記録を照合できる。必要な原発生時刻の補完は既存の読み取り専用手順に従い、対象を限定する。既存HOLD判定は維持する。
3. 同boot・固定入力・イベント・競合・画面を再確認し、必要な承認を取得する。続く正式単発には新規capsule、config、隔離rootと別承認を使う。
4. R2Eの保存済み実worker出力はオフラインで51,200点一致、census 56 modules、runtime 11本と外部依存5本を照合済み。次の正式評価ではそのrunの正式censusとguard再照合、回復3点、両終了監査、terminal-confirmation、両lock、recover、残留を確認する。
5. HIP-5C-1はsmall-2-valid総合PASS後に開始条件を整理する。性能計測の承認は別途取得する。
