# 限定メモリ課金契約

現行の `model` は **exit 3 / HOLD**。既定の厳密経路は全量課金を維持する。今回の候補は `model-experiment` / `model-load-experiment` の単一 run に限り、別途承認した `evox2-uma96-load-only-v1` を適用する。capsule schema 5、driver config schema 2、driver JSONL schema 1。3つの上限フィールドは実験でも `UINT64_MAX` のまま。実験の device 側物理増分と内部ランタイム増分の上界は承認記録上 **null（未確定）**。数値0は受理しない。

| 割当経路 | 物理RAM / commit | HIP、DXGI |
|---|---|---|
| `before_load` と既定 ROCm0 buffer の `pre_arena` | 既知の単一 device 要求 92,951,820,544 B のみ。追加物理上界は計上不能と記録し、直前に OS 空き **16 GiB 以上**を要求。commit は **要求全量＋4 GiB 超**を残す。 | HIP free と child の DXGI LOCAL slack は各 **要求全量＋4 GiB 以上**。非 managed/非 split の固定 backend。実験ログで `charge_phys` と `charge_nonlocal` を null として記録する。 |
| 確保済み ROCm0 arena | 同一プロセスの post hook と監督が実測の物理RAM/commit床を継続確認。 | 4.5秒以内に同一PID/creation、LUID、phys_0 の有効なWDDM Dedicated/Sharedを取得。PID RAM・ADLX・host・events は確保前から必須。 |
| `hipHostMalloc` staging | 固定 async loader の最大4 × 1 MiB。1回ごとに物理・commit全量を課金。CPU fallback が返る場合は既存B1-2の診断が拒否。 | UMA条件下で pinned の NON_LOCAL charge は null。既存の host 物理課金は適用される。 |
| CPU arena、通常host staging、転送 | B1-2の全量課金を継続。同期 transfer / host_read に物理2スパン、async に1スパン、commit は要求全量。CPU embedding 1件の照合を維持。 | device/slack API の状態を継続確認。 |
| mmap、direct I/O、モデルの別 shard | 実験は固定単一 GGUF の `none`、B1-2 の direct I/O 拒否。mmap・mapping buffer・mapped transferを実験分岐で拒否。 | managed、pool/VMMへの切替、非対象GPU、分割、追加GPU arenaは対象外。 |
| ROCm/DXGI内部、ファイルキャッシュ、イベント・upload backend の内部確保 | 分解・上界未確定。既存RAM/commitの監督と直後guard。確保と次サンプルの間の床は保証しない。 | 既存の固定DLL、環境、実行経路を拘束。割当後の通常のdevice pointer属性と配置の検証は維持。 |

NON_LOCALについては実験分岐の **全ての読取りサンプル**で HRESULT 成功、Budget=0、Usage=0 を必須にする。DXGIのUMAにセグメント予算が存在しない条件に限定した判定。AMDの pinned host はOS可視物理RAMを使用し得るため、LOCALの代金からもWDDM SharedからもそのRAM課金を控除しない。Runtimeが返すHIP freeはWindowsでプロセス観測値として楽観的になり得る。LOCAL Budgetは動的である。両観測の一致も物理増分上界を保証しない。 [Microsoft D3D12 UMA memory](https://learn.microsoft.com/en-us/windows/win32/direct3d12/memory-management-strategies) [AMD HIP memory APIs](https://rocm.docs.amd.com/projects/HIP/en/docs-7.0.0/reference/hip_runtime_api/modules/memory_management.html)

controller はモデル起動前と start signal 前に RAM 16 GiB、commit slack > arena＋4 GiB を確認。driver はロード開始直前と arena 実確保直前に同じ物理/commit条件と child-local GPU予算を取り直す。post hook と継続監督は従来のRAM/commit 4 GiB、終了時は空きRAM 16 GiB以上。単一 `hipMalloc` が同期で止まる、OSが一時的にサンプラーを飢餓状態にする、GPU driver/OSが異常停止する可能性は残る。監督側が先にstopを発行しても、呼出し中のGPU処理の中断は保証されない。GPU allocation、host pin、I/O、recoveryに関する経験値を上界に変換しない。

D-Aの86.568 GiB全量物理課金とOS可視31.647 GiBの矛盾はそのまま。D-Bの64 MiB試験は成立済みの監督・回復・時計の原証拠とし、同試験も1/8/32/64 GiB試験も今回のロードへの前提には置かない。診断C++の変更はdriver 1ファイルのみ。llama.cppのallocator、ggml、固定 B1-2既定のモデルパラメータを再設計しない。B-5の`live-strict`は従来どおり、開始前にPID GPU監視の成立を要求する。実験の延期条件は最初のpost-arenaから4.5秒、いずれの区間もホスト・RAM・ADLX・イベントの監視とwall期限が生きていることを要求する。
