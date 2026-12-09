# R11D-1-R1 再開

1. ZIP の外側 SHA-256、CRC、SHA256SUMS を検証する。固定 main／tree と固定 EXE は REPORT.md を参照する。R11D-1 基準 ZIP と legacy fixture を履歴として保全する。
2. 最終候補は candidate-source/。隔離 CPU overlay は qualification/ の launcher、adapter、worker と承認済み capsule／config から構成する。配置済みの Windows stage は `C:\llama-build\automation\d53r11d1r1`。照合表は evidence/windows-final-verified-hashes.json。
3. 終端判定は Windows の同じ run-root で `run_pp.py recover <root> <run-id>` を実行する。正常単発は正式 PASS、切断 run は正式 HOLD。確定証跡のファイル identity は Windows 元ボリュームの値。レビュー ZIP は SHA の照合に用いる。未完の証跡、元 run、旧 HOLD、両 lock を保全する。将来の許可された試験には新しい隔離ルートを使用する。
4. オフライン境界試験はレビュー展開先から `python3 -B tests/test_r11c_r1_terminal_and_lease.py` と `python3 -B tests/test_terminal_publication.py`。旧競合は R11D-1 ZIP の原候補と組み合わせた `tests/test_commit_interval.py` で比較する。
5. R11D-2 は別工程。現 boot・固定 EXE・未処置イベント・画面・P-MODE・idle PDH・実効 DLL pin を確認し、実機 GPU 工程の個別承認を受ける。small-2-valid と HIP-5C はさらに個別の開始判定を受ける。
