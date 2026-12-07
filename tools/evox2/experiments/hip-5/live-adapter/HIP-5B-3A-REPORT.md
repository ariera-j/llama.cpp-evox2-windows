# HIP-5B-3A PP-A0 live 観測接続レビュー

ThinkPad上で PP-A0 専用接続、常駐 presence、GPU・実効 DLL の変換、回復末尾の接続を作成した。オフライン試験は **R1 76 PASS・1 SKIP、新規 19 PASS**。Windows live 採用判定は HOLD。既存 Windows 公式判定 **14 PASS・0 FAIL・1 HOLD・5 SKIP** と cold presence の HOLD を継承する。実機観測、GPU API、GPU 割当または演算、configure/build、GitHub 書込み、EVO-X2 SSH/SCP は各 0 件。HIP-5B-3B は別工程。

| 基準 | 照合 |
|---|---|
| GitHub main | `3a49cad66f5e74b0e0199a852da879e1cff8504e`。refs と隔離 clone HEAD が一致。checkout はクリーン |
| HIP-2/3 累積 | `ce6ce3646d7da98b028447b8f42697c78f26f897`。公開 ref 照合 |
| 固定製品 | `a650d641ee99198543697e1e3913c593059721f7`。公開 ref 照合 |
| HIP-5 公開版 | SHA256SUMS 自体は `68999644ff6075b8a139203d8a5f685249f2df8c4f85e279731f57522a7fb2fb`。102/102 一致、`results/public-integrity.log` |

## 実装差分

- `live/Observe-PpPresence.ps1` は R1 `Read-PpPresence.ps1` の QPC、プロセス列挙、OpenEventW を常駐化。独立した module census 用 PS プロセスも同じスクリプトで起動する。取得時間、受信遅延、実間隔、age を別々に記録する。cold 327–347 ms、返却時 age 最大 160 ms、native RAM の250 ms設定と実測256–263 msは旧工程の測定値。
- `live/Read-PpGpuHost.ps1` は C3 の boot・P-MODE・WDDM 取得を使用。HIP-I3 B1-2C read-only EXE をそのままアダプターへ接続する。GPU source span は暫定 1,000 ms、予定間隔 1,400 ms。Windows で取得・時刻・負荷の実測が必要。
- `live/adapters.py` と `live/connect.py` は source brackets と binding、外部観測と native RAM、実効 module と capsule の接続を担当。R1 と PP-A0 GPU worker は未変更。R1 の回復を接続側で代行せず、同じ監督の journal を使う。短命 worker で module 証跡が欠ける場合は HOLD。
- `live/transport.py` はローカル pipe を有界化。観測元停止と lease を別検査し、raw データと producer の終了記録を保持する。履歴 `history/2a` は実行対象外。R1 同梱の監査修正済み `pp_a0_io.py` を使用し、原版への patch 適用結果とのバイト一致を検証した。
- R1 外からは native RAM の採取と inbox 到着の間を原子的には観測できない。取り込まれた新しい RAM に最終 presence が追い越された場合は R1 が HOLD。すべての採取済みネイティブ観測を closure に含める必要がある場合の最小差分案を設計書に残した。

## 検証結果

| 検査 | 結果 |
|---|---|
| R1 旧回帰 | 54 PASS・1 SKIP。非公開イベント XML 依存 SKIP を維持 |
| R1 回復修正 | 22 PASS。回復 CSV は公開版とバイト一致 |
| R1 補助 | 12 PASS。無害な子の正常 PASS、pipe EOF の期待 HOLD、PID 解放を再確認。保存 RAM replay の比較 JSON はバイト一致 |
| 接続回帰 | 19 テスト PASS。サブケースに GPU の混在、adapter/boot/segment、pin と module、PID/FILETIME、producer/pipe、lease、回復末尾を含む |
| Windows | PS5.1 parser と native API、新規 observer/producer の実周期、実GPU・boot binding・実効DLL実測、同名別 PID、実アクセス拒否、PP-A0 build と ABI、GPU数値・割当・実メモリ量・性能は未実行 |

生の試験結果は `results/`。CPU回帰は先行工程の CPU 専用バイナリを照合して再利用した。本工程でビルドは行っていない。設計で決めた追加の受信上限、GPU 集約幅、必要画像と取得位相は [LIVE-ADAPTER-DESIGN.md](LIVE-ADAPTER-DESIGN.md)。部品の適格化範囲は [OBSERVER-REUSE-MANIFEST.tsv](OBSERVER-REUSE-MANIFEST.tsv)。停止条件とWindows手順は [HIP-5B-3B-WINDOWS-PLAN.md](HIP-5B-3B-WINDOWS-PLAN.md)。

[固定 main と公開文書](https://github.com/ariera-j/llama.cpp-evox2-windows/tree/3a49cad66f5e74b0e0199a852da879e1cff8504e/tools/evox2/experiments/hip-5)
