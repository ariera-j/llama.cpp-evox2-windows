# HIP-5C-1 balanced512-fixed 初回正式PP性能計測

**正式判定 PASS。安全適格化 PASS、数値照合 PASS、性能データ採用。** 既存PP-A0経路による初回単発ベースライン。同期済み演算区間はcold 187.2162 ms、steady欄のサンプル1回が46.5488 ms。検証replayは46.9705 ms。

## 固定入力・現boot資格と開始条件

GitHub main `317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50`／tree `0f40ab70e9494a5b6a8fe172ffbeba82e19061cd`。R2F-B-R1レビューZIPのSHA-256 `8725984d955dc152307dbe16607a784dd0b49ec10a2fd8e3099a36821168dc29` が一致。既存R2F-A・R2F-BオフラインPASS、R2F-B-R1のsmall-2-validと同一bootのB3-2を再利用。候補30ファイルと4 import元は前回と完全一致し、後継EXE・固定probeもpin一致。B3-2の3起動は繰り返していない。

OS 26300.10248、boot 73551、FILETIME 134413751685000000、LUID `luid_0x00000000_0x0000d876`、PCI `0000:c5:00.0`、Radeon 8060S／gfx1151、driver 32.0.32029.2010、local、Performance。事前の固定observerでDXGI、PDH、P-MODEを再確認。初回チェック時点で前回終了カーソルからイベント0件。その後起動前に73765のTime-Service 158を検出し、続いてMicrosoft Store関連の更新が始まり再checkを保留した。更新4件の成功、競合プロセス終了、再起動待ちなしを確認。運用者によるWindows Update／Microsoft Storeの画面確認および追加29件の個別処置承認を得た。元のEventAuditでは追加30件のうちsafety_hold 28、allowed_info 2。台帳と判定規則を保持し、運用者承認済みのSystem 73783／Application 48568に再拘束。評価・承認記録と原イベントを保存した。

正式fixtureは `C:\llama-build\automation\d53r11d2r2fr1\balanced512-fixed-c73783`、run ID `hip-5c-1-balanced512-fixed`。固定capsule SHA-256 `5d3b5eff628046bf739187bcc9a363d1e3d6b931a6b69bd36cafc74f3eb83a72`、config SHA-256 `99879377289d20476be1d26150d5cd9fbda30fac4c64bd7cc0dfe0b257e732ef`。最終Windows正式checkはexit 0。最初のcapsuleのcheckもPASSだったが、差分発生時の起動は0回。中間capsuleは更新を検出した時点で正式check前に保留し、起動0回。最終capsuleだけを個別承認後に1回起動した。

## ケース・計時・数値

| 条件 | 確定値 |
|---|---|
| ケース | balanced512-fixed。mode timing、distribution balanced-fixed、seed 1、T=1024、E=512、K=640、M=2560、10 slots/token。 |
| 形状と分布 | W FAST型101・640×2560×512、X F32・640×10×1024、Y F32・2560×10×1024、ID I32・10×1024・pitch 2048 B、offset 0。全512 expertに20列ずつ。 |
| 実演算 | 計時2回（cold 1、steady欄1）、FP64照合用replay 1、計3 dispatch。warmup 0、samples 1、ファイルと独立CPU参照のfingerprint一致。 |
| 期限 | worker 60秒、PModeTaskLimit 74。詳細根拠は `evidence/case-qualification.md`。 |
| 同期済みop wall | cold 187.2162 ms、steady欄46.5488 ms。入力準備済みから同じbackend stream syncの復帰まで。検証replay 46.9705 msは別集計。 |
| プロセスとmain | 正式launcher 1回、worker 1回・exit 0。worker wall 1,210 ms、main_to_summary 1,148.1497 ms。 |
| 区間別 | backend setup 144.2065 ms、fixture生成 424.6557 ms、upload 103.2199 ms、照合準備 0.7179 ms、readback 15.8569 ms、CPU参照 87.1198 ms、ファイル処理 5.6459 ms。device allocの独立タイマーなし。 |
| 数値 | FP64参照1,546/1,546点が一致、最大絶対誤差0、最大許容境界比0。Y全26,214,400要素を確認し、非有限0。全slotが有効のためsentinel対象0。output hash `1cf617311d189595`。 |

初回単発の同期済みop wallで、1 opの論理演算量は `2×640×2560×10240 = 33,554,432,000 FLOP`。実効値はcold 179.23 GFLOP/s、steady欄720.84 GFLOP/s（各opのwallで除算）。routed slot数を各opのwallで除した値は約54,696／219,984 slot/s。どちらもこの独立PP-A0 opの指標。定常性能、再現性、対照方式に対する高速化倍率は未評価。

## 資源・安全・終端

- 計画 device 1,186,283,776 B、host 339,935,272 B、charge 1,526,219,048 B。実行中の観測最小空きRAM 25,506,381,824 B、観測最大commit 11,938,390,016 B、limit 137,060,225,024 B。workerの観測最大Working Set 230,125,568 B、Private 245,248,000 B。
- 観測GPUピーク Dedicated 1,435,217,920 B、Shared 85,377,024 B。probe側の観測最大local usage 158,273,536 B、最小HIP free 115,659,599,872 B。各値は独立したサンプル系列の極値。短い個別opの瞬間最大値は未計測。
- RAM 44、presence 42、GPU 8、P-MODE 8、イベント観測7。実験中のSystem/Application新規0、safety_hold 0、性能外乱0。leaseはseq 18、失効・取消・拒否0。
- worker退出後の連続3点は1.589、4.124、6.669秒。回復監視完了8.715秒、terminal-confirmation公開9.083秒。GPU-host／P-MODE終了監査PASS、オンライン `internal_census_verified == true`、55モジュール、承認済み16 DLLパス（runtime 11、外部5）。終端候補とterminal-confirmationのSHA-256照合PASS。両lock解放。読み取り専用recover 2回は同一結果、実行ディレクトリ108ファイル無変更。前回PASSの100ファイルも元記録と一致し、旧HOLDのlockを保全した。
- 終了時boot 73551、System 73783／Application 48568。終了後の空きRAM 25,939,660,800 B、commit 10,262,499,328／137,060,225,024 B。最終回復点付近のGPU Dedicated 404,897,792 B、Shared 69,001,216 B、HIP free 115,659,599,872 B。P-MODE Performance。

## HIP-5Aとの対応と次工程

このケースの512×20列はHIP-5A静的モデルと一致。F32展開書込とSGEMM A論理読取はそれぞれ3,355,443,200 B/op、packed重みのpayloadは445,644,800 B/op。同期区間から得た単発の基準値を、後続の同形状比較に使用できる。F32展開とSGEMM個別時間、grouping、同期待ち、実測DRAM転送は未計測で、支配項の確定には別途承認した区間計測が必要。固定EXEは無変更で計測し、追加instrumentationや反復は行っていない。

性能集計は `evidence/performance-metrics.json`、workerの出力と生計時は `evidence/small-runtime/r1/worker/`。レビュー用ログでは接続用一時トークンを伏せ、終端候補ハッシュは原本と照合した。GitHub pushなし。HIP-5C-2と追加計測は未開始。

[HIP-5A静的分析・コストモデル](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/317d2b25f92fd430e08bd7b8ddaf8c59ab97cd50/tools/evox2/experiments/hip-5/static-pp)
