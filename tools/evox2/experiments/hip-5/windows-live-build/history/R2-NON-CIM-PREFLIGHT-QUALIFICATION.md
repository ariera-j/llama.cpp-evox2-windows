# 非 CIM 取得の適格化

| 経路 | 経過 | 判定と実測 |
|---|---:|---|
| Control\Video の直下 0000 | 81 ms | PASS。Radeon 8060S 1件、32.0.32029.2010、2026-11-18、UMA 103,079,215,104 B |
| HIP-I3 SetupAPI DIGCF_PRESENT | 124 ms | PASS。現在の AMD PCI instance 1件と Remote Display 1件。AMD は PCI bus 197、device 0、function 0 |
| SetupAPI が指す固定 class キーの LiteralPath | 49 ms | PASS。PCI MatchingDeviceId、Radeon 名、driver 版・日付および UMA 96 GiB を照合 |
| Get-Process | 21 ms | PASS。基本の競合プロセス0件 |
| HIP-I3 native process identity | 3,254 ms | HOLD。通常走査では対象 171 プロセス中 interpreter 2件（当工程の PowerShell と Python reader）を PID/FILETIME/PPID/パス・コマンドで識別。CPU 試験子の対照で identity gate が HOLD |
| 固定名 named event と固定 lock path | 20 ms | PASS。named event 3名を照会し出現0、確認対象の lock 0件 |

SetupAPI の PCI device は VEN_1002 / DEV_1586 / SUBSYS_801D2014 / REV_C1。これを根拠に現在の Radeon と固定キーを結び付けた。Control\Video の記録も一致した。DXGI、HIP、WDDM 間の現 boot binding は B3-1 に残る。GPU API は呼び出していない。

試験子 PID 17364 は snapshot に出現し、親 PID 3208。reader 内の単一条件が PID、Creation FILETIME の採取開始時刻との比較、native PPID を一括評価して拒否した。どの比較が失敗したかは未確定。試験子は exit 0、終了後 snapshot から消えた。B1b の前に、基準時刻・実測 Creation FILETIME・snapshot/native PPID を個別記録する限定変更をレビューする。直後に起動した子と既存 GetSystemTimeAsFileTime の時刻粒度の差は調査候補。実機再試行は実施していない。

B1a の取得候補、差分、PS5.1 parser 出力、原 stderr/stdout、判定 JSON を同梱。B1b の全体 preflight は B1a-2 の適格化後に行う。旧 preflight の boot、P-MODE Method 2、RAM/commit、イベント、固定 SHA・SDK ゲートは次工程で再確認する。 [判定 JSON](evidence/b1a-decision.json) · [限定試験の差分](evidence/r1-preflight-to-r2-b1a.diff)
