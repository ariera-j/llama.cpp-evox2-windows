# HIP-2E-4A：配置問題の原因調査・設計記録（保存状況報告）

- **調査担当**：Codex Astra Medium
- **調査結果の保存状況**：**未保存**（4A 調査報告書は Codex 側 controller workspace に保存されており、本セッションから直接取得できないため、権限変更や再調査は行わず未保存として記録する）

## 引き継がれた確定方針（HIP-2E-4B 基準）

- `ggml-cuda.cu:412` の `info.devices[id].integrated = false;`、汎用 `supports_buft`、および製品演算コードは一切変更しない。
- `S-HC-PIN` で発生した `harness.cpp:128` の `GGML_ASSERT(ggml_backend_sched_get_tensor_backend(sched, dst) == hip)` 停止に対し、テストハーネス側で以下を分離して検証する方針へ改訂された（HIP-2E-4B：`04962bb45a0a933245404ae76311e7e4ee11e67d`）：
  1. `S-HC-PIN-COPY`：pinned 入力（`ROCm_Host`）から device 入力（`ROCm0`）への split copy＋数値検証
  2. `S-ID-PIN-COPY`：非連続 ID コピー時の `4,104 byte` span / `2,048 byte` pitch 保持＋数値検証
  3. `S-HC-PIN-REJECT`：pinned 出力が HIP で支持されず CPU に割り当てられ、`compute=0` で終了する allocation-only 配置負例
