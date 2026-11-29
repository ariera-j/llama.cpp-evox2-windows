# HIP-I3-B2-1 独立レビュー指摘対応

**実モデルロードはHOLD。B2-1の独立レビュー待ち。**

## 1. 実子mockの再現性

元の49テストはテスト名ごと維持した。状態機械の仮想tick試験はready 300 ms、heartbeat 700 ms、wall 3,000 msの境界を維持。OSの実子を使うLinux合成fixtureをready 5,000 ms、heartbeat 6,500 ms、wall 12,000 ms、上流lease 1,600 ms、grace 700 msに分離。合成fixtureの一時コピーに1,100 msの起動遅延を追加し、1回の起動と監査でMOCK_PASSを確認した。これらは実機用の値ではない。実行時の承認範囲、タイマー上限、RAM・commit・budget条件は保持した。

EOF、lease失効、hangは監督のrunningと、ダミーがstartを実際に受領した出力を確認してから注入する。上流lease未取得の試験ではchild生成なしを別判定。正常完了でMOCK_PASSと両端ハッシュを確認した後に、欠落、JSONL破損、実終了とdriver_endの不一致を注入する。失敗時は停止理由を含む監督台帳とchildのログを表示する。実行の自動再試行は無い。

## 2. 回収ログの監視値

監督と独立判定器が純粋な `validate_sample` を共有する。RAM・通常監視・ADLX全てで厳密キー、unsigned整数、utilization 0〜100、capture tickと受領tick、単調な更新を確認する。既存sampleの期限を更新前の値で判定し、期限切れと同時またはその後の新しい値は復活に使えない。独立レビューのADLX異常を含め、余分なキー、RAM・通常監視のキー欠落、範囲外、NaN/Inf、bool、未来capture、途中欠測を追加した。B1がPLACEMENT_PASSを返す1,124,580 msのdriverログはB2で引き続き900,000 ms超過としてFAIL。B1-1のC++・ABI・audit・referenceは同じバイトを使った。

## 3. 非モデル範囲とWindows試験準備

`NON_MODEL_PASS` と `MOCK_PASS` は回収台帳の `monitor_source=synthetic` を必須とし、結果にも監督試験の範囲を記録する。pre-auditはHOLDの独立モード。独立レビューと承認後、既存CPython・ACLを確認し、診断ビルドより先にWindowsの通常dummy、EOF、lease、grace、全切断を確かめる。

通常経路は `behavior=normal`。別のダミー専用一回承認、スキーマ、PowerShell入口、controllerを追加した。fault scopeは固定dummyと承認された一つのケースに限定する。全切断ではcontrollerが自身のローカルSSHだけを閉じ、後続の自動接続をしない。停止済み原ログのハッシュは実機側に残す。実行結果が未確認ならUNCONFIRMEDのまま運用者の確認を待つ。Windowsネイティブの実行、PowerShell 5.1/OpenSSH/SCP、標準ライブ監視の動作とB1実起動配線は未検証。[試験計画](WINDOWS-NON-MODEL-TEST-PLAN.md)

## 照合と結果

- 固定B2 ZIP、21対象ファイル、マニフェスト本体を照合し、ZIPとマニフェストを別名保存。元ZIPは元の名前でも保持。
- B2 Python **57 PASS・1 SKIP**。SKIPは別承認のWindowsネイティブイベント試験。B1-1は **32 PASS・3 SKIP**。SKIPはpatched sourceを要する静的検査。
- Linux PowerShell 7.4.11で3ファイルの構文とUTF-8 BOMを確認し、予約変数の使用が無いことを検査した。Python ASTと両JSON schemaを検査。controller、通常PowerShell、supervisorのmodel実行入口はオフラインで終了3のHOLD。
- 全量課金と4 GiB床は維持。固定arena 92,951,820,544 Bを前回参考空き24.97 GiBに収める条件は成立しない。上界、停止余裕、実機ライブ監視、実モデルの一回承認が未確定。
