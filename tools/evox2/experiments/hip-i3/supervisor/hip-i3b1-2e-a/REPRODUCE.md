# ローカル再現

1. `INPUT-SHA256SUMS` に従いコピー後の外部SHAと各ZIP内manifestを照合する。D-A ZIPの `REPRODUCE.md` でD-Aの監督treeとevidenceを組む。D-Bの限定実機runは、その **D-A tree** の `audit_hip_i3_c3.py` に `raw`、`approval.json`、`remote-manifest.json`、同approvalのSHAを渡して再生する。本候補のステージpinを旧runに適用しない。
2. D-A treeを別ディレクトリへコピーし、固定R2 ZIPの `b1-2/audit.py` をコピー先の `model_load_audit.py` として置く。`B1-2D-A-to-B1-2E-A-supervisor.patch` を適用する。同梱 `candidate-overlay/` を同じパスへ重ねても一致する。 `fast-reference.json` を候補tree直下に置く。`tests/test_hip_i3_b12ea.py` を候補treeへ追加。候補treeの兄弟 `evidence/` にD-A試験fixtureに加えてD-Bの `raw/supervisor.jsonl` を `b12db-supervisor.jsonl` として置く。
3. R2診断audit treeにB1-1の `make_reference.py`、`tests/test_hip_i3b1.py`、`reference/` を組み、候補 `model_load_audit.py` を診断audit treeの `audit.py` として検証する。固定base＋R2 patchのtreeに `B1-2-R2-to-B1-2E-A-driver.patch` を適用すると候補driverになる。固定baseとの差分を保全し、R2自体は変更しない。
4. 候補tree内で `PYTHONPATH=<診断audit tree>:<診断audit tree>/tests python3 -B -m unittest discover -v`。診断audit treeでは `HIP_I3B1_SOURCE=<patch適用済みsource> python3 -B -m unittest discover -s tests -v`。Windows専用はLinuxでSKIP。モデルとGPUを使わない。
5. `python3 -I -B run_hip_i3_load.py model` と `python3 -I -B hip_i3_supervisor.py --mode model` の終了3を確認。Windows wrapperも `model` の場合は他の初期化より先にexit 3。 `MODEL-CAPSULE-TEMPLATE.json` は意図的に未完成・未承認で、起動に使用できない。

C3 replayの本番対象は独立収集したWindows原証跡。今回の追加の正常ケースは固定参照を使った合成 driver JSONL と D-B ledger を素材にしたモデル専用の負例を含む。Windows native ABI、PS 5.1構文、候補driver build、新boot pin、PID取得速度、負荷時の物理増分は次工程。
