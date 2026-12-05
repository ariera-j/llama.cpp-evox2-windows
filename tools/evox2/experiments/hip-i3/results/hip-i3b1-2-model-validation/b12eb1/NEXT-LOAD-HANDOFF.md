# NEXT-LOAD-HANDOFF（次工程：実モデルロード実行および性能計測への引き継ぎ）

## 1. 次工程（B1-2E-B2：運用者承認後、同一セッションで即実行可能）

1. 運用者から `review_ref`・`operator_ref` および `approved: true`, `operator_present: true` の明示承認を受領する。
2. `MODEL-CAPSULE-CANDIDATE.json` に新規 32 桁小文字 hex `run_id`・期限 `expires_utc`・承認フィールドを設定して `approved-<run_id>.json` を確定し、SHA-256 を算出する。
3. `scp` で `C:\llama-build\automation\hip-i3c3-b12ea\approvals\<run_id>.json` へ同一バイト配置する（予定手動承認 #1）。
4. ローカル controller（明示鍵 `-i <OPERATOR_SSH_KEY_PATH>` 適用済み `work/b1-2e-b1-local/hip-i3c3/run_hip_i3_load.py`）で 1 回限り実行する（予定手動承認 #2）：
   ```bash
   python3 -I -B work/b1-2e-b1-local/hip-i3c3/run_hip_i3_load.py model-experiment \
     --approval <ABS_APPROVED_JSON> --approval-sha <SHA256> --out-root <ABS_LOCAL_OUT>
   ```
5. 終了コード / manifest 受領後、同一 RunId の原ログを回収・独立 replay する（予定手動承認 #3）：
   ```bash
   python3 -I -B work/b1-2e-b1-local/hip-i3c3/run_hip_i3_load.py recover \
     --approval <ABS_APPROVED_JSON> --approval-sha <SHA256> --out-root <ABS_LOCAL_OUT>
   ```
   - 合格目標: `LIVE_MODEL_LOAD_EXPERIMENT_PASS` + `PLACEMENT_PASS`（1,239 tensor / FAST 50 + FP3 16 確認）。
6. 結果をアーカイブ化して `/srv/evox2-handover/` へ公開する（予定手動承認 #4）。

## 2. load-only 後の短い推論・32k/64k 性能計測の残余条件

- **短い推論（1 件、別承認）**: `Measure-LlamaCli.ps1` または `Measure-LlamaBench.ps1` を使用し、固定製品推論 CLI/bench バイナリ（診断 driver は使用しない）、`ctx=2048`・生成最大 32・KV F16・MTP OFF・ROCm0/UMA96/P-MODE Performance で 1 件実行（`-DryRun` 事前照合、非 CIM 監視整合確認）。
- **32k / 64k 計測（別承認）**: 短い推論の正常終了・回復後、`Invoke-BenchmarkMatrix.ps1 -PlanOnly` で固定し、32k（F16 KV 推定 960 MiB）・64k（1,920 MiB）を単発順次実行（model-load / context / 初回 eval / PP / TG を分離採取、cold/warm キャッシュ条件を明記）。
- **製品統合前の別工程**: `LLAMA_EVOX2_LOAD_DIAG=OFF` の実ビルド比較。
