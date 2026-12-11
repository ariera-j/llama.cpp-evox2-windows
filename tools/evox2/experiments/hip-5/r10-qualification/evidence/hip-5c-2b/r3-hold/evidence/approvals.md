# 承認記録

運用者は「個別処置・資格再利用・正式checkを承認する」と回答。R1の承認済み1,121件にR3の追加差分を接続。System 74530／74533のTime-Service、74531／74532のWindows Terminalハイブ、Application 48944／48947のVSSについて既存分類を維持した個別処置をR3開始前に適用。Application 48945／48946は既存許可条件に一致。承認済みカーソルはSystem 74533／Application 48947。

現boot 74315／FILETIME 134414579665000000／LUID d880／PCI 0000:c5:00.0／Performance。R1のB3-2原本（3起動PASS）と現在のbinding、P-MODE、読取専用GPU-host、pin、競合状態を照合し、承認範囲内で再利用。R3でのB3-2 probe再起動は0。第1プロセスのWindows正式checkはexit 0。

- 「第1プロセスの正式起動を1回承認する」を取得。capsule SHA-256 `e115da3f0fbac97541c4c1d4e2ea93e488ffb6b3b1171be2eb6100642614941e`。正式checkと直前確認成立後の1起動で全監査PASS。
- 「残り2プロセスの順次実行を承認する」を取得。各回の正式check・直前安全確認と前runの全監査PASSが条件。第2のWindows正式checkと直前確認は成立し、launcherを1回起動した。P-MODE観測によるHOLDで第2 workerは未起動。第3のcheck・起動は実施していない。
