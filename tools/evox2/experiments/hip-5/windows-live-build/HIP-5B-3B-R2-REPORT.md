# HIP-5B-3B-R2

**B1a-2 の CPU 試験子で HOLD。** 非 CIM で現在の Radeon 8060S、32.0.32029.2010、UMA 96 GiB を確認できた。Native process reader の無害な試験子は同一性判定が HOLD。子は exit 0 で解放され、終了後の snapshot に残っていなかった。B1b と B1c、stage 作成・転送、B2～B6 は未実施。 [経路別結果](NON-CIM-PREFLIGHT-QUALIFICATION.md)

B0 は旧3B が使用した実行入力とのバイト一致を確認し、R1 76 PASS / 1 SKIP、接続 41 PASS、補助 12 PASS を再利用。入力レビュー ZIP は 47/47、54/54、16/16 項目を照合し、GitHub の固定3 ref と実機の固定文書15 blob を確認した。今回の process classifier オフライン試験は 8 PASS。初回オフライン試験の模擬 PowerShell パス型を既存 reader に合わせて修正してから再実行した。

既存の平文 stdin 起動に戻し、保存した PS の UTF-8 単一 BOM と送信した BOM なし本文の対応を確認。Windows PowerShell 5.1 parser と受信本文 SHA-256 の照合は成功。原 stderr は既知 OpenSSH 鍵交換警告のみ。起動時の PowerShell エラーは0件、判定 JSON の gate=false と SSH 終了値23が一致した。

SSH 1件、SCP 0件、同一条件実機再試行0件。手動承認要求は共有配置1件、GPU 反復0件。GPU probe、PP-A0 GPU 演算、明示 GPU 割当、モデルロード、GitHub 書き込みは各0件。3C へ移行していない。元3B、R1、先行2Bの記録を保持した。
