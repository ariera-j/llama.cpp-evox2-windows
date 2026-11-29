# HIP-I3-B1-1 独立レビュー指摘対応

**実モデルロードは HOLD。** B1 の driver・allocator・安全条件・ABI は同じソースのまま維持した。固定 main は `0a5fa586d352a690e45edbc9a5f6f5ce4de298a3`、ソース基準は `ce6ce3646d7da98b028447b8f42697c78f26f897`、製品 SHA は `a650d641ee99198543697e1e3913c593059721f7`。元 ZIP は SHA-256 `5ea9dbc12fd7a6500fc4403b6e6d84ce2a28ac4daefa383996dafbb4a3929636` で、同一バイトを `HIP-I3B1-REVIEW-20261129-original.zip` に保全した。旧マニフェストは `SHA256SUMS.B1-original`。元 ZIP も元の名前のまま保持した。

## High 割当要求と実バッファ

`before_load` を固定 92,951,820,544 B に照合する。none では CPU arena の 521,472,000 B、mmap ではファイル mapping と同容量の CPU mapping wrapper を、ROCm0 arena より前に照合する。個々の前後記録を連続した同一種類・容量の組として消費し、ROCm0 は 128 B の倍数の有効要求に限定する。配置側は buffer ID ごとに共有 arena を一回計上し、root の padded span が arena を埋めることを検査する。

`allocation_requests` は各要求の前後の seq と容量、`observed_buffers` は型別に一意 buffer ID と容量を出力する。これらを buft と容量ごとの件数まで比較する。合計だけを保って容量配分を入れ替える記録は拒否する。同容量パート同士の個体識別は現行ログにはなく、個体対応を主張しない。要求数と列挙容量の相互検証には現行ログで足りると判断し、C++ 記録や ABI の追加は行わなかった。将来個体相関が必要になれば allocator と visitor に同じ診断用の不透明 ID を供給する設計を別途レビューする。

## Medium ログ契約

ログは limits → ready → runtime → 既存8 module → model params → pre-load → GGUF → 実効方式 → tensor 計画 → mapping または arena → upload → 配置 → 解放・終了の順に読み切る。任意の位置への挿入、取り落とし、未知の kind/phase、B1 driver に存在しない経路を拒否する。以下を照合する。

- 外部から渡された承認済み JSON と limits の型込み一致、PID と開始 FILETIME の関連、固定 DLL 名と同一ディレクトリ、HIP version、ROCm0、gfx1151、LUID、単一 node mask と index、要求 mode と caps から得る実効 mode。モデルパスと要求 mode も別入力。CLI は固定参照 JSON の SHA-256 を検査する。
- サンプルごとの HIP status、device status、ordinal、DXGI とホスト計数、予算計算・要求 charge を再検査。採取開始 tick と UTC は前レコードから今回の出力までの範囲とし、採取所要と単調時計の整合を照合する。時計が逆行したログは安全側に拒否する。
- async は ROCm_Host の1 MiB staging 4組が upload 前に必要。同期は最初と既存 loader の staging サイズ更新条件に合う場合に CPU staging を要求する。mmap はファイルと CPU wrapper の前後、および mapped 転送を必要とする。none は GPU tensor を大きい順、CPU 入力を最後に照合する。mmap は CPU wrapper の入力が先。進捗は payload 累計から単精度値を再計算する。
- DLL 実体、OS 監督者、監視・停止イベント、実終了コードは B2 の原ログで確認する。 `checks.lease` は driver が見た結果であり、外部監督状態を独立に証明しない。 `PLACEMENT_PASS` はログと承認条件の整合。B2 の総合ロード PASS は外部監督、イベント、資源回復、原ログの照合を含む。

## 条件差と未確定予算

`--no-host` と `--repack` を含む通常版の比較条件を引き継ぎ文書に追加した。診断派生版で得た結果は通常版ロード成功の証拠にしない。物理増分の上界が未確定なら要求全量で評価する。過去の空き約24.97 GiB では 92,951,820,544 B の arena を拒否する。BIOS UMA 値のみ、Vulkan のみ、無負荷 pre-audit のみでは物理増分上界を承認できない。根拠が揃わない場合は HOLD。限定割当試験は別承認候補として残した。 [B2 引き継ぎ](B2-HANDOFF.md) · [承認計画](APPROVAL.md)

## 再検証

既存23テストを維持。指摘された4異常はすべて REJECT。async staging、none 同期、mmap、AUTO の合成正例、分割、時刻、設定・識別子、欠落、順序、破損、全量課金を確認する新規12テストを追加した。全35件に静的3件を含む。mmap は合成ログによる判定のみ。Windows C++ の configure・ビルド、DLL ABI・export、実メモリ取得、実機故障注入、監督・復帰、モデルロードは未実施。

作業時間は 2026-11-29 21:12 頃から 21:20 頃 JST の約8分。実機 SSH・SCP・追加承認要求・並列エージェント起動は各0回。
