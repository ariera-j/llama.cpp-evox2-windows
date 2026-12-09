# HIP-5B-3B-R11D-2-R2B 実機適格化レビュー

**総合判定 HOLD。** 案BはGPUなし3点、無害worker正常・実SSH切断、現boot B3-2まで成立した。small-2-validは正式connectorの起動前監督で停止し、PP-A0 worker起動は0回。HIP-5C-1は開始要件未成立。作業日はJST 2026-12-09から12-10で、ZIP名は指定の20261209を使用した。

| 項目 | 判定と証跡 |
|---|---|
| 1. 案B契約承認 | **承認済み。** 独立観測と固定監査、実行中の保護対象無変更、検出限界を含む。詳細は APPROVALS.md。 |
| 2. 現bootと環境変化 | **確認。** OS 26300.10248、boot 73337、FILETIME 134413002185000000、DXGI LUID `luid_0x00000000_0x0000d831`、Radeon 8060S、PCI c5:00.0、driver 32.0.32029.2010、UMA 96 GiB。開始時空きRAM 27,965,353,984 B、commit 7,961,575,424 B／limit 137,060,225,024 B。旧承認済みWERと78件一致。新規Edge Updateの同一レポート2件と起動・停止時のイベントを個別処置した。 |
| 3. 再起動後の旧案A比較 | **省略。** 新bootのイベント処置と画面確認が必要であり、案B本体の適格化を優先した。過去値576／440／436、1,047、1,037 msは参考値。再起動の効果は未判定。 |
| 4. レビュー指摘 | **限定修正PASS。** GPU host／P-MODEの終了監査を証跡保存成功後に確定。両経路への保存故障注入で正式HOLD、両lock保全、終端確定ファイル不在を確認。B3-2の最終P-MODE受理時は次sampleを出さず、回復の各点で解放以後かつ前点より新しいP-MODEを確認する。 |
| 5. 配置・構文・回帰 | **PASS。** R2A正本とR2B候補を新規Windows stageに配置し、各30ファイルをSHA-256照合。各14 Python、13 PowerShell BOM／AST・予約変数検査、5 C#コンパイル。R2A既存16件とR2B追加2件の計18件、追加旧終端12件PASS。旧回復fixtureは独立P-MODE入力不足でadmitに到達できない。旧回帰21/22、41/43はR2A報告値。全面改修はBACKLOG。 |
| 6. GPUなし独立観測 | **PASS。** host-readyとhost-task 1 run、GPU host応答48／3／3 ms、P-MODE応答1,298／1,014／1,005 ms。各state.json更新、Method 2、Performance、Ready・0 instance・result 0、両終了監査、所有handle解放、前後のイベント差分0件。 |
| 7. 無害worker | **PASS。** GPU予算のみ合成した専用overlay。正常1回で正式PASS、回復3点、両audit、両lock解放。別の1回でmeasureとworker identityを照合し、単発制御SSH子だけをSIGTERM、SSH exit 255。外側stdin EOFから監督停止、両audit、回復3点、正式HOLD・両lock保持。 |
| 8. B3-2 | **PASS。** 固定probe 3起動、DXGI／WDDM／SetupAPI／HIP binding、gfx1151、GPU合成幅235／166／172 ms。LOCAL headroom 118,922,328,064 B、HIP free 115,659,599,872 B。probe実効DLLと所有handle解放、GPU host最大応答37 ms、P-MODE最大応答1,136 ms、回復3点2.516／5.043／7.569秒、回復後の新鮮なP-MODEと最終presence、両audit、イベント差分0件。 |
| 9. small-2-valid | **正式HOLD。** 固定後継EXE、seed 1、T=2、E=32、1 op、device 504,684,960 B、host 202,461,096 B、charge 707,146,056 B。60秒、PModeTaskLimit 74、外側lease、固定DLL閉包、現boot拘束。正式check PASS。承認後の正式launcher 1回、exit 1。worker起動0回。 |
| 10. 内部DLL census・数値照合 | **未実証。** 必須DLLの配置pinと検索環境は承認済み。internal-census-v1の実GPU出力、全51,200点、worker QPC境界は未採取。 |
| 11. 停止・回復・終端・lock | **small-2-validはworker起動前停止。** R1 HOLD、回復点0、terminal-confirmationなし、両終了audit不成立。両observer所有handle、presence、R1は終了。recover 2回の同一判定と38ファイルの内容・identity不変、HOLD両lockを確認。 |
| 12. 管理側メモリ・残留 | **計測・残留確認済み。** 詳細はmanagement-memory-peaks.json。host-taskでP-MODE最大private 111,157,248 B、WS 137,396,224 B、689 handles。CPU正常で最大private 115,912,704 B、WS 141,967,360 B。cold-startと定常増分の既存閾値を維持。正式small停止後の対象プロセス・named event・タスクinstance・一時ファイル・更新保留は0。正式small後に旧HOLD6本、新規HOLD4本、最終候補30ファイルを再照合。 |
| 13. 未実証 | 正式GPU経路でのworker起動・数値・census・回復と終端。正式smallは起動前停止のため管理側の全時間ピークを確定できず、停止までの採取値を収録。案Aの再起動後比較、旧fixture全件の再評価、HIP-5C性能は未実証。 |
| 14. R11D-2総合 | **HOLD。** 正式smallの監督欠測を再開条件に設定。 |
| 15. HIP-5C-1 | **開始不可。** オフラインの割当参考ではbalanced512-fixed T=1024、E=512、warmup 0、samples 1で計画上2 op、device 1,186,283,776 B、host 339,935,272 B、charge 1,526,219,048 B。既存60秒上限を仮置きするとPModeTaskLimitは74／最大96。実行期限の適格化と個別開始承認が未成立。 |

