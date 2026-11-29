# B1 以降の承認と等価性確認

## ソース独立レビュー

- この ZIP と `SHA256SUMS` を照合し、固定 base 上に `hip-i3b1.patch` を適用できることを確認する。 `driver/` は patch の対応ファイルの閲覧用コピー。実装と Python のリプレイ判定の条件、I3-A 参照は各ハッシュでレビューする。
- 合格条件は source、ABI 案、ロード経路と停止境界の整合。HOLD を維持し、B2 実装・オフライン監督 mock のレビューを別に行う。

## ビルドのみの別承認

1. 承認された完全 SHA と patch SHA で未使用の短い実機 worktree・新規診断ビルドディレクトリを指定。既存 w68/h3n/h3t と製品 ref を保持。固定 main の標準ビルド運用に沿い、まず read-only/offline preflight を許可範囲に含めて、依存・パス長・ACL・toolchain・SDK を照合する。入力変更、依存が不足、SHA 不一致なら停止。
2. `LLAMA_EVOX2_LOAD_DIAG=ON`、`LLAMA_EVOX2_HIP_INCLUDE_DIR=<固定 TheRock の include>` の追加を含む configure/build 方針は実行前に承認する。通常と同一 Release、TheRock 10.0.0、gfx1151、CPU plugin 条件、GGML dynamic backend。プリセット・wrapper の追加引数と生成物収集の扱いは B2 でレビューする。対象は `evox2-model-load-diag` と依存、隔離 staging。通常 CLI の推論、GPU allocation、`test-backend-ops.exe` 実行はこの承認の外とする。
3. B1 で追加した OS 依存は `dxgi` / `psapi`。診断 driver は TheRock header に依存し、GGML/HIP plugin 側と同一 toolchain/ヘッダ revision を使う。Windows SDK の DXGI 1.4、LUID/単一 node mask、PSAPI、Windows x64 の C ABI と `wmain`、同梱 backend の実 DLL 名を確認する。通常 h3n と同じ ROCm0 plugin を隔離ディレクトリにコピー／再利用できるかは静的・承認済み無負荷検証で確認する。元 DLL を差し替えない。

## ABI・export・等価性の検査

| 対象 | ビルド後に必要な検査 |
|---|---|
| OFF と通常版 | base と B1 OFF の既存エントリポイント/import/export/依存を比較。診断 export が無く driver が生成されないこと。Debug/Release や build SHA と PDB/タイムスタンプの自然な差を比較前に記録 |
| ON | h3n export 表を目印に、追加は llama の `llama_evox2_set_gate_v1`、`llama_evox2_visit_v1`、ggml-base の `ggml_evox2_alloc_guarded_v1`。MSVC ABI と C linkage、Win64 の構造体サイズ 232 B、`ne/ span / type_id` の 56/120/184 offset、NULL、同期 callback 中の寿命を C/C++ から検査。通常公開 API のモデル params サイズ・by-value ABI も比較 |
| モジュール | PE dump で driver に追加 HIP import が無いこと、依存・export の綴り（例 `hipGetDevicePropertiesR0600` の有無）、TheRock SDK の HIP struct、DLL version / API version / export entry を照合。元の ggml-hip.dll / ggml-cpu.dll、rocBLAS・HIP runtime DLL とデータのファイル SHA-256 を一致させる。診断側の llama.dll と ggml-base.dll は差分として収録 |
| 候補・転送 | 先に non-model fixture と承認された小型手製 fixture で診断 OFF/ON・未登録の通常経路、ロード params が一致する場合の planner 順序／分割／buft と転送を照合。B1 の FAST 固定確認を解除した汎用ローダーを配布しない。固定 FAST の診断 ABI は mock metadata / fake allocator または局所ハーネスを使う |
| エラー注入 | LUID / mask / props / runtime export / path / hash 不一致、DXGI 失敗・成功ゼロ・local/nonlocal 逆転、RAM/commit/HIP 欠測・異常値、slow sample、ログ書込不能、増分不足で allocation 呼出し回数0、2つ目の arena 拒否で先行解放、post-arena 拒否で現 buffer 解放、staging 途中失敗と同期後解放、progress cancel、例外、free 前後、output flush、stop と heartbeat 時計、有効 PID 再利用。実機 GPU allocator を使う故障注入は別承認 |
| 通常版への帰属 | 診断追加を無効にした状態で loader の候補、allocator 入力、サイズと設定が既存の基準に一致することを確認。診断版で見た配置はその派生版の証拠とし、測定用に採った issue の有無・追加差分を添える |

## 無負荷監査、実モデル申請、後続

- **B2 監督の別承認**。監督 mock 完了後、対象機の read-only 指標と API、event/DXGI/HIP の可用性、監視欠測、lease/kill、ファイル回収を無負荷で検証。driver と同じ配置条件での local/nonlocal、HIP free/total、commit、物理に、固定 arena＋余裕が入ることを審査する。時点が異なる過去の 96 GiB BIOS 値、Vulkan の使用実績、list-devices の表示を代用しない。
- **モデルロードは独立の1回承認**。前段で mode は明示 `none` 1方式、監督、argv、threshold、上界、バイナリ/DLL/モデル識別子、証拠パスを固定。停止床は、観測遅延から解放完了までの最大需要を、arena、staging、resident 増分、OS/driver で具体的に説明できる場合だけ採用する。説明不能・数値不足時は HOLD。最悪時の物理増分を full charge する場合、過去の空き約25 GiB条件で 92.95 GB 級の要求は拒否される。内訳を立証できるまでは小さい上界を入力しない。
- **合格**。承認の1 run で完了、66 件と他全件の配置結果、元ディレクトリからの説明、全監視、重大イベントなし、子／監視器が終了、回復、原本の両端 SHA-256、独立レビュー。失敗時は自動再試行・方式変更・後続実行をしない。4096 context や短文、FAST 直接 API、製品統合はそれぞれ別の評価・承認とする。

C++ configure/build/run、PE/ABI 実検査、実機故障注入、GPU・実モデルロード、B2 監督実装と停止回復実証は B1 で未実施。


## B1-1 のレビュー境界

C++ 差分と既存 ABI は B1 と同一。合否契約の照合には承認値を別入力にした `audit.py` を使用する。arena の前後対応、容量別の要求件数と buffer ID 別の容量、staging と mmap の状態遷移を確認する。同容量パート間に個別の結合 ID はなく、B1-1 のログで割当と最終 buffer を同一インスタンスとして追跡できる範囲は、容量が一意の組に限られる。追加の個体相関が必要な場合は、独立レビューで要求を確定してからログ拡張を別判断する。

h3n の対応オプションは [B2-HANDOFF.md](B2-HANDOFF.md) の比較表を参照する。特に `--no-host`、`--repack` と装置、ロードモードの実効値を揃える。診断派生版の成功から通常版のロード成功を認定しない。承認済み設定と driver ログが合う場合の `PLACEMENT_PASS` は一つの証拠。監督ログ、停止、回復と原本照合を併せて初めて総合ロード PASS を判断する。
