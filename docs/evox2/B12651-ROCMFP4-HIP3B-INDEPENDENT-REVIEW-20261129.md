# HIP-3B 独立レビュー照合記録

Astra Medium（Codex CLI）とNeon Medium（Antigravity Cloud）は、HIP-3A `3febb7e8929c60703a839a5f38aece85250a560d` に対し、現行構成でビルド前の必須修正なしとしてGOを出した。運用者は両レビューの照合を受けて、HIP-3Cの前に小規模修正を実施することを決めた。両レビューでGPU数値検証は未実施。

| レビュー | Critical / High / Medium / Low | 証拠 |
|---|---:|---|
| Astra Medium | 0 / 1 / 2 / 1 | [原報告書](HIP-3B-INDEPENDENT-REVIEW-20261129.md)。指定SHA-256 `76f2ca83597a9811c994bbefa165d5c260ae20a2199aa9f655f52c2fe81cf6e7` と一致。実機TheRock SDK宣言、固定コード、ホスト比較を確認。 |
| Neon Medium Cloud | 0 / 0 / 3 / 4 | 運用者提供の要約。controller workspaceに原本を確認できず、原本は未保存。Cloudで固定SHA4件・指定文書12件、CPU参照hash 6/6、8,192出力のbitwise一致を報告。 |

- 共通指摘はalias負例の不足と、storage検証で個別の拒否理由が隠れ得る点。Astraは未割当METAの実行predicate、Neonは親だけ移動してviewが不整合になる末端負例を指摘した。採用して実割当用の同一ケースを強化した。
- Astraの監督ツール指摘はHIP-3D要件に採用した。部分実行や回収省略で総合PASSに達すること、PASS行の重複、遠隔原本と転送後hashの未照合を扱う。旧監督ツールは保存した。guardの証明範囲も明記した。
- Neonの属性照会失敗時のエラー状態クリアを採用した。将来の `integrated=true` ではpinned indexがschedulerでコピーされない可能性があるため、独立工程で設計する。
- 偶数jは現行QR=1の起点とstrideで成立する。計器は1プロセス1ケースの初期ゼロを前提とし、負例では出力前にゼロをassertする。capture除外の性能影響は不明で、scheduler分割後のbackend graph単位で評価する。配布時にはdonor NOTICE・THIRD_PARTY_NOTICES.md等の帰属確認が必要。

[HIP-3B-1の修正とHIP-3D合否契約](B12651-ROCMFP4-HIP3B1-REVIEW-FIXES-20261129.md)
