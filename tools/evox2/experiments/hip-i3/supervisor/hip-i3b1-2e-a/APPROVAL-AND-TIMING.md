# 承認と時間記録

2026-12-05 JST。ThinkPad `hip-i3-b12ea-20261205` の隔離作業。controller AGENTS とGitHub固定 `93bab31cbd31f6338a5c9cbf1b90cad11776b557` の保存済み AGENTS、AGENT-RULES、RUNBOOK、BENCHMARK-RULESを確認。D-Aで照合した固定base・製品・C3-E保存commitを維持。固定文書更新と実験の基準は別。EVO-X2接続・実機ビルド・配置・GPU割当・モデル読取り・推論・GitHub書き込みは各0回。共有公開のみ通常sandbox承認を使用。

| 項目 | 結果 |
|---|---|
| 新規固定入力 | D-B 91,003 B、外部SHA一致・内部45/45。D-A 117,565 B・内部34/34。D-A指定の6 ZIPはworkspace copyの外部および内部を再照合。 |
| D-B独立再生 | `LIVE_LIMITED_GPU_PASS`、PID verified、heartbeat 21、ADLX 34 / events 41 / RAM 61 / host 10 / PID 2。回復3系統のcoverage/final/sustainedは全true。368→596→368 MB、LOCAL 225,382,400 B、NON_LOCAL 0、OS空き物理 −22.35 MiB、commit slack −249.55 MiBはD-B原証跡。原run手動承認7、自動修正0、再試行0。 |
| 候補オフライン | 95 PASS / Windows専用1 SKIP（追加8 PASS）、約33秒。診断audit 45 PASS、約7秒。二つの既定 `model` 入口は終了3。C++/監督diffは対応基準に `git apply --check`。配置の正常ケースは合成1,239件。 |
| 実機の次回承認 | 段階1は読み取りpreflightと隔離ビルド・配置。段階2は在宅確認と書面承認後のload-only1回、同一RunIdの回収/replay。段階3短い推論、段階4標準性能計測は各別承認。既存の運用承認を束ねる場合も段階のexit・停止・ログを省かない。 |
| 実機時間の候補 | R2参照ビルド128秒は過去値。今回はdriver targetのみ依頼するが依存構築時間はWindowsで未測定。モデルの全SHA読取りは900秒のtransport枠内で行う。child wall 180秒、ADLX 220秒、RAM監視上限230秒。回収SCPは既存180秒。R4・ビルド・回収を並列実行してメモリを競合させない。 |

成果物公開後に独立レビューを待つ。
