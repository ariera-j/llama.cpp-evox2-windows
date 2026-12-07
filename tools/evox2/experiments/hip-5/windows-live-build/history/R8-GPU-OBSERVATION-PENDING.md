# GPU観測の残作業

| 項目 | R8判定 |
|---|---|
| PID解放補助 | release_check.py、R7からの差分とCPU対照用ハーネスを作成。モック6件PASS |
| Windows CPU子対照 | SKIP。ビルドタイムアウト後にビルド用PowerShellの生存を確認 |
| host温間取得 | SKIP。無probeで最大5要求の採時ハーネスを作成。実測はR7の事前値2,335 ms（PDH 1,120 ms）のみ |
| B3-2・B4 | SKIP。Windowsのrelease確認とhost合成幅が未適格化 |

補助ハーネスは元handleのシグナル、OpenProcessの戻りとWin32 error、再取得したPIDのFILETIMEとシグナル、非CIM snapshotを記録する。同一FILETIMEで終了シグナル済みのオブジェクトには期限内で再確認を行う。生存した元PID、PID再利用、アクセス拒否はHOLD。再取得handleはfinallyで閉じる。反復正常経路の待機はRAM・presenceをpollし、probe期限・次回予定時刻・全体期限の最短で止める。Windows実測は行っていない。 [限定差分](release-limited.patch) · [モック結果](evidence/release-mocks.log)

host readerの採時差分は最初のboot、P-MODE、Get-Counter、末尾bootを同じQPC軸に記録する。R7と同じ取得前capture、UTC/QPC bracket、P-MODE、boot、PDH instance照合、freshnessを使用する。idleと要求中の終了を別々に記録し、既存1秒のowned observer停止待ちを用いる。Windows側への配置・実行は行っていない。 [採時差分](evidence/host-timing.diff)

既存の Monitor-LlamaProcess.ps1 とHIP-I3/C3の固定readerは Get-Counter を使用している。確認した範囲で、同じWDDM adapterカウンターを低遅延で読み、既存の採時契約を維持できる検証済み常駐PDH部品は見つからなかった。温間でも1,000 msを超える場合は、同じ2カウンターを常駐PDH queryに登録して再利用する限定案を検討する。時刻を再定義せず、既存のboot・P-MODE・adapter・freshness・欠測基準を保持したままWindowsで適格化する。新しいPDH実装は未作成。
