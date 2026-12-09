# 再開手順

1. 当該 ZIP の SHA256SUMS を検証する。固定 R9 と R11C EXE は起動・再ビルド・再配置の対象外。Windows 候補は C:\llama-build\automation\d53r11d1-c\candidate-source。最終ハッシュは evidence/windows-candidate-final.json。
2. 終端公開時まで lease を拘束し、公開前の期限超過では正式 HOLD と両 lock の保全が成立する設計をレビューする。最終 poll 5099、期限5100、公開直前5100 の故障注入を再現し、公開後の結果回収中の切断、公開と lock 解放の間の障害、lock の一方だけ解放済みのケースを併せて再検証する。
3. 新たな実機試験では、起動直前の機体 boot、保護 EXE、更新、残留、対象ルート、イベントカーソルを確認し、まだ処置していないイベントだけを個別確認する。CPU fixture の承認は GPU 工程に継承しない。HOLD run と両 lock は隔離保全し、後続 run は専用の別ルートを用いる。
4. 無害 CPU 用の adapter と実 SSH 制御は qualification/ を参照。実 cut は、対象 worker が measure 中で PID と FILETIME が一致することを別の読取り専用接続で確認したときに限り、別承認で行う。監視 journal は FileShare.ReadWrite の読取り専用ハンドルで確認する。停止後に回復3点・退出・ローカル保存・両 lock と read-only recover を照合する。実 SSH の control EOF と内部 pipe EOF は分けて記録する。
5. GPU 現 boot 適格化には別承認、画面確認、未処置イベント、P-MODE/idle PDH、承認済みの実効 DLL pin が必要。無害 census は製品閉包の評価に使用しない。その後に別承認で small-2-valid を1回だけ検討する。HIP-5C はさらに別工程。
