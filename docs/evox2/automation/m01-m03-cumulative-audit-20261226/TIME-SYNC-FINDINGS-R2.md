# Windows 時刻同期 調査記録（R2 継続・更新版）

- **更新日**: `2026-12-26T02:15Z`（`11:15 JST`）
- **実施制約**: 強制時刻同期（`w32tm /resync`）、サービス再起動、同期周期・設定変更は **0 件**。

## 1. R1 確認済み事項の維持

1. **`VMICTimeProvider` 停止（`Microsoft-Windows-Time-Service` ID `158`, Level 4）** と **NTP 同期未完了（`Local CMOS Clock` 滞留）** は別問題として分離済み。
   - `VMICTimeProvider` 停止は非 Hyper-V ゲスト環境（物理機 EVO-X2）での既定動作。
   - NTP 側は `NtpClient Enabled=1`、`Type=NTP`、`NtpServer=time.windows.com,0x9`、`SpecialPollInterval=16384` 秒（4 時間 33 分 4 秒）。`time.windows.com` へ到達し Event `37` を受信しているが、1 回目 Event `37` から 4 時間 33 分後に 2 回目を受信できた日のみ Event `35` ＋ `Kernel-General 1` 同期が成立していた。
2. **直近の同期完了**: `LastKnownGoodTime` = `2026-12-21T11:06:45.181550Z`（`2026-12-21 20:06:45 JST`）。
3. **過去ドリフト率（`Kernel-General 1` 実績）**: `-19.68 s`, `-7.73 s`, `-6.25 s`, `-4.68 s`, `-8.23 s`（約 `+2.87〜+6.05 秒/日` 進み）。
4. **対 ThinkPad 相対時刻差（R1 観測）**: 約 **`+10.5〜+11.3 秒`**（EVO-X2 進み）。ThinkPad 側の NTP 同期状態は sandbox 制約で未確認のため、絶対 UTC 誤差ではなく相対差として扱う。

## 2. R2 調査期間中の観測（`01:47Z〜02:15Z`）

- **同期イベント発生の有無**: R2 増分（`System 80683–80684`）はいずれも `Time-Service 158`（`VMICTimeProvider`）であり、**Event `35`（NTP 同期成立）および `Kernel-General 1`（時刻ステップ）は発生していない**。
- **予測ポーリング時刻の扱い**: 本日 `00:58:28Z` の Event `37`（`80680`）に `16,384` 秒を加えた **`2026-12-26T05:31:32Z`（`14:31:32 JST` 付近）** はあくまで推定上の次期ポーリング時刻であり、**同期成立や補正発生の確定時刻ではない**。

## 3. 後続 GPU 計測への引き継ぎ

- 計測中の突発的な負方向時刻ステップ（`-10〜-20 秒` 級）は、イベント監査 HOLD や壁時計タイムスタンプ突合への影響リスクがある。
- **後続の有人 GPU 計測前に、運用者権限で `w32tm /query /status`、直近 Event `35`・`Kernel-General 1`、および対 ThinkPad 時刻差を再確認すること。**
- 改善候補 `BL-TIME-01〜03` は [BACKLOG-CANDIDATES.md](BACKLOG-CANDIDATES.md) へ集約している（年明け以降の別承認タスク）。
