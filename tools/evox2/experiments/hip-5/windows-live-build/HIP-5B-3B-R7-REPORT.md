# HIP-5B-3B-R7

**B3-2は1回目でHOLD。GPU read-only probeは1回起動、合成フレームの適格化は0件。B4・B5・B6はSKIP。**

| 工程 | 判定 | 結果 |
|---|---|---|
| 基準照合 | PASS | GitHub 3 ref、R6 ZIPとSHA256SUMS自身、収録126ファイル、3A-R1 ZIPと内部SHAを照合 |
| B2・B3-1 | R6結果を再利用 | B2限定PASS、B3-1単発PASS。B2再試験0回 |
| 非CIM preflight | PASS | 新規 `C:\llama-build\automation\d53r7a` の reader、Python、PowerShell、runtime配置を照合。現boot、Performance、RAM/commit、競合、named event、lock、両イベントcursor、Radeon／driver／UMA、SDKを確認 |
| B3-2 | HOLD | 1回目の元handleでexit 0とCreation FILETIME一致を確認。handle閉鎖直後のPID不在チェックがfalse。2回目以降は起動せず、合成幅・継続鮮度・回復3連続は未適格化 |
| B4 | SKIP | B3-2 HOLDで停止。R1 live接続、CPU試験子、100 ms同期上限・high-water・末尾順序・lease/EOF・lockのR7実機適格化は未実行 |
| B5・B6 | SKIP | 実効module、runtime 261項目、ABI、独立EXEのdry-run／コンパイル・リンクは未実施 |

## B3-2 実機証跡

boot FILETIME `134409943465000000`（RecordID 71899）、Performance / Method ID 2。DXGI `luid_0x00000000_0x0000d86c`、WDDM／SetupAPI `0000:c5:00.0`、WDDM物理adapter 1、D3D12 node 1。Phase 1の原stdoutも同じLUID／HIP BDF。EXEと3 DLLのコピー前後SHAを照合した。 [固定binding](evidence/B3-2/binding.json) · [pin](evidence/B3-2/pins.json) · [preflight](evidence/Preflight/decision.json)

probe PID 6712、Creation FILETIME `134410368765453640`。起動記録からrelease判定まで311 ms。probe自身の `qualification_ok` はtrue。DXGI local budget 119,080,601,600 B、usage 158,273,536 B、HIP free 115,659,599,872 B。元handleのexit確認は成功し、強制停止なし。閉鎖直後の `OpenProcess` ベースの確認は `absent=false` を返した。今回の補助ハーネスは、その読取りの戻り値・Win32 error番号・開けた場合のCreation FILETIMEとsignal状態を保存していない。この記録だけでは直後の状態を特定できない。 [probe原stdout](evidence/B3-2/probe-1.stdout) · [release原記録](evidence/B3-2/probe-1-release.json) · [QPC時系列](evidence/B3-2/timeline.jsonl)

GPU host readerは2件目の要求途中で停止処理へ入り、EOF後1秒の待機を超えたため元handleで強制終了した。終了は確認済みで、応答は1件目の事前計測のみ。事前のhost取得区間は2,335 ms、うちPDH区間は1,120 ms。事前値は反復時の合成幅を証明するデータに含めない。常駐presenceと両イベントreaderはexit 0、handle閉鎖、PID不在。 [GPU host原stdout](evidence/B3-2/gpu-host.stdout) · [GPU host終了](evidence/B3-2/gpu-host-release.json)

開始直前／停止後の空きRAMは27,512,840,192／27,524,702,208 B、commit使用は8,224,333,824／8,210,718,720 B、commit上限は137,060,225,024 B。native RAM 13点の最低空きは27,335,163,904 B。終了後のプロセス名、named event、lock確認はclean。System/Application cursorは各72159/47201で同値。試験前と試験中の原イベント差分は両チャネルとも0件。停止後の監査は成立し、GPU回復3連続は未実施。 [停止後監査](evidence/B3-2/after.json) · [原判定](evidence/B3-2/decision.json)

## 停止点

B3-2の残り4回とB4以降は起動していない。実機再試行0回。PP-A0実行、モデルロード、明示GPU割当・演算、製品・h3n再ビルド、GitHub書込み、権限・設定変更は各0回。D3D12/HIPの内部初期化を含む既存read-only probeのみを1回実行した。 [コマンドと回数](COMMANDS.md) · [再開前の検討事項](BACKLOG-DELTA.md) · [3C候補](3C-PILOT-PENDING.md)
