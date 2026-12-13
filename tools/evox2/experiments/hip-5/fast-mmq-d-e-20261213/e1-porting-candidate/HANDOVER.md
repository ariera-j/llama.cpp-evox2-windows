# Windowsビルド・累積回帰とP3判断

現時点で実機作業の承認なし。合同計測の終了と運用者判断を待つ。E-0原文 CUMULATIVE-REGRESSION-PLAN.md を同梱。判定基準は変更しない。

1. P3保留・除外時は commits.txt のP2を独立候補として選ぶ。P3専用CMake変更とその監査例外・試験であるP4も適用しない。P1/P2はそのまま保持。P3修正時はP2から別枝でP3のみを修正し、実blobを再計算。P4試験の固定P3 SHAも更新し、CMake変更時は差分審査後にのみ許可blobを差し替える。静的照合・数値・品質を再検証する。
2. 品質判断で継続可ならP4先端で検証。製品ビルド準備または保存工程でmain共通ツールとの同期を別途レビュー。固定上流とP3のGitオブジェクトを用意し、Gate 0全件再確認。承認済み短い登録worktree、完全SHA、未使用出力先、現行RUNBOOKとBUILD-INTEGRATIONの手順に従い -Worktree -SourceCommit <完全SHA> -PreflightOnly -Offline で先行確認。監査不一致時は停止。
3. Gate 1はVulkan/ROCm Release、CLI版・デバイス・manifestとROCmの対象ソース限定フラグを確認。自動backend-opと -RunBackendTest 禁止。CPU含む推論は個別承認後。Gate 2は移植DLLで正式F1とOFF/ON発火・fallback確認。必要時の23ケースは隔離検証版を使い製品にハーネスを戻さない。
4. Gate 3はPP/TG正式反復、長文、MH両系統、PPL、日本語要約、MTP OFF/ON。Gate 4はCOMMON-001、ROCM-002、Original、Gemma、Vulkan等。全GateでGate 5のメモリ、回復、イベント監査を併行。異常・未判定時は保留。全判定と運用者承認後のみ採用可能。既定OFFを維持。

実験版での報告済み結果は正式F1 PASS、Stage1 1066/1066、26,214,400要素有限、32k/128k PP約1.89/1.80倍、MH-128k 4入力は両設定56/56・回答一致、回収分で顕著なメモリ増加なし。移植版の合格実績には算入しない。MH-Hard全体と退行候補1問は未確定。同一条件のOFF同士・ON同士の反復とOFF対ONの差を記録しROCm非決定性を切り分ける。PPL、日本語要約、MTP ON、正式性能反復、移植後累積回帰も未確定。
