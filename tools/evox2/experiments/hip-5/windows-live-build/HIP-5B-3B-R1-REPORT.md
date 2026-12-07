# HIP-5B-3B-R1 preflight 再開

**B1 HOLD。** ディスプレイドライバー照会とプロセス照会がともにタイムアウトした。保存判定 JSON は gate=false、SSH 終了コード23。stage 作成・転送、observer、GPU probe、ビルドには進んでいない。 [判定 JSON](evidence/b1-decision.json) · [原 stdout](evidence/b1.stdout) · [原 stderr](evidence/b1.stderr)

| 工程 | 判定 | 検証結果 |
|---|---|---|
| B0 | PASS・再利用 | 固定3 ref を照合。元3A-R1 は47/47、旧3B HOLD は54/54項目が一致。前回実行入力と今回3A-R1の展開内容は同一。R1 76 PASS / 1 SKIP、接続41 PASS、補助12 PASS、構文・BOM検査の先行結果を再利用 |
| B1 | HOLD | 固定文書15 blob、main、h3n HEAD、固定製品 SHA と worktree の clean 状態を確認。両 CIM 照会タイムアウト。UMA・残留プロセス確認は未完了 |
| B2 | SKIP | 常駐 presence、周期、age、欠測、observer 解放は未測定 |
| B3-1 / B3-2 | SKIP | 既存 GPU read-only probe は単発0回、反復0回。現 boot binding、観測負荷、回復未測定 |
| B4 | SKIP | Windows live 接続と native RAM/finish の同期、CPU子と observer の解放・lock 試験は未実施 |
| B5 | SKIP | h3n runtime 261項目の実機 pin、import/export・ABI・census 未実施 |
| B6 | SKIP | 独立 PP-A0 EXE の dry-run、コンパイル・静的検査未実施 |

既存 Win32_VideoController の Name、DriverVersion、DriverDate、PNPDeviceID 取得部分を再利用。照会の operation timeout は先行 PowerShell 実装と同じ3秒。Radeon 8060S の一意性、必須フィールド、固定ドライバー版の照合を gate に入れた。UMA は PCI PNP instance から特定した Radeon のドライバーキーにある HardwareInformation.qwMemorySize を確認する経路とした。このキーへの到達は未確認。 [修正差分](evidence/preflight-r1.diff) · [既存ドライバー取得実装](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3a49cad66f5e74b0e0199a852da879e1cff8504e/tools/evox2/lib/Evox2.Common.psm1) · [既存UMA取得記録](https://github.com/ariera-j/llama.cpp-evox2-windows/blob/3a49cad66f5e74b0e0199a852da879e1cff8504e/docs/evox2/automation/ADRENALIN-UPDATE-COMPARISON-20261126.md)

| 実機 CIM | 経過 | 結果 |
|---|---:|---|
| Win32_VideoController | 3,185 ms | HRESULT 0x40004、結果件数・GPU識別全項目未取得 |
| Win32_Process | 3,017 ms | HRESULT 0x40004、残留照会結果未取得。Get-Process の競合0件だけで安全判定しなかった |

boot RecordID 71899、P-MODE Performance / Method 2、Available RAM 25.90 GiB、commit 余裕 120.20 GiB、System/Application cursor 72154/47152。照会対象の Local named event 2件は不在。Windows 26300.10075、PowerShell 5.1、Python 3.14.9 x64、VC 14.44.35207 と Windows SDK 10.0.26100.0 の配置を確認。SDK・gfx1151・Clang の実効構成は後続検証に残る。 [判定 JSON](evidence/b1-decision.json)

保存 PS ファイルは単一 UTF-8 BOM、送信 stdin は BOM なし ASCII。Windows 側で文書照合と preflight の本文 SHA-256 を確認し、PS5.1 ParseInput を通過した。SSH 外側のコマンドで Stop の引用符がシェルに取られ、起動時 CommandNotFoundException が1件出た。検証済み本文の Stop 設定下で判定 JSON は生成されたが、起動時エラーも HOLD として残した。次回は既存の平文 stdin 起動に戻し、外側の重複代入を削除する。固定 stage への ParseFile は未実施。 [送信照合](evidence/stdin-integrity.tsv) · [原 stderr](evidence/b1.stderr)

SSH 1件、SCP 0件。実機の手動承認要求0件、GPU反復承認要求0件、共有配置の手動承認要求1件。起動時エラー1件、CIM タイムアウト2件、同一条件の再試行0件。旧3B HOLD と 2B の公式 14 PASS / 0 FAIL / 1 HOLD / 5 SKIP を保持した。PP-A0 GPU 演算、明示 GPU 割当、GitHub 書き込みは各0件。3C へは移行していない。
