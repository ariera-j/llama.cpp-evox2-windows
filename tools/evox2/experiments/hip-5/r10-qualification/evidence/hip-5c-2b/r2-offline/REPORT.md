# HIP-5C-2B-R2 commit増加上限HOLDの限定原因調査

**調査完了。R1の正式判定はHOLDのまま。** 停止契機は、監督が計測開始直後に検出した**システム全体のcommit増加上限の超過**。採取フレームと終了後の状態から絶対的な資源枯渇は確認できず、増加分の帰属は確定できなかった。推奨は、既存の安全条件とpinを維持し、開始前の静止状態を確認したうえで**別途承認した同条件の再開を1プロセスだけ**行うこと。今回の調査で上限を変更する根拠は得られなかった。

固定GitHub main `b22116588463ac76ea1238bfc5cfa5ba7a162802`、tree `819ddb538288fdcd4434410402f49893efe3889a` は保存済みの2A-SAVE照合証跡で確認した。R1レビューZIPの外側SHA-256 `a5c2c8bd6bc09cb4a845b0b518ac8d25e3b2dab04d346d93ae1c766f22f02eae`、CRC、内部46ファイル・SHA-256 45件が一致。HIP-5C-1のZIPと採用した原本、R1の回収原本58ファイル、参照ソースのpinもオフライン照合した。詳細は `input-verification.json`。

## A. 停止までの時系列

時刻はrunごとの `worker_bound` を0 msとしたQPC由来の相対時刻。workerフェーズは監督側の受信記録時刻で、workerのUTCマーカーも `commit-timeline.tsv` に併記。GPU-hostの採取は区間を持ち、RAMやPrivateの採取とは同期していない。preflightとpostflightは原本のUTCを保持した。

| 時点 | HIP-5C-1 PASS | HIP-5C-2B-R1 HOLD |
|---|---:|---:|
| native RAM監視初回 | −1,101 ms、commit 10,606,206,976 B | −1,001 ms、commit 9,176,363,008 B |
| backend setup / device alloc / fixture upload | +129 / +161 / +273 ms | +173 / +223 / +330 ms |
| fixture upload中のcommit | +413 msで11,495,272,448 B、+666 msで11,496,468,480 B | +519 msで10,154,266,624 B、+770 msで10,148,986,880 B |
| measure受信 | +778 ms | +821 ms |
| 直後のGPU-host Dedicated / Shared | +836 ms、1,435,217,920 / 85,377,024 B | +829 ms、1,484,148,736 / 91,377,664 B |
| 同時期のworker Private | +809 msで137,449,472 B、+1,095 msで245,248,000 B | +786 msで148,856,832 B、+1,062 msで191,139,840 B |
| measure以降 | +920 msで採取最大commit、+1,001 msでvalidate、+1,206 msでworker exit 0 | +1,023 msで超過検出フレーム、+1,054 msで停止ラッチ、+1,104 msでworker exit 1 |

R1の最終有効RAMフレームから超過フレームまで253 ms。最終有効commitと閾値の間には604,983,592 Bあり、この間の上昇を直接計測できたRAMフレームは残っていない。workerの出力はmeasureマーカーまでで、cold／warmupのどのdispatch中だったか、何回完了したかは確定できない。監督のworker wallは1,111 ms、停止ラッチから退出は50 ms。

| commitの照合（B） | HIP-5C-1 | HIP-5C-2B-R1 |
|---|---:|---:|
| 初回commit | 10,606,206,976 | 9,176,363,008 |
| 許容増加量 | 1,526,219,048 | 1,577,607,464 |
| 停止条件に使う境界値（超えた場合に停止） | 12,132,426,024 | 10,753,970,472 |
| 有効フレームの最大commit | 11,938,390,016 | 10,154,266,624 |
| 有効フレームの最大増加 | 1,332,183,040 | 977,903,616 |
| 有効フレーム最大時点の上限までの余裕 | 194,036,008（約185.0 MiB） | 599,703,848（超過を検知する前の値） |
| 終了後のOS commit peak | 12,233,568,256 | 10,786,037,760 |
| 終了後の現在commit | 10,262,499,328 | 8,752,582,656 |

R1の終了後OS peakと境界値の差は32,067,288 B（約30.6 MiB）。これはOSの累積ピークと境界値の差。超過フレームの欠測値には代入できない。実際、C1でも終了後OS peakは境界値を101,142,232 B上回る一方、監督が採取したフレームは上限内で正式PASSした。OS peakの採取タイミングと監督のサンプル時点は異なり、この差でC1の判定を変更する根拠はない。

