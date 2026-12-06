# ROCmFP4 FAST PLE16 HIP 性能調査・ドキュメント棚卸し引き継ぎ（2026-12-06）

本資料は、`HIP-4C-5`（TG 直接 dot 成果の GitHub 保存および計測監視ツール BACKLOG 整理）完了時点から、**次工程の PP 高速化調査**および**別エージェントによる既存ドキュメント全体棚卸し**へ引き継ぐための情報を整理したものである。  
**本チェックポイント時点では、PP 高速化の追加ソース調査・設計および既存ドキュメントの全面改訂は開始していない。**

---

## 1. 現時点の実測到達点と残余ボトルネック

| 構成 | 32k PP (tok/s) | 32k TG (tok/s) | 64k PP (tok/s) | 64k TG (tok/s) | 備考 |
|---|---:|---:|---:|---:|---|
| FAST PLE16 OFF (`4C-4` / `4C-4-R2`) | `260.91` | `10.75` | `236.64` | `10.08` | 同一候補 DLL (`r4c4\run`) |
| **FAST 直接 dot ON** (`4C-4-R1`) | **`260.62`** | **`22.56`** | **`234.83`** | **`20.16`** | TG `2.099x` (32k) / `2.000x` (64k)。`64k-on` は Defender 更新あり |
| *(参考)* 旧 IQ3 / ROCm (`B1-2E-E`) | `495.25` | `24.88` | — | — | `UMA96GB` でロード時空き RAM `0.004 GiB` へ低下 |
| *(参考)* FAST PLE16 / Vulkan (`R5`) | `422.08` | `27.18` | `277.50` | `26.12` | 異バックエンド参考 |

- **確定事実**: TG 直接 dot により 32k/64k TG は約 2 倍に改善したが、**PP は未着手であり `260 / 235 tok/s` 帯に留まっている**（Vulkan R5 32k `422.08` / 旧 IQ3 32k `495.25` に対し大幅な差が残存）。また TG も旧 IQ3 (`24.88`)・Vulkan (`27.18`) 比でなお改善余地がある。

---

## 2. 次工程 PP 高速化調査の優先候補（仮説と実測事実の分離）

1. **PP 時の FAST 展開・SGEMM 経路（実測未計測・最優先）**:
   - 現在の直接 dot は TG（`M=1` / 単 token）限定であり、PP（`ubatch` 単位の多数 token）は引き続き F32 展開 + rocBLAS SGEMM 経路を通っていると推定される（実測 RGP / GPU 時間内訳は未取得）。
2. **expert grouping と `ubatch` 単位の挙動**:
   - `MUL_MAT_ID` で多数 token が同一 expert に集約される PP 時（`ubatch=1024`）の expert グループサイズ分布・D2H/H2D 同期・launch 数の実測。
3. **PP 向け packed 演算・直接演算・既存 MMQ 等の適用可能性**:
   - F32 展開 + SGEMM を回避し、packed FAST 重みのまま処理するタイル化カーネル（MMQ 類似構造や Vulkan FAST PLE16 構造の参考）の適用可否調査。
4. **`ROCm_Host compute buffer` サイズ不一致警告（実測確認済み・原因未特定）**:
   - 32k/64k ともに `ROCm_Host compute buffer` 不一致警告（`B1-2E-D` 時 `435.07 MiB` 等、旧 IQ3 では発生せず）が継続している。ホスト退避や不要割当の有無を切り分ける。
5. **graph 再割当（`graph reallocs: n_same = 31 / 63`）**:
   - 旧 IQ3 では `0 / 0` だった `sched_graph_realloc` が FAST PLE16 では 32k で 31 回、64k で 63 回発生（実測事実）。原因と PP/TG への影響を切り分ける。
6. **GPU 帯域・演算効率・実行時間の内訳（RGP / イベント計器）**:
   - PP 区間における FA・dense・MoE（Gate/Up/Down）・HC の GPU 時間構成比の実測。
7. **TG の残存ボトルネック**:
   - `rotate ON` (`0.1535 ms/op`) vs `fixed ON` (`0.1230 ms/op`) の差、および `HIP-4C-4-R1` 32k `22.56 tok/s` と Vulkan `27.18 tok/s` の差の要因（ID D2H / map H2D / GPU Graph capture 対象外 / 残余 layer 演算）。

---

## 3. TG 直接 dot 採用候補の残余検証項目

`GGML_HIP_FAST_TG_DIRECT_DOT=1`（既定 OFF）を製品統合・既定 ON へ進める前に、以下が未検証として残っている：

1. **全 48 層の適用範囲確認**: 現時点の dispatch marker は `std::call_once` による 1 件のみであり、48 層・全対象 tensor（`gate/up/down` 等）での適用率・bypass 条件の定量確認。
2. **長文品質・MH 系回帰検証**: 数値単体テスト（25,600 点）は PASS 済みだが、実モデル長文出力の品質評価・MH 系回帰テストは未実施。
3. **128k / 256k 性能とメモリ検証**: 本検証は 32k / 64k まで。128k / 256k での PP/TG・VRAM/RAM・回復挙動は未検証。
4. **既存量子化・PP 経路への非干渉**: 旧 IQ3 / IQ4 / Q4 等や PP 経路への影響確認。
5. **OFF 等価性・累積回帰**: `DIRECT_DOT=0`/unset 時のベースライン等価性と既存 HIP-2/3 累積回帰テストの再確認。
6. **製品統合（`a650d641ee99198543697e1e3913c593059721f7`）および既定値判断**: 上記完了後に実施。

---

## 4. 既存ドキュメント全体棚卸し（別エージェント向け引き継ぎ）

今回の GitHub 保存コミット（`HIP-4C-5`）を起点として、別エージェントが既存ドキュメント全体の鮮度改善を行うための入口情報：

1. **現行状態の正本候補（最新チェックポイント群）**:
   - 運用・計測規則: `docs/evox2/automation/{AGENT-RULES,BENCHMARK-RULES,EVOX2-ENVIRONMENT,RUNBOOK,KNOWN-ISSUES}.md`
   - 計測監視ツール BACKLOG: [BENCHMARK-AND-MONITORING-BACKLOG-20261206.md](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)
   - HIP-I3 累積確定記録: [B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md](B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md)
   - HIP-4 TG 直接 dot 累積検証記録: [ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md)
   - エージェント評価: [AI-AGENT-EVALUATION-20261127.md](AI-AGENT-EVALUATION-20261127.md)
2. **歴史的検証文書と現行説明文書の区別**:
   - 日付付きの検証記録（例: `B12651-*`, `R6-*`, `V1-*`, `ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-HANDOFF-20261205.md`）は**当時の履歴記録として値を書き換えず保持**し、`README.md` / `README-ja.md` / `ROADMAP.md` 等の索引・案内文書側で最新状態への誘導を行う。
3. **今回確認した古い記述・矛盾の整理候補**:
   - `ROCMFP4-FAST-PLE16-HIP-PERFORMANCE-HANDOFF-20261205.md` は 2026-12-05 時点（TG 直接 dot 実装前）の引き継ぎであり、TG の目標・課題記述は 2026-12-06 時点の `ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md` で更新済み（旧文書は日付付き履歴として残し、新 handoff を正本とする）。
   - `docs/evox2/README.md` / `README-ja.md` / `ROADMAP.md` 内の最新到達点表記（HIP-I3 / HIP-4 反映状況）は全体棚卸し工程で一括整備する。
   - `KNOWN-ISSUES.md` の記載と今回整理した [BENCHMARK-AND-MONITORING-BACKLOG-20261206.md](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md) の突合・重複整理も全体棚卸し工程で実施する。