## 固定入力と環境

GitHub main `a111fd7d32ad23ac30c894899e129a31c4744535`、tree `76b7231717e4db91ef59f39fce01cf3a322cc2ae`。R2A ZIP 162,745 B・mode 0640・group evox2-handover、外側SHA-256、CRCおよび内部39ファイルを照合。ZIPの40番目のファイルはSHA256SUMS。参照4 ZIPも外側ハッシュとCRCを照合した。実機両runtimeは各262ファイルを含み、固定EXEと依存・来歴・旧候補を含む609 pinで作業前後の内容およびfile identityが一致した。

運用者報告ではKB5135566とKB5137299を2026-12-09に適用。追加再起動後のアイドルメモリは18%、RAMMap Activeは8,270,320 KiBから5,874,468 KiBへ約2.285 GiB減少。主な差分はMetafile、Paged Pool、Nonpaged Pool。更新後処理やP-MODE取得時間との因果関係は未確定。

## 正式smallの停止点

初回capsuleは直前のSystem 73523–73526（DCOM 10016）によりlauncherへ進まず、再拘束と個別承認を取得した。Application 48285／48286のSecurity-SPPは既存EventAuditで `allowed_info` と判定された。再拘束後のcapsule SHA-256は `8d8c3c8b06224dad70df129584127e614a80451dc0553b033940ac1516a21216`。preflightで差分の分類を検査し、capsuleは当該2件を処理できる開始カーソル48284を保持した。実行直前と終了後のイベントカーソルはSystem 73526／Application 48286で一致した。

GPU hostとP-MODEの起動監査とadmission sampleは成立。presenceの採取ログはQPC 2,379,709 msで途切れ、R1 reserveは2,384,312 ms、HOLD latchは2,384,329 ms。最終採取からラッチまで4,620 msで、既存の1,000 ms欠測条件が作動した。正式R1のpin検証区間と、reserve前にconnectorがobserverをpollしない経路が時間差に対応する。pin検証内部の個別時間は未採取。終了監査要求もGPU hostとP-MODEの欠測条件で不成立になり、両observerはexit 1、所有handleは解放した。workerのbind・phase・exit記録はなく、worker stdout／stderrは空。停止点と再開条件はRESUME.mdに記載した。