## B. メモリ計画と確保の照合

| 計画値（B） | HIP-5C-1 | HIP-5C-2B-R1 |
|---|---:|---:|
| device_required | 1,186,283,776 | 1,186,283,776 |
| host_schedules | 4,282,368 | 55,670,784 |
| host_required | 339,935,272 | 391,323,688 |
| commit_charge | 1,526,219,048 | 1,577,607,464 |

- `fixture.cpp` 130–175行では、deviceを128 B整列済みarena 578,814,208 B、map・gather・scatter・F32展開scratchの和137,707,520 B、pool 64 MiB、BLAS 256 MiB、device runtime 128 MiBで計画する。hostはschedule、activation、expert重みチャンク、readback、参照作業、grouping、host runtime 128 MiBの和。reserveはソース上の固定見積りで、現在のWindows/ROCmの各割当量を観測した値は残っていない。固定validator `pp_a0_io.py` 142–170行も同じ式と両2 GiB上限を照合する。
- 1 scheduleはID storage 2,097,152 B、ordered IDs 40,960 B、expert counts 2,048 B、見積もり余白1,024 Bで2,141,184 B。計時opが2→26に増えた分の51,388,416 Bは、`host_schedules`・`host_required`・`commit_charge`すべてに反映済み。workerはbackend setup前にroutesとactivationを作り、GPU arenaとグラフを1回確保し、計時ループ内では同一tensorを使ってID upload・同期・computeを反復する（`gpu.cpp` 259–345行）。replayに最後のrouteを使用する。計時ログベクターのreserveは件数依存（`op_time`の3個の8 B項目で、24要素分の生領域は576 B）。C++ allocatorの実commit、内部ベクターの容量、BLAS workspace等の個別実測は欠測。op数に比例する新たなGPU arenaや未計上の大きな反復確保は、対象workerソースからは確認できなかった。
- 計測開始付近のWDDM Dedicatedの増加は**両runで1,030,320,128 B**。Shared増加はC1で16,375,808 B、R1で15,392,768 B。ROCm/rocBLASの初回computeやGPU/UMA backingに伴うcommitは時系列上の候補。R1のprobe採取は計測前の1点で、probe側local usage 158,273,536 BとHIP free 115,659,599,872 Bは停止時のworker値ではない。WDDMのDedicated/Shared、プロセスPrivate、システムcommitは測定範囲が異なり、差し引きで増加分を帰属できない。

## C. 安全上限と原因判定

`supervisor.py` 38行の `device_required + host_required` が増加上限。正式runでは `run_pp.py` 962行がその値をNativeRamに渡し、`GetPerformanceInfo` の初回システムcommitを基準にする（562–575、663–685行付近）。超過時に値を含むフレームが `monitor_stop` に置き換わる。workerのPrivate/Working Setにも別のプロセス上限があるが、今回のラッチ理由はnative RAMのシステム増加チェックだった。

| 仮説 | 証跡からの判定 |
|---|---|
| 実際の資源不足 | 有効フレームの最低空きRAMは26,602,201,088 B、最低commit余裕は126,905,958,400 B。開始時のRAM／commit余裕16 GiB以上、GPU budget−usageとHIP freeのadmissionは成立。実行中のRAM／commit余裕4 GiBまたはGPU budgetの停止理由は記録されていない。停止フレームの空きRAM・GPU瞬間値は未観測。 |
| workerまたは監督プロセスの異常増加 | R1のworker Private最大191,139,840 B、Working Set最大176,046,080 B。supervisor Privateは29,016,064～29,126,656 B付近で推移。採取された両系列に、システムcommit増加を単独で説明する変化は見当たらない。未採取の瞬間ピークやドライバ・カーネル部分は帰属不能。 |
| メモリ計画の不足 | schedule増分は既に計上。runtime・pool・BLAS reserveの実測不足は否定しきれないが、どの項目を何B変えるべきかを裏付ける資料はない。手入力でplanや上限を上書きするとvalidatorとの契約が崩れる。 |
| OS全体の一時的なcommit増加 | システム合計が上限を超えたことと、終了後に現在commitが8,752,582,656 Bになったことを確認。増加中のOSサービス、ROCm、UMA、その他の寄与は区別できない。Windows Updateとの因果関係は未確定。 |

