# 5. 転送対象一覧と転送前後のSHA-256照合結果

転送先: `C:\llama-build\automation\hip-i3b2\`

## 5.1 転送対象（計14ファイル）

- **通常監督用固定7ファイル**:
  `Invoke-HipI3LoadSupervisor.ps1`, `hip_i3_supervisor.py`, `hip_i3_contract.py`, `hip_i3_events.py`, `hip_i3_state.py`, `dummy_child.py`, `Get-HipI3PreAudit.ps1`
- **故障注入用固定2ファイル**:
  `Invoke-HipI3DummyFaultHarness.ps1`, `windows_dummy_fault_harness.py`
- **`WindowsNative` unittestおよびimport依存5ファイル**:
  `test_run_hip_i3_load.py`, `hip_i3_b1_interface.py`, `hip_i3_monitor.py`, `audit_hip_i3_load.py`, `run_hip_i3_load.py`

B1のC++パッチ、モデル診断driver、GGUF、ビルド成果物、未レビューファイルは転送していない。

## 5.2 転送前後のSHA-256照合表

| ファイル名 | 区分 | 転送前SHA-256（ローカル / SHA256SUMS） | 転送後SHA-256（EVO-X2実機） | 判定 |
|---|---|---|---|---|
| `Invoke-HipI3LoadSupervisor.ps1` | 通常7 | `cc09afce19fd958f268c0a2a2b2535387204d820ad852a87435d90d94686aa97` | `cc09afce19fd958f268c0a2a2b2535387204d820ad852a87435d90d94686aa97` | 一致 |
| `hip_i3_supervisor.py` | 通常7 | `c67e5deda1505b53d6e59813f84f3a3c9b08d79325497e38a2741d3005d0d5d6` | `c67e5deda1505b53d6e59813f84f3a3c9b08d79325497e38a2741d3005d0d5d6` | 一致 |
| `hip_i3_contract.py` | 通常7 | `7537e506402025959c769ba5c1977bb1d0a610990f33a71b242374cf5246a55f` | `7537e506402025959c769ba5c1977bb1d0a610990f33a71b242374cf5246a55f` | 一致 |
| `hip_i3_events.py` | 通常7 | `57dc34bcb77c80fb61fe7599c7cc709446e9c45df84af277653e819263794160` | `57dc34bcb77c80fb61fe7599c7cc709446e9c45df84af277653e819263794160` | 一致 |
| `hip_i3_state.py` | 通常7 | `0abdbbcdaea8b201ff50e1c56bbd7d250a1d34a03710981fcd7eb70af76bc745` | `0abdbbcdaea8b201ff50e1c56bbd7d250a1d34a03710981fcd7eb70af76bc745` | 一致 |
| `dummy_child.py` | 通常7 | `2af18df252ea2304332a922727a3959a5f056a2e948dbf48161b6ec8c352bd42` | `2af18df252ea2304332a922727a3959a5f056a2e948dbf48161b6ec8c352bd42` | 一致 |
| `Get-HipI3PreAudit.ps1` | 通常7 | `9ce7788a48984faf61f75f8efa1a770f274eb34c7fd5c18213328714ae217114` | `9ce7788a48984faf61f75f8efa1a770f274eb34c7fd5c18213328714ae217114` | 一致 |
| `Invoke-HipI3DummyFaultHarness.ps1` | 故障2 | `69625a71a3ae0212f28cc4a45f7986e5f4bb78c5c3b2789d47726b89e78a0dc` | `69625a71a3ae0212f28cc4a45f7986e5f4bb78c5c3b2789d47726b89e78a0dc` | 一致 |
| `windows_dummy_fault_harness.py` | 故障2 | `4efa7fc3c0a5f7c2a6c0ae0c6f23dc120050d6f5710a0bef0e0abe58f7ed6cdb` | `4efa7fc3c0a5f7c2a6c0ae0c6f23dc120050d6f5710a0bef0e0abe58f7ed6cdb` | 一致 |
| `test_run_hip_i3_load.py` | テスト5 | `cda16e24de0c395452c482ee08b202fe122000582931dd01c3753265449eea55` | `cda16e24de0c395452c482ee08b202fe122000582931dd01c3753265449eea55` | 一致 |
| `hip_i3_b1_interface.py` | テスト5 | `201377c315d1fcdd672df9f555bf7ccc113c3c1a668ecb8f1065ad12ff712090` | `201377c315d1fcdd672df9f555bf7ccc113c3c1a668ecb8f1065ad12ff712090` | 一致 |
| `hip_i3_monitor.py` | テスト5 | `2a67432c789f598d3e55077373c65732d0bff54e915206ce8dea4b3cae3da495` | `2a67432c789f598d3e55077373c65732d0bff54e915206ce8dea4b3cae3da495` | 一致 |
| `audit_hip_i3_load.py` | テスト5 | `d7887b6106d36cf8ffec4b932cd76d0a2db7b9cb00f5cc8b7c3b0a7588c4527b` | `d7887b6106d36cf8ffec4b932cd76d0a2db7b9cb00f5cc8b7c3b0a7588c4527b` | 一致 |
| `run_hip_i3_load.py` | テスト5 | `e9d3549ba939667cfacbe60bcc05becab730be1bc7c2f690cf4dd8342814903e` | `e9d3549ba939667cfacbe60bcc05becab730be1bc7c2f690cf4dd8342814903e` | 一致 |
