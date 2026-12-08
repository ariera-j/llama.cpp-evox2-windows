# HIP-5B-3B-R10B-R4

**HOLD。PP-A0起動0回。HIP-5C開始不可。**

## 起動前に停止した理由

- 切断後の停止と回復は別の契約。R1は5秒のlease、worker wall期限、元handleによる停止を持つ。connectorはPID・生成FILETIME・親を照合した複製handleでフォールバックできる。R10A-R2の無害CPU試験はこの独立停止の証跡。回復は別の観測工程で確認されており、SSH切断でも正式な回復と証跡保存が最後まで続く証跡としては使えない。
- R3B最終候補の `live/connect.py` の `drive` は異常時にR1の入力を閉じる。 `r1/supervisor.py` の `Gate.tick` は制御EOFで停止をラッチし、worker退出後の `post` でもEOFが続けばHOLDへ遷移する。既存コードのオフライン状態遷移確認ではworker終了後に回復0点でHOLDとなった。実際のSSH切断によるホスト全プロセスの生存、GPU強制停止、複製handle生成前の監督消失、多重障害は未実証。追加操作なしのWindows側回復・証跡保存を満たす既存構成を確認できなかった。
- 実効DLLの採取にも独立したゲートがある。connectorはworkerのPIDとCreation FILETIMEに結び付く `validate` マーカー以降のsnapshotを要求する。R9 workerは固定ソースのreadback、CPU比較、teardownへ直行し、外部censusを待つ同期点を持たない。censusは50 ms間隔で要求し、証跡を得る前にworkerが終了すればHOLD。有効窓が今回のworkerで足りるか、CRT・OpenMPを含む実効閉包もWindowsで未検証。静的inventoryは取得した。DLL欠測が確認された場合は、既存設計文書にあるteardown前の有界な証跡確定案を別レビューに戻す。

## 固定入力、事前状態、再利用

| 項目 | 結果 |
| --- | --- |
| GitHub main / tree | `36183c2d5f2a368735282699fd9947bc354f57f4` / `a578136729691cd46feee96705f27ceb93dd08f5` |
| R3B ZIP | 392,241 B、0640、SHA-256 `1ba5615a2d3670e7889cb30f2c778960d29af692207ae5471f38f84ad301bf21`。CRCと内部212件照合 |
| 実機候補 | R3B最終配置の候補27点＋構文チェッカー、28/28 SHA-256一致。初回監査のトレース初期化を保持 |
| R9 EXE | 147,456 B、SHA-256 `7e8c7edd01d5311a84f617703a23bd56dcd2d6ef0a734baab6e897d25fc86758` |
| Runtime | h3n DLL 11件、data 250件、261件のサイズ・SHA-256・余分なファイル不在をR1の関数で検査。正式checkでも再検査 |
| Boot / GPU | boot 72414 / FILETIME 134411983495000000。同じDXGI LUID `luid_0x00000000_0x0000d836` と `1002:1586` を再列挙。PCI `0000:c5:00.0`、gfx1151、UMA 96 GiB、WDDM・HIPは同bootのR3B原本を再利用 |
| RAM / commitと状態 | 空き25.94 GiB、commit余裕120.21 GiB。競合・既知lock・named event・更新保留レジストリキー0。PModeProbe Ready、0 instance、LastTaskResult 0 |
| イベント | 72605/47628から72608/47630まで5件。Application 47629/47630は既存Security-SPP許容条件。System 72606/72608はBITS start type変更、72607はAmcache hive access history。重大なGPU/WHEA/BugCheck等の新規記録0件。System 3件は次回起動前の個別処置対象。R3Bで処置したWERは包括除外に使わない。47474の原発生FILETIMEは未取得 |

R3BのPS5.1構文12/12、起動・終了監査、初回WMI error 5、ScheduledTaskOnly、GPUなし応答643/489/509 ms、B3-2の幅590/516/459 msと鮮度604/527/462 ms、QPC違反0、probe module 7点、所有handle解放・残留0、回復2.968/5.943/8.983秒、回復GPU増分4 MiB、管理プロセスの監視を同bootの証跡として再利用した。R3B当時のDXGI LOCAL budget 119,080,601,600 B、HIP free 115,659,599,872 Bはdevice計画量を満たす。今回のread-only probeとB3-2再実施は0回。最新の使用可能GPU予算とP-MODEは、再開時に正式なadmissionで確認する。

## チェックポイント

- Windows専用root `C:\llama-build\automation\d53r10br4-c01` に未承認capsule、boot qualification、提案環境を配置。予定run IDは `r4-small-2-valid`。実際に行った正式非GPU `run_pp.py check` は終了0、Capsule and pins verified。引数名 `--approval-sha256` はcheck時に未承認ドラフトの内容同一性照合としてのみ使用した。今回の運用者による起動承認、案Aの適用再確認、P-MODE／Updateの画面直前確認は取得していない。
- 正式argvとfixture planは `checkpoint/capsule.UNAPPROVED.json`。seed 1、T=2、E=32、1 op、device 504,684,960 B、host 202,461,096 B、合計707,146,056 B。device/host runtime reserveは各128 MiB、引数上限は各2 GiB。W/X指紋は `35128e495ef34fd5`／`2680c16aa77aa2c2`。数値契約は全51,200点が有限かつFP64参照との差が `1e-7 + γ(2K) Σ|wᵢxᵢ|` 以下。提案wallは正式上限の60,000 ms、対応するPModeTaskLimitは74（上限96）。
- `checkpoint/connection.BLOCKED.json` は案A承認をfalse、required_modulesをnullとした起動不可のドラフト。正式なclosureと承認を確定した後に別ファイルで構成し、ハッシュを固定する。最終候補のGPU host、presence、module observer、イベント・RAM配線、startup/shutdown結果の集約はソースで確認。R4の実行時配線は未実証。
- 予定ログはroot直下の `r4-small-2-valid` と `r4-small-2-valid.connection`。worker raw、QPC、memory、journal、イベント、所有handle監査、outcomeを保存する。rootには実行用のログディレクトリやロックを作成していない。候補ソース、R9 EXE、タスク・ACL、保護ファイル、Windows設定に変更なし。

## 次回の再開条件

1. Windows側の監督・観測をSSH切断から独立させる構成をレビューし、実際の切断と無害workerで停止・回復・証跡保存を通しで確認する。既存EOFではHOLDになった点を引き継ぐ。
2. 無害な短命workerを使い、PID/FILETIME付きのmodule census取得と欠測時HOLDを確認する。R9の実効モジュール必須閉包の承認を得てから実機構成へ進む。追加設計が要る場合はレビューへ戻す。
3. 同boot、固定ハッシュ、競合、未処置イベント、最新GPU予算を再確認。新規run IDについて案A適用範囲、画面のPerformance／Update、capsuleとconfigのSHA-256、small-2-valid一回の個別承認を取得する。
4. 承認後の入口はR3B最終候補の `live/Invoke-PpConnection.ps1`。固定Python、root、capsule、config、両SHA-256を渡す。中断時は予定の両outcome、PIDとCreation FILETIME、lock、タスク状態とイベント差分を照合する。承認済みのrunを再利用・上書きしない。

R4のworker出口コード、実効DLL、数値51,200点、GPU・worker・監督メモリ、R4の観測時間、停止・回復、GPU host終了時監査は未取得。HIP-5C、追加fixture、EXE変更、GitHub pushは各0件。