総合判定は**システムcommitの一時的な上限超過、内訳は証跡不足により帰属不能**。既存監視の周期では瞬間最大値を取り逃がし得る。終了後の単点が改善していても、R1の正式回復0点、P-MODE終了監査未成立、両lock残存、終端未成立はそのまま保全する。

## D. 対策の比較と推奨

| 案 | 変更・再適格化 | 実機起動と比較への影響 | 判断 |
|---|---|---|---|
| 1. 条件を維持して1回だけ再開 | ソース変更なし。最新boot・binding・イベント・負荷・pinを確認。B3-2は同boot・binding・証跡の鮮度・承認範囲が成立時のみ再利用。成立しなければ既存3起動を別途承認。新capsuleの正式checkは必須。 | 最初は正式1プロセス。全監査PASS後だけ残り2プロセスを順次判断。同条件のため採用契約と比較可能性を維持。再発した時点で停止。 | **推奨。** 開始前は静止状態を確認し、基準commitを人為的に上げる操作やしきい値緩和を行わない。 |
| 2. メモリ計画の限定修正 | 帰属と増加の根拠が得られた場合に限り、該当plan項目と固定validatorを整合して変更。必要な再ビルド・再pin・影響範囲のオフラインと実機適格化を別承認。 | 最小でも新しい検証runと正式3プロセス。バイナリ・監督の変更範囲によって既存基準との比較に再確認が必要。 | 今は数量・帰属の根拠がなく採用しない。 |
| 3. 超過時のRAM実測値の保存 | 同じ取得フレームの `capture/commit/limit/available` と基準・上限を、停止通知の有界な診断項目として保全する案。停止条件、順序、ラッチ、回復は変更しない。pin更新と超過・欠測・キュー満杯・終了競合時のオフライン回帰および影響範囲の適格化が必要。 | オフライン検証はGPU 0。再発時に診断1回を別承認。正式採用は固定改版の再適格化と正式条件の成立が必要。 | 案1で同じ停止が再発した場合の次候補。超過値の保全は進むが、取得先は依然OS合計で、配分の特定には別証跡が要る。 |
| 4. 単発条件との限定比較 | ソース変更なし。warmup 0／samples 1の別capsuleを同bootで正式checkし、診断として別承認。 | 追加1プロセス。上限も51,388,416 B小さくなるため、可否の差だけで反復数が原因とは判断できない。単発値は定常60サンプルへ加えない。 | 案1の前には実施しない。原因仮説を絞った後に必要な場合のみ。 |

### 再開時の承認と既存手順

1. **別の再開工程として承認を得る。** 読み取り確認・追加イベントの個別処置、必要なB3-2の再取得、正式check用のbindingとカーソル、承認済みcapsuleによる最初の1起動を既存の手順で記録する。正式checkがPASSし、直前の新規差分・更新負荷・競合・RAM／commit・GPU・P-MODEが契約を満たす場合だけ起動する。
2. R1 root `C:\llama-build\automation\d53c2br1\pp1-s74529-a48943` の両lockと原本を保持する。固定 `run_pp.py recover` は読み取り専用の照合に用い、終了状態、PID＋作成時刻、他プロセスの占有、両lockの帰属を確認する。所有者や安全状態の未確定時はHOLD。旧HOLD rootを再利用せず、既存のR2F-B-R1でR2Eの旧HOLDを保全した手順と同様に、新規run IDと未使用の隔離rootを使う。connectorは同じrootの出力やadmission/connection lockの存在を入場前に拒否する（`connect.py` 763–771行付近）。新規rootは稼働中プロセスの確認を代替しない。
3. 1プロセスの正式数値照合・イベント・lease・回復3点・内部census・終端ハッシュ・新規runの両lock解放を確認後に、残り2プロセスを元の許可範囲で順次判断する。HOLD・異常・監視欠測時は後続起動を行わず、再発時には案3の限定診断を運用者判断に付す。

今回のオフライン調査ではSSH/SCP、EVO-X2操作、GPU起動、再試行、新規ビルド、コード・上限・イベント分類・lockの変更、GitHub commit/push、2C着手はいずれも0。R1のB3-2 3起動PASS、正式check PASS、固定53ファイル照合、承認済みのイベント1,121件、正式起動1回、採用steady 0/60、HOLDと原本をそのまま保持した。R1終了時点の週間枠45%、R1消費4ポイント、当日の2B開始から累積8ポイントは運用者提示値として記録した。
