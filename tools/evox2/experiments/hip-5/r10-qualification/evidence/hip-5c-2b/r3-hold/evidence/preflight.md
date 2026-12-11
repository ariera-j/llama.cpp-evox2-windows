# R3の再開前確認

- GitHub mainは `b22116588463ac76ea1238bfc5cfa5ba7a162802`、treeは `819ddb538288fdcd4434410402f49893efe3889a`。実機 `origin/main` 一致、作業ツリーclean。R2レビューZIPの外側SHA-256 `ce3ac6633d02261c712d1511c8f1d31e9d8f34b3dad4fb2d176369cce3d64c62`、CRC、内部6ファイル、内部ハッシュ5件を照合。
- 旧root `C:\llama-build\automation\d53c2br1\pp1-s74529-a48943` のread-only recoverはR1の保存済み出力と一致。旧worker、supervisor、connection owner、GPU-host、P-MODE observerのPIDと作成時刻を保存原本から特定し、現在のPIDはいずれも不在。原本58ファイルがR1終了時の実機ハッシュに一致し、両lockは旧runに帰属。新root `C:\llama-build\automation\d53c2br3`。
- OSはWindows 11 26H2 26300.10251。boot 74315、FILETIME 134414579665000000、LUID `luid_0x00000000_0x0000d880`。Radeon 8060S、PCI 0000:c5:00.0、driver 32.0.32029.2010、UMA 96 GiB。R1固定HIP probeのgfx1151証跡と同じbinding。現時点の独立GPU-host・P-MODE観測および両終了監査PASS。Method ID 2のPerformance。GPU Dedicated 486014976 B、Shared 76115968 B。
- 開始前4観測（20:46:40–20:46:49 JST）のcommitは 8,819,200,000 → 8,845,279,232 → 8,850,698,240 → 8,850,661,376 B。wuauserv停止、コーディネーター安定、競合・再起動待ち・名前付きイベントなし。同区間のカーソルは74533／48947。
- R1終了以降の追加8件を取得。WER 0、既存分類safety_hold 6、allowed_info 2。個別評価と承認を別記。
- 固定53ファイル、WDDM識別ヘルパー2ファイル、新隔離先の候補30ファイルのコピーを照合。R1で固定EXEを使って取得したCPU planとB3-2原本を一致確認のうえ再利用した。memory planはdevice 1,186,283,776 B、host 391,323,688 B、commit charge 1,577,607,464 B。balanced512-fixed、cold 1／warmup 5／steady 20／replay 1、worker上限60秒、PModeTaskLimit 74。
