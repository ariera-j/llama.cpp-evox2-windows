# B3-2 限定反復案（運用者承認待ち）

Phase 1と同一の検証済みEXE・3 DLLを使い、同じboot bindingで無worker・最大5回。定常目標は起動間隔1,400 ms。全試行は最初の起動から10秒以内、各回は最大3秒で、前回のexit・元handle解放・PID不在を確定してから次回へ進む。重なりと追い付き起動を避け、予定時刻までに前回の解放が確定しなければ停止する。最後のprobe解放後は最大30秒で3連続の回復を確認し、末尾を閉じる。反復10秒と回復30秒は今回提示する上限で、事前・事後の固定診断を別途記録する。

- 各回のQPC軸で予定、起動、capture、受信、終了と解放を記録。間隔、所要時間、観測負荷、欠測、DXGI LOCAL budget/usage、HIP free、PDHの同一LUID Dedicated/Shared、RAM・commit、PID/Creation FILETIME、実効DLLを採取する。GPUとホストの合成時刻差1,000 ms以内、GPU freshnessは設計値4.5秒以内を測定し、presence／RAMは既存の1秒契約を維持する。反復に必要な観測経路と採時を事前に固定する。
- 開始前に現boot binding、Performance / Method 2、RAM・commit各16 GiB以上、競合・named event・lockなし、イベント読取り可を確認する。boot変更、P-MODE変化、LUID/BDF/ノードやDLLの不一致、空きRAM 4 GiB床、commit不足、欠測・時刻逆転・鮮度切れ、APIエラー、期限超過、停止・解放不明、新規重大または未分類イベントで中断しHOLD。自動再接続・再実行は0回。
- 回復は解放後30秒内、2.5秒以上離れた3連続。RAM・commit余裕各16 GiB以上、Dedicated/Shared各baseline +128 MiB以内、競合・残留なし。末尾のpresence captureを最後のRAM・GPU capture以降に置き、イベント末尾まで確認する。
- D3D12/HIPの内部初期化を含む。明示GPU buffer割当、GPU演算、PP-A0、モデルロードは承認案の対象外。B3-2自体もR6では0回。
