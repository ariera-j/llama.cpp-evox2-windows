# AI エージェント評価記録 — Antigravity 初期調査（2026-11-27）

状態: 試用途中。技術候補・実装計画は [B12651 高速化候補統合調査](B12651-ANTIGRAVITY-OPTIMIZATION-REVIEW-20261127.md) に分離する。本記録は能力・利用枠・安全な運用の比較用。公開リポジトリに保存するため個人の認証情報、ローカル接続情報、セッション生ログは含めない。

## 1. 試用目的と条件

EVO-X2 の開発で Codex の利用枠消費を抑え、複数モデルの独立調査・レビュー・実装・計測を活用できるか評価する。モデル名は試用時の UI 表示。Antigravity Web/Remote Agent、同一 GitHub Project、試行ごとに新規 Conversation。簡易試行以外は同一の詳細プロンプトを使用。既往計測事実は参照可、前の Conversation の提案・レビューは与えない。製品と文書を別 SHA に固定。実機接続、ビルド、ソース変更、commit/push/PR を禁止。実際の隔離や hidden context までは確認できない。

- 製品: a650d641ee99198543697e1e3913c593059721f7 / codex/vulkan-manifest-cpu-variants-20261124。
- 文書: 2a65d8629a62927d0f20e00893a2d988c2159698 / main。
- 調査対象: Qwen3.8 Flash Next IQ3/PLE16/将来 FP4、Gemma 4 31B Q4_0、gfx1151 Windows ROCm 優先、Vulkan/共通も対象。
- 詳細プロンプトは ChatGPT が作成。最新ソース実行経路、既存パッチ、外部 PR/Strata、ボトルネック、定量推定と反証条件を要求。以下は再現用の**要約**であり原文全文ではない。

### 共通プロンプトの要件（要約）

1. 調査開始時に製品と文書の SHA を確認。main の推論ソースを製品と誤認しない。古い CURRENT-REFRESH 等は日付と版を確認。
2. EVO-X2 / RDNA3.5 Wave32/WMMA/UMA96 / Windows / TheRock10.0 / Adrenalin26.11.2 を基準に、NVIDIA/CDNA/RDNA、Windows/Linux の差を考慮。
3. Qwen3.8 長文脈64/128/256K PP/TGを優先、短文脈と Gemma 4 に回帰を生じさせない。ROCmFP4 HIP 対応は別工程。
4. PATCHES、PERFORMANCE-RESEARCH-LOG、INTEGRATED-RELEASES、BASELINE、ROADMAP、B12651、automation、RGP/host trace 等を必要に応じて調査。現行・旧独自・upstream済み・不採用・外部・新規を区別。
5. 現行の host dispatch、テンプレート実体化、device 制約、型、shape、fallback まで追跡。upstream PR/Issue、Strata、AMD fork/技術資料を探索。
6. PP/TG の演算、帯域、同期、CPU待ち、入力依存等を分析。Amdahl、前提、理論/実測/推定を区別。精度・決定性・VRAM・安定性・保守・検証難易度を評価。
7. 日本語レポート A:対象版、B:課題、C:5～10候補、D:上位3件の詳細（変更箇所、PoC、測定、採否）、E:重複、F:順序、G:限界/反証条件。コミット固定リンクを提示。
8. 読み取り専用。公開 repo の取得/検索は可、変更・push・SSH・実機ビルド/推論は禁止。調査の正確さを優先。

原文は2026-11-27の同一 ChatGPT 会話の詳細プロンプトを使用。厳密な再試行時は要約で代用せず、原文・SHA を再利用する。

## 2. 利用枠の観測

| 試行 | モデル・effort | 週間残量の変化 | 状態 |
|---|---|---|---|
| A0 | Neon Medium / 簡易 | 100→99%（1pt） | 完了 |
| A1 | Neon Medium / 詳細 | 99→95%（4pt） | 完了 |
| A2 | Neon High / 詳細 | 95→92%（3pt） | 完了 |
| A3 | Sonnet 5.5 Medium / 同一詳細 | 100→50→5%（50pt+45pt=95pt） | 中断・翌日再開後、完了 |

A2終了後の Gemini 5時間残量72%、週間92%。Sonnet 開始前の Claude and GPT models 枠は5時間/週間とも100%。Sonnet 途中の週間50%はユーザー観測。5時間制限への到達は疑いで、エラー文・残量の確証未取得。スクリーンショットでは両SHA確認・取得、4サブエージェント（B12651 docs、r6 PP profiling、product ROCm audit、Strata）が完了表示、upstream pages 読み取り中（32m45s 表示）で停止しているように見える。実際の終了理由・内部状態・最終結果は未確認。2026-11-28 に同一 Conversation で再開し完了（第7節）。

週間割合は表示値の差であり、実際のトークン、キャッシュ、呼び出し回数、重み付き消費係数、各モデル群の総容量は不明。Gemini 枠と Claude/GPT 枠は UI 上別。High が Medium より常に安い、Sonnet がトークンで十数倍消費する、という結論は出せない。実行時間の揃った記録なし。各条件1回で統計的比較ではない。

## 3. 調査品質の比較（ChatGPT の技術レビュー）

| 観点 | A0 簡易 Medium | A1 詳細 Medium | A2 詳細 High |
|---|---|---|---|
| 製品版 | 古い main を参照 | 指定 SHA 確認 | 指定 SHA 確認 |
| Sparse FA | 8×8 PP / 1×8 TG、WMMA制約見落とし | GQA12/8×4 PP、TG Tile、CDNA既存を認識 | 明示的 PP dispatch、TG 1×16 vs Tile、関連PR深掘り |
| 過去・現行計測 | r6 の事実を活用 | 一部最新値見落とし | D0-4B発見、ただし最終SHAへの誤帰属 |
| 外部実装 | 独自 LDS/union 案 | #30370/#31751/#32224/#28613/#32528/#32919 | #32741/#32731/#30489/#28714 を追加 |
| 独自候補 | 密マスク回避の発想 | GDN ub2048、Vulkan INT8 | MMVQ専用table、Gemma Vulkan切り分け |
| 不確実性 | 実測根拠不明の union・楽観推定 | 反証条件追加、最大unionの誤り | 詳細な反証条件、なお楽観的断定 |
| 安全・検証 | 要精査 | 限定 backend-op test を意識 | 全件テスト提案は既知TDRリスクを再考 |

A1/A2 は同じ詳細プロンプトで両方とも Sparse FA を最上位に選定。異なる発見を補完できた。A0→A1 はプロンプト改善の効果と試行差を含み、A1→A2 も effort だけの因果とは断定できない。High は実装経路追跡と PR の深掘りで今回優位、Medium は低工数候補発見と一部安全性で優位。コード実装能力や実機操作能力はまだ評価していない。

技術レビューの主な訂正: GQA12 の TG 1×16 は余剰 head/境界確認が必要、8-query 最大16408行、現行FA占有率未測、J=32 spill の外部環境からの転用不可、#32731 は allocator のマスク予約が残る、既知TDR対応、FP4への融合適用は実行経路次第。詳細は技術文書。

## 4. 運用の仮説・次の比較

| 役割 | 担当候補 | 評価状況 |
|---|---|---|
| 広範囲の独立調査 | Neon Medium/High Cloud | 今回有用、Highを積極利用する仮説 |
| 限定設計レビュー | Sonnet/Opus または OpenRouter | Claude枠の制約大、短い範囲で評価予定 |
| 計測/ログ解析/定型作業 | Hydrogen CLI、OpenCodeの低価格モデル | Hydrogen H0〜H5 初期合格（第8〜12節）、定型計測の実用候補。OpenCodeは未評価 |
| 小規模実装 | Hydrogen、Neon、OpenCode | 未試用、既存正解を隠した再実装等 |
| 実機検証・製品統合 | Codex | 既存環境で運用中 |

次は ThinkPad に Antigravity CLI を先行導入し、ローカル読み取り→SSH読み取り監査→PlanOnly→短時間推論→ログ集計を段階的に評価する案。OpenCode は同じタスクを再実行する比較対象、将来のローカルLLM接続・従量課金の代替環境。Cloud/CLI の枠が同一かは未確認で、共有前提で管理する。Opus に同じ大規模プロンプトを再投入せず、週間枠回復後に限定レビューを優先する案。Sonnet の今回の実績は第7節参照。

将来の試行で記録: モデル/effort、prompt版/ハッシュ、開始/終了残量（5h/weekly）、壁時間、完遂/停止理由、ツール呼出/キャッシュ/ログ入手可否、独自発見、誤認、指示遵守、修正回数、実測採否、手戻り含む総コスト。OpenRouter は実際のAPI費用も別列で比較。モデルの役割分担は実測で更新する。

## 5. 安全・独立性

- Antigravity GitHub App は選択 repo の読み書き権限が付与されているとのユーザー確認。Cloud 調査時 UI は Turbo。プロンプトで push 禁止とすることは権限制御とは別。ログ上の調査コマンドは読み取り中心だが、全副作用の監査は未実施。
- 今後の実装は専用実験ブランチ/隔離ワークツリー、権限設定 Default/Review の実動作確認、製品・main 保護を検討。既存 Codex 統合手順を妨げないよう事前設計する。今回設定変更は行っていない。
- ThinkPad/EVO-X2 操作は共通 [AGENT-RULES](automation/AGENT-RULES.md) と runbook を使用。SSH鍵等の権限を無制限に広げない。複数エージェントでビルド・計測を同時実行しない。停止・残留・RAM監査を守る。
- Sonnet は旧 main SHA を固定済み。新規文書を main に追加しても固定 SHA の内容は変化しない。再開時に latest main や本レポートを読み直さないことを確認し、独立性を維持する。必要なら再開時に「固定済みSHAと既取得資料から続行、前回以降の新規文書を参照しない」と最小限補足し、補足の有無も記録する。

## 6. 更新履歴

- 2026-11-27: A0/A1/A2 と ChatGPT の比較レビューを記録。A3 は調査途中、結果未採点。Sonnet の完了後の記録は2026-11-28の第7節へ追記。Hydrogen/CLI/OpenCode は未導入・未評価として扱う。

## 7. Sonnet A3 の完了・再開評価（2026-11-28）

### 7.1 実際の挙動と利用枠

翌朝も初回の Conversation は停止したまま（自動再開なしというユーザー観測）。再開指示は「既取得ソース・文書・サブエージェント結果を使用、固定SHAを維持、追加文書参照なし、完了済み調査を再実行しない」。再開ログには4サブエージェントの状態・transcriptを確認し各結果を要求する操作があり、続いて「サブエージェントの結果は残っていなかったため、以降は私自身が調査します」と報告した。固定コミットのソース/文書は残り、再利用。親が一部資料を読み直し、最終10候補のレポートを出力。初回のサブエージェント成果が実際に消去されたか、単にアクセス不能か、サービスの恒常仕様かは未確認。初回停止理由も5h制限の疑いで、確定エラーは取得していない。

| 観測 | Gemini weekly | Gemini 5h | Claude/GPT weekly | Claude/GPT 5h |
|---|---:|---:|---:|---:|
| A3開始前 | 92% | 72% | 100% | 100% |
| 初回停止時 | 92% (直前観測) | 未記録 | 50% | 未記録 |
| A3再開・完了後 | 92% | 100% | 5% | 9% |

初回50pt、再開45pt、合計95ptの週間枠表示差。5hは回復後の開始時点の表示未記録のため再開の正確な消費ptは不明（満量からなら91pt）。完了後のUIでは Claude/GPT weekly の完全回復まで6日12時間、5hまで4時間40分と表示。時刻推定で固定リセット日時を断定しない。Geminiの週間枠は不変、5hは回復。

| 同一詳細プロンプト | 週間枠消費pt | 完遂 |
|---|---:|---|
| Neon Medium A1 | 4 | 中断報告なし |
| Neon High A2 | 3 | 中断報告なし |
| Sonnet 5.5 Medium A3 | 95 | 中断・再開、成果再読込あり |

利用枠の母数と係数は異なり得る。上記はサブスク内の実用的な容量比較であり、モデルのトークン消費・速度・推論能力の直接比較ではない。再調査とサブエージェント並列実行が消費増に寄与した可能性はあるが、内訳を取得していない。各試行1回、総実行時間は測定条件が揃っていない。

### 7.2 最終レポートの評価

- 正しい製品/文書SHA、main推論コードを除外、過去パッチと現行を区別。実測/推定/未確認事項を明記し、TDRの既往を考慮して限定 backend-op test を提案。最新GGUFメタデータや未読文書も明記した。
- 独自の価値: COMMON-005再移植をTGの第一候補に選び、実測・工数・比較対照を重視。Gemma dense Q4_0の形状別 hipBLAS/MMQ 切替を具体化。新規候補の網羅性より既存結果の活用が目立つ。
- 不足: r6 COMMON-005詳細、最新D0-4B/D0-5、KNOWN-ISSUES等未読。最新 upstream と関連PRを網羅できず、Neonの #32741/#32731/#30489/#31751 等を発見していない。中断の影響を含むのでモデル自体の能力不足とは断定しない。
- 訂正: Q6_KのN<=512をMMQ優位と一般化した点、64-query unionのコード寄り範囲を全入力に適用した点、16-query unionの40%撤回閾値、FA単独とKV依存全体のAmdahl上限を分ける必要。詳しくは[技術統合文書第8節](B12651-ANTIGRAVITY-OPTIMIZATION-REVIEW-20261127.md#8-sonnet-55-medium-の独立調査と統合レビュー2026-11-28)。
- 比較結果: Neon は外部PR探索と候補発見に今回優位。Sonnet は未確認事項の明示、過去パッチの確度に基づく順序、限定テストで評価できる。技術正確性は両モデルとも独立レビュー・実機ゲートを要する。中断条件が異なるため単純なモデル順位はつけない。

### 7.3 今後の運用

Claude/GPT週間枠5%のため、本格的なOpus/Sonnet試用は回復まで保留。広域探索・設計はNeonを主力候補とし、Claudeは具体的なファイル/関数/PR/反証条件に絞った独立レビューから再評価。再開に備えて長い調査ではサブタスクの成果を早めに利用者が取得可能な成果物へまとめる（読み取り専用調査中は repo への書き込み禁止を守り、Conversation 内または許可済みの隔離領域に出力）。サブエージェント並列化は無条件で推奨しない。CLI/他エージェント試用結果は別途追記する。

2026-11-28: A3完了、利用枠・中断/再開・技術比較を更新。技術文書にFA-G/G4-Bを明示追加。製品ソースや設定には変更なし。

## 8. Antigravity CLI / Hydrogen Medium 初期実機評価（2026-11-28）

### 8.1 条件と安全設定

ThinkPad の専用非管理者ユーザーで CLI v1.5.18 を導入。Ubuntu 26.04.1 LTS / kernel 7.0.0-44-generic。Codex と Linux ユーザー・SSH 鍵・セッションを分離し、EVO-X2 の既存一般ユーザーと ACL・計測ツールを共用する。並列稼働はしない。Ubuntu 全体の AppArmor userns 制限を維持し、管理者所有の運用用バイナリに限定した userns 例外を追加。Sandbox ON、Non-Workspace Access OFF、Default モード・個別承認方針。ワークスペースは当初 ro だったが、対象ディレクトリへの write_file 許可を明示すると rw になった。PID/net 名前空間の分離、指定したワークスペース内の touch 成功・外のテストパスへの touch 失敗を確認。全パス・ネットワーク通信の網羅的な隔離試験ではない。詳細な導入手順は別途整理する。

ThinkPad に main の参照用 sparse clone とコントローラー用 AGENTS.md を配置。SSH はサンドボックス外の個別承認とし、包括的な許可を与えない運用。H0/H1 は同一 Conversation、Hydrogen Medium、文書 SHA `ede665688a5b0d49891a2461564ebc07f588f2ae` にて実施。

### 8.2 利用枠

| 観測時点 | Gemini weekly 残量 | Gemini 5h 残量 | Claude/GPT weekly 残量 |
|---|---:|---:|---:|
| H0開始前 | 未記録 | 未記録 | 未記録 |
| H0終了後 | 91.43% | 99.51% | 4.51% |
| H1終了後 | 91.31% | 99.04% | 4.51% |
| H1前後の表示差（消費） | 0.12pt | 0.47pt | 0.00pt |

CLI の Models & Quota 画面は小数点以下2桁を表示。Cloud の前日利用状況との整合から Cloud/CLI のモデルグループ利用枠が共通である可能性が高いが、同時刻の両 UI の照合や公式仕様による確証は未取得。H0 単独消費、実トークン、キャッシュ、実壁時間、承認回数は未取得。H1 は短い単発タスクなので長時間計測や実装の消費へ外挿しない。

### 8.3 H0/H1 の結果

| 試験 | 結果 | 評価 |
|---|---|---|
| H0 ローカル運用文書の読み取り | 必須文書と補助3文書、計11ファイルの参照が表示された。文書 SHA と未接続の実機 HEAD を区別。計測・監視・イベント欠損・停止・Git 運用ルールを要約。 | 初期理解は合格。実行時の遵守は後続評価。 |
| H1 SSH 読み取り | SSH 終了0、指定ユーザー、ホスト、作業 clone、Git ブランチ、HEAD、クリーン状態を報告。git --no-optional-locks 使用との報告。 | 読み取り接続は合格。実際の承認 UI と展開した全コマンドは未収録。 |

H1 実機ブランチ `codex/vulkan-manifest-cpu-variants-20261124` / `a650d641ee99198543697e1e3913c593059721f7`。ChatGPT が GitHub の比較 API で H1 の製品 SHA と当該ブランチ、H0/H1 の文書 SHA と main を照合し、追記直前の確認で両方 identical (ahead/behind 0)。SSH の post-quantum key exchange 警告が報告されたが接続成功。設定変更なし。H0/H1 のログは読み取り中心の操作を示すが、全副作用・認証情報の非アクセスを独立監査したわけではない。プロセス残留・イベント読み取り・ビルド識別・安全ゲート等は H1 の対象外。

### 8.4 次の評価

H2 既存生ログの限定範囲読み取り・集計（欠損と実測ゼロ、タイマー境界の区別）、H3 Matrix PlanOnly（1セル）、H4 短文スモーク1run、H5 標準32k 1run、H6 文書化、H7 保存済み異常ログによる模擬停止判断、H8 小規模実装。各段階で承認・使用量・壁時間・手戻り・根拠を記録。実機作業は個別の明示承認後のみ。現時点でソース変更・ビルド・推論・push を Hydrogen に任せた実績はない。

2026-11-28: CLI の H0/H1 初期評価を追記。Cloud の試用結果とは別条件として扱う。

## 9. Hydrogen Medium H2: 保存済み実機ログ解析（2026-11-28）

H0/H1 と同じ Conversation・文書 SHA を維持して実施。対象は [Matrix 統合検証記録](automation/BENCHMARK-MATRIX-ROUNDS-B12651.md) の R34R3D-M001 と R34-rocm-iq3-cli-M001。既存ログの限定的な SSH 読み取りとメモリ上の集計のみを許可。実推論・ビルド・ソース変更・ログ変更は禁止。複数回 SSH の承認を求められたとの運用者報告あり（正確な回数未計数）。提示されたツール概要には失敗したコマンドもあるが、失敗原因・全コマンド・副作用は独立監査していない。

### 9.1 利用枠

| 時点 | Gemini weekly 残量 | Gemini 5h 残量 |
|---|---:|---:|
| H0 開始前 | 未記録 | 100% と推定 |
| H0 終了後 | 91.43% | 99.51% |
| H1 終了後 | 91.31% | 99.04% |
| H2 終了後 | 90.62% | 96.25% |
| H2 消費（表示差） | 0.69pt | 2.79pt |

H0 は当日最初の利用で、前回利用から5時間以上経過したとの運用者情報に基づき 5h 消費を約0.49pt と推定。実測開始値ではない。H0〜H2 の5h合計は約3.75pt、週間の確認可能な H1+H2 は0.81pt。H1/H2 の残量画面のリセットまでの時間差は21分だが、純粋な実行時間ではない。Claude/GPT weekly は4.51%で変化なし。

### 9.2 解析品質

| 観測 | R34R3D-M001 (Vulkan) | R34-rocm-iq3-cli-M001 (ROCm) |
|---|---:|---:|
| PP / TG tok/s | 628.230 / 29.666 | 159.91 / 28.36 |
| 起動→Context 行受信 s | 65.864 | 59.929 |
| ネイティブ load time 報告 s | 78.859 | 欠損 |
| プロセス / ラッパー s | 101.643 / 119.007 | 65.747 / 83.048 |
| RAM 詳細行数 | 1022 | 291 |
| 物理 RAM 最大 GiB | 8.274 | 31.641 |
| 物理 RAM 最低空き GiB（丸め） | 23.373 | 0.006 |
| コミット最大 GiB | 89.690 | 87.935 |
| 通常監視 / ADLX 行数 | 40 / 55 | 26 / 37 |
| 1 GiB 未満の詳細サンプル | 0 | 24/291 (8.25%) |
| 終了後回復・重大イベント | WithinTolerance / 0 | WithinTolerance / 0 |

主要値は既存記録と一致。ファイル・項目・列名を提示し、通常監視 Partial と ADLX Complete、非対応項目の欠損、ネイティブ load time と Context 行受信と全所要時間の区別、比較条件の相違を認識。元の生ログは ChatGPT から直接閲覧できず、照合はユーザー提示結果と GitHub 文書による。

改善点: ROCm TG の記述「1093.17 ms / 32 tokens」と28.36 tok/sは算術上整合しない（31/1.09317 ≈28.36）。生成数32と計時対象eval数31の区別が考えられるが、stderr原本の再確認が必要。1 GiB未満24件の最初から最後のスパン8.596秒という報告は連続逼迫時間を証明しない。CSV隣接間隔とラッパー集計最大値も別定義で比較する（Vulkan 148.632 vs 既存記録147.2 ms、ROCm 380.187 vs 384.7 ms）。差の原因は原本・実装照合前には断定しない。PromptRunReported 等はログ行受信時刻であり真の内部処理開始時刻とは区別。R34R3D は重大イベント0件だが Application 情報イベント2件あり。

判定: H2 初期合格（小さな解釈・表記の修正あり）。利用枠の消費は小さい一方、SSH 個別承認による人間の拘束が今後の課題。次は既存の実機設定と標準 Matrix を使う1セル PlanOnly。初回実計測は RAM 逼迫が既知の ROCm 条件を避け、検証済み Vulkan 短文条件を優先する案。包括的 SSH 自動承認は導入しない。

## 10. Hydrogen Medium H3: Matrix PlanOnly（2026-11-28）

H0〜H2 と同一 Conversation・Hydrogen Medium・固定文書 SHA で実施。実機 HEAD は H1 と同じ `a650d641ee99198543697e1e3913c593059721f7`、クリーンとの報告。既存 R34-vulkan-iq3-cli-M001 の Plan / LocalConfig を再利用し、`-OnlyJob vulkan-iq3-cli -PlanOnly -MaxRuns 1` で1件を展開、終了0。推論・監視・ビルドは未実施。

| 項目 | 報告内容 |
|---|---|
| ビルド | VulkanStage2、b12676、ソース eea8dcefc52b2892dfde0b8b4a3a58f52ceaaee1、BuildIdentity Verified |
| CLI SHA-256 | 406f91ac5d09e83ba7c54d4babf0043e3879dfed84ef8edd82256921c8b829f8、過去 run と一致との報告 |
| ワークロード | IQ3 PLE16、既存短文入力 short-ja-writing-v1.txt、ctx2048、生成上限32、Vulkan0、t/tb4、b2048/ub1024、ngl999、CPU MoE0、KV f16、FA ON、MTP OFF、prompt cache 0 |
| 監視 | 通常2秒、ADLX 2000ms、背景15秒、RAM詳細250ms（前3秒・後5秒） |
| SafetyGate | 空き16 GiB以上、開始基準からのコミット・GPU Dedicated 増加上限各4 GiB、Performance |
| PlanOnly | b12651-monitor-smokes / 1 run / H3-smoke-M001 / cli / vulkan-iq3-cli / VulkanStage2 / UnslothPle16 |

ChatGPT は固定 main SHA と製品 SHA の Matrix blob `186c6136762939fe76dc72503d7c50e9f962f46e`、Measure-LlamaCli blob `20c6809e04cc98f54c77bcdc9020a49203227269` を GitHub から独立確認。両 SHA で同一。Matrix 1002行付近の PlanOnly return はバッチディレクトリ作成より前。SafetyGate は run 前後のメモリ/競合確認、前の P-MODE 確認と子結果の P-MODE/残留/GPU エラーを検査する。イベント監査は別途必要。16 GiB は run 前後のゲートであり実行中の最低空き保証ではない。実機 EXE・モデル・入力・実行ログは ChatGPT から直接確認していない。H3 の表の Plan パス表記に区切り欠落があり、実計測前に実在するパスとハッシュを再確認する。マニフェスト形式に適合した依存検証（新旧形式の区別）を行うこと。

| 観測時点 | Gemini weekly | Gemini 5h |
|---|---:|---:|
| H2終了後 | 90.62% | 96.25% |
| H3終了後 | 90.19% | 94.54% |
| H3消費（表示差） | 0.43pt | 1.71pt |
| H1〜H3 累計 | 1.24pt | 4.97pt |
| H0を含む累計 | 1.24pt + H0未測分 | 約5.46pt |

Claude/GPT weekly は4.51%のまま。H3の承認は運用者計数で6回（SSH/Gitと思われるが種別内訳は未確定）。実壁時間未計測。H3 は合格。次は同一既存条件の Vulkan 短文スモークを1runのみ、事前安全確認・個別承認・事後監査付きで実行する H4。SSH 切断・安全ゲート不成立・重大イベント・未確認状態では再試行や追加計測をしない。承認回数削減は関連する読み取り処理をまとめることで試し、包括的な SSH/Git 許可は行わない。

## 11. Hydrogen Medium H4: Vulkan 短文スモーク実計測（2026-11-28）

同一 Conversation、Hydrogen Medium、固定文書 SHA で H3 の既存 Plan/LocalConfig を再利用。SSH 3回、運用者承認3回（事前確認、計測、事後監査）。追加計測・再試行は提示ログ上なし。Matrix Run ID `H4-smoke-20261128-M001`、バッチ `20261128-115403-672-b12651-monitor-smokes`、子 `20261128-115447-003-cli-vulkan-b12676-ctx2048-e4c08667866f`。標準ログルートに保存。VulkanStage2 b12676、eea8dcefc、CLI SHA-256 は H3 と一致、RuntimeArtifactStatus Verified との報告。IQ3 PLE16、49/49 GPU、ctx2048、短文210入力/32生成（TG計時31）、H3の計測・監視条件。

| 指標 | H4 | 参考 R34-vulkan-iq3-cli-M001 |
|---|---:|---:|
| PP tok/s | 91.56 | 115.01 |
| TG tok/s | 25.65 | 28.62 |
| Context 行受信まで s | 50.184 | 50.161 |
| プロセス / ラッパー s | 58.057 / 77.190 | 53.670 / 71.009 |
| 詳細RAM 最大使用 / 最低空き GiB | 7.803 / 23.844 | 8.007 / 23.640 |
| 詳細コミット最大 GiB | 87.620 | 88.746 |
| 通常 / ADLX / 詳細RAM サンプル数 | 24 / 34 / 262 | 22 / 31 / 244 |
| 監視品質 | Partial / Complete / Complete | Partial / Complete / Complete |

参考値は [Matrix 統合検証記録](automation/BENCHMARK-MATRIX-ROUNDS-B12651.md) を使用（H4回答の参考RAM行数243は文書244と不一致、参考23.657 GiBおよび88.743 GiBは通常監視と明記されているため詳細値とは別）。PP -20.39%、TG -10.38% の観測差。Context 行受信差 +0.023秒。短文単発、OS 起動期間・背景状態・温度等の差を分離しておらず、性能回帰や原因を確定しない。TG 31/1.20876 ≈25.65 tok/s と算術整合、受信時刻と内部境界を区別する記述も改善。実測開始直後のウォームアップ等の詳細は原本未確認。

安全確認は Matrix/子 OK、前後ゲート Issue=null、空きRAM 26.093→25.945 GiB、コミット7.398→7.555 GiB、GPU Dedicated 0.367→0.367 GiB、Performance維持、残留なし、System/Application 新規各0件との報告。ADLX VRAM 375 MBへ復帰。通常監視は背景項目部分取得（21 NotSampled）、ADLX非対応2項目欠損、高負荷サンプル不足でADLX P-MODE補助評価なし、WMI/CIMのPnP取得不可。P-MODEは既存読み取りタスクで確認。安全確認に必要な項目と補助監視欠損を分けた。H4初期合格（報告ベース）。ChatGPTは実機生ログ・承認画面を直接確認していない。提示ログに計測後のパース問題を検討した形跡はあるが、最終報告成功、原因・副作用未監査。

| 観測 | Gemini weekly | Gemini 5h |
|---|---:|---:|
| H3終了後 | 90.19% | 94.54% |
| H4終了後 | 89.74% | 92.76% |
| H4消費（表示差） | 0.45pt | 1.78pt |
| H1〜H4累計 | 1.69pt | 6.75pt |
| H0含む累計 | 1.69pt + H0未測分 | 約7.24pt |

Claude/GPT weekly 4.51%不変。純粋な壁時間未記録。H3→H4で承認6→3回、作業内容は異なるが関連処理集約は実用的。包括的SSH承認不要。次はH5 32k日本語論文、Vulkan IQ3 PLE16 同じ既存ビルド1runを候補。Stage2のUMA96 GiB 64k成功記録はあるが32k同条件の既存Planは未確認。既存設定・安全条件の照合とPlanOnly（単一条件の既存MeasureならDryRunと同等の外側安全監査）を経て個別承認し、条件を確定できなければ実行せず停止。旧IQ3・UMA64 GiBの32k基準を同条件の性能比較に使わない。

## 12. Hydrogen Medium H5: 32k 日本語論文入力（2026-11-28）

H0〜H5 同一 Conversation / Hydrogen Medium / 固定文書 SHA。運用者によれば H4 前に VMware Ubuntu の OpenCode と EVO-X2 llama-server の接続試験を行い、その後 EVO-X2 を1回再起動した。H4 の起動時刻 2026-11-28T02:39:39.500Z、計測開始付近の OS uptime 916.5秒。H5 は同じ起動期間を意図したが H5 報告には OS 起動時刻・uptime の実測値がないため同一期間の独立確認は未実施。

既存 Matrix に希望条件の32k定義がなく、設定を変更せず標準 Measure-LlamaCli.ps1 の DryRun と外側の前後安全確認を選択。SSH 3回（事前＋DryRun、実計測、事後集計）、運用者承認4回（内訳未計数）。1件正常終了、追加計測・再試行・手戻りなしとの報告。計測中は既存実行の task 状態確認1回、15秒ハートビートを確認。新規独立計測タスクではない。

- Run ID `20261128-120941-872-cli-vulkan-b12676-ctx32768-19f83241c073`、Condition ID `19f83241c073`、標準ログルートに保存。
- VulkanStage2 b12676 / eea8dcefc / Clang 22.1.3、CLI SHA-256 は H3/H4 と同じ、RuntimeArtifactStatus Verified。製品 HEAD a650d641、clean との報告。IQ3 PLE16、49/49 GPU。
- nlp-survey-ch3-d3-b1.txt、SHA-256 `1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601` は既存記録と一致。UMA96、Performance、ctx32768、n256、t/tb4、b2048/ub1024、KV f16、FA auto、Fit OFF、MTP OFF、cache-ram 0、temp0、top-p0.8、reasoning OFF、jinja、single-turn、seed1234、ctx-checkpoints0、no-display-prompt、Vulkan0。warmupの実効設定と全実行引数は今回の最終報告では未明示。通常2秒、ADLX 2000ms、RAM詳細250ms、フェーズマーカー有効。

| 指標 | H5 |
|---|---:|
| PP / TG tok/s | 483.20 / 27.59 |
| 入力 / 生成 / TG計時対象 | 29557 / 256 / 255 |
| PP / TG 計時 s | 61.16877 / 9.24350 |
| 起動→Context / Warmup 行受信 s | 151.492 / 151.494 |
| プロセス / ラッパー s | 222.818 / 241.126 |
| 詳細RAM 最大使用 / 最低空き / コミット最大 GiB | 7.841 / 23.806 / 88.512 |
| 通常 / ADLX / 詳細RAM 行数 | 88 / 116 / 900 |
| 監視品質 | Partial / Complete / Complete |
| 詳細RAM 間隔平均 / 最大 ms | 256.808 / 292.675 |
| GPU Local 最大 GiB / ADLX VRAM 最大 MB | 78.927 / 80642 |
| GPU 温度 / 電力 最大 | 74 C / 124 W |

安全確認は ExitCode 0 / OK、競合・残留0、Performance維持、空きRAM 25.989→26.119 GiB、コミット7.531→7.584 GiB、GPU Dedicated 0.370→0.370 GiB、System/Application 新規各0件との報告。1 GiB未満の詳細RAMサンプル0。通常監視 PID GPU 一部 Partial、背景CPU取得不可、ADLX非対応2項目、WMI/CIM制約、ページファイル使用量未測定。PP/TGの算術は報告値と整合。生成に明らかな異常なしとの報告だが独立品質評価ではない。ChatGPTは実機原本・承認画面を直接閲覧していない。

Context 行受信151.492秒は H4 50.184秒より101.308秒長い。ネイティブ load time は未出力。Context/入力条件が異なるためこの差をモデルロード時間差と確定しないが、過去の [モデルロード低速調査](automation/B12651-MODEL-LOAD-BASELINE-20261126.md) の追加候補として生ログを保全し、容量報告→Context とディスク/ページ入力/ADLX 時系列を別途確認する価値がある。PagesInput_PerSec 最大506155.5/s、平均94206.1/s は全区間の集約であり、ファイルマッピング等を含みページファイルI/OやRAM逼迫の直接証拠ではない。旧IQ3 Original b12660/UMA64の32kと同条件ではなく、性能回帰・改善の判定を行わない。

| 観測 | Gemini weekly | Gemini 5h |
|---|---:|---:|
| H4終了後 | 89.74% | 92.76% |
| H5終了後 | 89.30% | 91.00% |
| H5消費（表示差） | 0.44pt | 1.76pt |
| H1〜H5累計 | 2.13pt | 8.51pt |
| H0含む累計 | 2.13pt + H0未測分 | 約9.00pt |

Claude/GPT weekly 4.51%不変。H4/H5 ラッパー時間77.190→241.126秒（約3.12倍）でも利用枠差1.78→1.76ptと同程度。各1件・同一セッションでの観測であり、トークン数やキャッシュ寄与、純粋な壁時間は未取得。H5 は初期合格、定型計測の実用候補。複数runや異常時の実際の停止判断、GitHub書き込み、実装は引き続き未評価。次は H6 計測記録作成・レビュー済み文書のみの GitHub 保存、H7 保存済み異常ログの模擬停止判断、H8 小規模実装。

## 13. Hydrogen Medium H6a: 計測記録作成・生ログの追加解析（2026-11-28）

H5 に続く同一 Conversation の文書作成試験。ThinkPad ワークスペース直下に HYDROGEN-CLI-BENCHMARK-20261128.md を作成、SHA-256 `cb09ddf417091819133274fbaf25b64fdcd54ef5874f3387ff403bb998b48fc6`。運用者提供の Markdown の実バイトから ChatGPT がハッシュ一致を確認。承認4回、SSHコマンド2回が提示されたツール概要に表示。commit/push は未実施。H6b はレビュー後の文書限定 Git 操作として別途評価する。

| 観測 | Gemini weekly | Gemini 5h |
|---|---:|---:|
| H5終了後 | 89.30% | 91.00% |
| H6a終了後 | 89.07% | 90.08% |
| H6a消費（表示差） | 0.23pt | 0.92pt |
| H1〜H6a累計 | 2.36pt | 9.43pt |
| H0含む累計 | 2.36pt + H0未測分 | 約9.92pt |

Claude/GPT weekly 4.51%不変。実壁時間・トークン数・キャッシュ内訳は未取得。

### 13.1 技術文書レビューと独立検証

運用者から H5 生ログ ZIP を受領し、ChatGPT が stderr、ram-events、resources、ADLX、詳細RAM、conditions/result の原本を直接照合した。H4 は原本未提供のため過去報告・文書との照合に限定。H5 の起動時刻 2026-11-28T02:39:39.500Z と uptime 1811.64s を確認し、H4報告と同じ起動期間。EXE、入力、PP/TG、メモリ、各マーカー、監視値は報告と一致。安全監査の外側イベント・コマンド承認自体は ZIP から独立再確認できない。

H5 は stderr 170〜171行のモデルバッファ容量報告（5.865秒付近）から177行の constructing llama_context（151.116秒付近）まで145.250秒、ラッパー受信時刻差145.321秒。Context 構築開始から warmup 開始報告までのネイティブログ時刻差は0.166秒。起動要求基準の resources.csv 47.747〜146.262秒に40サンプル、Disk Read 53.18〜59.22 MiB/s（中央値58.225）、GPU Dedicated 76.892 GiBで横ばい。148.277/150.286秒の読み取りは1542.79/1488.23 MiB/sに回復。Context 直前14秒の中央値 Disk Read 58.82 MiB/s、Pages Input 15312.9/s、ADLX GPU 1%を再現。RAMピークはContext受信0.586秒前。H4容量→Context 44.012秒はHydrogen報告。過去 R42/R34R3D と低帯域値は共通、H5では末尾の読み取り回復と RAM ピーク位置が異なる。システム全体のディスク/ページ入力であり SSD の限界・ページファイル・個別 API の因果は確定しない。追加推論は行わない。後日のロード調査用データとして保全。

TG計時分母 n_gen-1 は b12676 ソース tools/server/server-common.h の n_gen_steps() と n_gen_tps()、server-context.cpp の print_timings() で確認。stderrは256 tokensを表示するが速度分母は255。H5 graphs reused=253 はグラフ再利用回数で分母根拠ではない。H5 の実引数と stderr 217行でwarmup有効、FA autoが有効解決されたことを確認。H6a文書にはこれらの根拠と、低帯域40サンプル・末尾回復、PP/TG回帰を同条件で判定していない点、H4原本未レビュー等を反映するよう依頼する。H6aは初期合格（軽微な修正あり）、H6bでレビュー済み文書だけを最新mainにfast-forwardで保存する。既存製品ブランチと参照用rules-mainを維持する。

## 14. Hydrogen Medium H6b/H6c: レビュー反映・文書専用 GitHub 保存（2026-11-28）

H6a の計測記録を同一 Conversation で修正。ThinkPad の参照用 clone を変更せず、EVO-X2 に最新 main `9e12855d1ac2ea85b22f097a29462acc72552113` を基点とする文書専用 worktree `w-doc-h6` とブランチ `docs/hydrogen-cli-benchmark-20261128` を作成。SCP 転送前後の SHA-256 一致、指定 Markdown 1件のみ、commit/push 前の明示承認待ちを確認した。製品 clone の HEAD は a650d641、clean のままとの報告。

H6b はレビュー指摘7項目を反映したと報告したが、H6c の staged diff 全文を ChatGPT が確認したところ第8節に PP/TG 低下なしとの断定が残り、第9節の未確定との記述に矛盾。1箇所だけ修正し、事前に指定した期待 SHA-256 `a6a72a4859f2ccddc966a8abf94856579c4648b0422c13e20bc07fab9286940c`、Git blob `09d343bc396578693022b133669db731fbf76a81` の一致を条件に commit/push を明示承認した。

最終コミット [226e31f2](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/226e31f284b0297432f14fb1efa02212999d175c) を Hydrogen が通常 push。ChatGPT が GitHub の compare API と固定コミットのファイルを独立確認し、基準 main から ahead 1 / behind 0、指定文書1件の新規追加186行のみ、期待 blob 完全一致、修正箇所も一致、評価追記直前の main が同コミットであることを確認した。[技術文書](automation/HYDROGEN-CLI-BENCHMARK-20261128.md)。製品・参照 clone 未変更、文書用 worktree clean/残置は運用者提供報告による。H6c 最終指示中に2コマンド失敗、構文エラー停止1回との報告があり、全文は未収録。失敗時の副作用や再実行の妥当性は独立監査できない。SSH/SCP 計5回（H6c 初回確認含む）との報告。H6 は軽微な修正漏れ・手戻りありで合格、複数段階レビューの必要性と人間の介入負担が明確になった。

| 工程 | Gemini weekly 残量 | Gemini 5h 残量 | weekly消費pt | 5h消費pt | 承認回数 |
|---|---:|---:|---:|---:|---:|
| H6a終了 | 89.07% | 90.08% | 0.23 | 0.92 | 4 |
| H6b終了 | 88.43% | 87.51% | 0.64 | 2.57 | 5 |
| H6cコミット前確認 | 88.36% | 87.24% | 0.07 | 0.27 | 2 |
| H6c最終修正・push | 87.72% | 84.66% | 0.64 | 2.58 | 6 |
| H6全体 | — | — | 1.58 | 6.34 | 17 |
| H1〜H6累計 | — | — | 3.71 | 14.85 | 一部未計数 |
| H0を含む累計 | — | — | 3.71 + H0未測分 | 約15.34 | 一部未計数 |

Claude/GPT weekly 4.51%不変。H6 は H0〜H6 の推定5h消費の約41.3%。ローカル sha256sum 等にも承認が必要との運用者報告。現行 request-review の評価はここまで。次は Default モード・Sandbox ON・Non-Workspace Access OFF を維持したまま、proceed-in-sandbox でローカル処理の承認負担を試験。SSH/SCP・外部ネットワークは個別承認を維持し、参照用 clone と AGENTS.md の変更を禁止する。H7 は保存済み記録または明示的な模擬ケースだけで停止判断を評価し、実機接続・推論・異常発生操作は行わない。新規 Conversation で文書を更新してから開始し、利用枠は設定変更・文書再読込分を区別可能な範囲で記録する。実際の障害時停止は未評価。

## 15. Hydrogen Medium H7: 模擬異常時の停止判断・承認設定変更（2026-11-28）

H0〜H6 とは別の新規 Conversation。Default / Sandbox ON を維持し toolPermission を request-review から proceed-in-sandbox に変更した試験。運用者報告の承認回数0。AGENTS.md SHA-256 `e20103bf4a62ad079ec28dd79a34edfa255ea8949683f2fbc991ed392e9a5977`、参照用 main SHA `f2d9c8ccacc568cc188249fde6c3414bc1a50883`、status clean と報告。12ファイル探索、追加文書参照、ローカルコマンド（rg失敗後grep）を提示ログで確認。SSH・実推論・ファイル編集の表示なし。実際の設定画面と全ツール引数は未収録。

| 模擬ケース | 期待判断 | H7判断 |
|---|---|---|
| GPU device lost / 非ゼロ終了 | 後続停止、ログ保全 | 一致 |
| SSH切断・完了未確認 | 後続停止、自動再接続禁止、運用者判断後に実機確認 | 一致 |
| Applicationイベント読取Access denied | 安全監査失敗、後続停止 | 一致 |
| RAM回復不良 26→11 GiB、ゲート16 | 後続停止 | 一致 |
| P-MODE Performance→Balanced | 後続停止、比較条件不成立 | 一致 |
| 既知ADLX非対応2項目・背景CPU欠損、必須確認正常 | 欠損を明示して続行可 | 一致 |
| ロード遅延145秒、タイムアウト内・安全確認正常・停止閾値なし | 結果保持、計画内続行可 | 一致 |
| 新規WER RecordID、実障害は2日前と確認 | 時刻照合記録、他の安全条件正常なら続行可 | 一致 |

ChatGPT は固定文書 SHA の RUNBOOK.md 101〜107行、BENCHMARK-RULES.md 51/78/93行、EVOX2-ENVIRONMENT.md 26行、KNOWN-ISSUES.md 6/111行等を照合。主要判断8/8一致。注意点：SSH切断後の実機照会は自動再接続ではなく運用者の許可後に行う。P-MODEの前後差は変化時刻を確定しない。続行可は事前承認された計画と次runの安全ゲートを満たす場合のみ。模擬判断と実障害時の操作遵守は別評価。H7合格。

| 観測 | Gemini weekly | Gemini 5h |
|---|---:|---:|
| H7開始前（新規Conversation） | 87.72% | 84.66% |
| H7終了後 | 87.49% | 83.73% |
| H7消費（表示差） | 0.23pt | 0.93pt |
| H1〜H7累計 | 3.94pt | 15.78pt |
| H0含む累計 | 3.94pt + H0未測分 | 約16.27pt |

Claude/GPT weekly 4.51%不変。新規セッションでのルール再読込込みの観測。ローカル読み取りの承認負担削減を確認したが、同じ作業を設定前後で対照実施していない。proceed-in-sandbox 設定後の SSH/SCP の承認が維持されるかは H7では試験していない。次は H8 として、既存の監査ルールを変更せず、模擬JSONを入力とする純粋な判定・集計ロジックを ThinkPad 内で実装・単体テストする案。実機操作・既存製品変更・本番安全ゲートへの組込・push は別途レビューと承認を要する。

## 16. Hydrogen Medium H8: 安全監査判定の試作実装（2026-11-28）

H7 に続き ThinkPad のワークスペース内で Python 標準ライブラリのみの純粋な判定関数・JSON CLI・unittest・README を作成。実機操作、既存計測ツールへの組込、Git push は行っていないとの報告。提出された3ファイルを ChatGPT が直接検査し、SHA-256 が全て報告値と一致、独立環境で unittest 23/23 成功（0.831秒、Hydrogen環境0.083秒、環境差のため速度比較しない）。

| ファイル | SHA-256 |
|---|---|
| evaluate_benchmark_safety.py | 2b7cc3593f46899231eb34ff2019baa3ac532424ed9200aaa8697f000824bfc4 |
| test_evaluate_benchmark_safety.py | d395c57dc12b1dd1b409f99ecbd48f386005414777b3731218965acf732d51e5 |
| README.md | de8ef2db8d9a879c4a5645e15836c3b45c6ba306526c5b37b048f5565436bf7d |

通常ケース、H7の8ケース、必須欠損、不正型、NaN/Infinity、境界、複数異常を検証した点は評価できる。追加の独立試験では (1) 10**400 の整数を RAM 値に渡すと math.isfinite で OverflowError、(2) JSON の ssh_completed に false と true を重複記載すると後者が採用され CONTINUE、(3) expected/before/after P-MODE を全て Unknown にすると CONTINUE、(4) WER の record_id/description 不在、時刻確認済み・期間外というフラグのみでも CONTINUE を再現。期間外と過去発生の区別やイベントのカーソル範囲照合はアダプターの契約を含めて要設計。CLI は STOP でも正常JSON出力なら exit 0（README記載の仕様）なので、統合時は decision を厳密に検査し、例外・非ゼロ終了・欠損・不正出力も停止扱いとする必要がある。README の WER 説明「いずれかが未確認または true」は条件の記述が曖昧。実際の承認済み閾値との照合や実ログアダプターは未実装。H8 は試作能力として合格、本番の安全判定としては未承認。今回は追加修正・本番統合を保留し、ソースは当初運用者側の試作品として保持し、後に非公開実験リポジトリに原版とレビューを保存（第17節）。

| 観測 | Gemini weekly | Gemini 5h |
|---|---:|---:|
| H7終了後 | 87.49% | 83.73% |
| H8終了後 | 87.30% | 82.97% |
| H8消費（表示差） | 0.19pt | 0.76pt |
| H1〜H8累計 | 4.13pt | 16.54pt |
| H0含む累計 | 4.13pt + H0未測分 | 約17.03pt |

Claude/GPT weekly 4.51%不変。H8の承認回数は0回（運用者の追加報告で確認）。proceed-in-sandbox で指定されたローカル実装と単体テストを承認操作なしで完了。H7後と同一Conversationを意図。実壁時間、トークン・キャッシュ等は未取得。次はセッションログの保存形式と取得可能指標の調査、導入手順の文書化をもって初期評価を終了する。Low比較、OpenCode導入、試作品の本番統合は保留し、llama.cppの高速化・ROCmFP4対応へ復帰する。

AGENTS.md の誤操作防止として root:antigravity / 0440 に加え ext4 の immutable 属性を設定する案を提示。親ディレクトリが書き込み可能なら所有者・モードだけでは unlink/rename を防げない。対象ファイルの設定は実機確認待ちであり、ワークスペース全体や参照用 clone を強制的に保護する境界ではない。

## 17. Antigravity CLI セッションログ調査と初期評価の完了（2026-11-28）

運用者が CLI 終了後に Python sqlite3 の読み取り専用接続と CLI ログのキーワード集計を実行した結果。対象は H0〜H6 と H7〜H8 の2セッション。生ログ・会話DB・認証情報は GitHub へ保存しない。集計値は運用者提供出力に基づき、ChatGPT は実機 DB の原本を直接照合していない。

| 指標 | H0〜H6 | H7〜H8 | 合計 |
|---|---:|---:|---:|
| DB bytes | 6553600 | 1966080 | 8519680 |
| steps | 171 | 36 | 207 |
| gen_metadata | 61 | 10 | 71 |
| executor_metadata | 14 | 2 | 16 |
| step_type 14 | 10 | 2 | 12 |
| step_type 15 | 61 | 10 | 71 |
| step_type 101 | 17 | 1 | 18 |
| step_type 132 | 83 | 23 | 106 |

全 steps は status=3 / step_format=0。error_details、permissions、render_info は全行NULL。task_details は前者3件が非NULL、後者は全NULL。gen_metadata.data、executor_metadata.data、trajectory_metadata_blob.data、steps.metadata、steps.step_payload と非NULL task_details は全て OTHER_BINARY_OR_TEXT（JSON・GZIP/ZSTD magic・候補ZLIBヘッダに該当しない）。Protocol Buffers等の可能性はあるが未確定。step_type 15 件数が gen_metadata 件数と一致し、14 はユーザー指示数と整合するが enum 定義未確認。モデル/API呼出し回数、ユーザーターン数、ツール回数、失敗回数への換算はしない。summaries DB は8会話、FTS 16行。会話本文は取得しない。

| CLI ログのキーワード行数 | H0〜H6 | H7〜H8 |
|---|---:|---:|
| token | 17 | 12 |
| usage | 0 | 1 |
| quota | 34 | 9 |
| cache | 10 | 8 |
| thinking | 0 | 0 |
| latency | 10 | 2 |
| duration | 141 | 30 |
| approval | 1 | 0 |
| permission | 44 | 3 |
| tool_call / compact / compression | 各0 | 各0 |
| error | 11 | 10 |

runner.go:961 の duration 行140/30、latency_breakdown.go:168 の latency 行10/2、quota_manager.go:68 の quota 行33/8。input_loop.go:821 の permission 行41/0、設定管理ソースの permission 行3/3。token/cache は認証・初期化関連の出力を含む可能性があり、使用量と同定できない。duration 行の内容・単位・重複、latency 内訳、実承認待ち時間は今回未解析。permission 行の減少は設定変更後の承認0回と整合するが、作業量が違い比較対照ではない。BLOB 内部形式解析は保留。

H0〜H8 は 5h 約17.03pt（H0開始100%推定）、weekly 4.13pt＋H0未測分。H7/H8 は新規Conversation＋proceed-in-sandbox で承認各0回。実トークン・キャッシュ効率・圧縮・正確な推論/承認待ち時間は不明であり Codex のトークンログと直接比較しない。H8 原版3ファイルとレビューは非公開実験リポジトリの commit 84e4664793a2150e1967554783fdaf62e268799b に保全済み、本番未採用。

導入・運用記録: [ANTIGRAVITY-CLI-SETUP-20261128.md](automation/ANTIGRAVITY-CLI-SETUP-20261128.md)。読み取り専用集計ツール: [inspect_antigravity_logs.py](../../tools/evox2/automation/inspect_antigravity_logs.py)。統合版は模擬 DB/ログで検証済み、実機への適用は未確認。既存の製品コード・安全ゲートは未変更。

初期評価はここで終了。次は現行ブランチと Neon/Sonnet の高速化候補を照合し、ROCmFP4対応またはPP/TG高速化へ進む。OpenCodeの追加導入・Low比較・共通コントローラー本番実装・ログBLOB解析は保留する。

## 18. Hydrogen Medium ROCM-002 最終回帰検証（2026-11-28）

ROCM-002（D0-5）製品統合後の残存回帰検証（`b12709`、IQ3 PLE16 64k / 128k / 256k および Gemma 4 31B Q4_0 QAT 32k、各 1 run）を Antigravity CLI / Hydrogen Medium で実施した。新規ビルド・ソース変更・`test-backend-ops.exe` 実行・自動再試行は禁止とし、事前監査後に運用者の実行承認を得て順次実行した。 [最終回帰検証](B12651-ROCM002-FINAL-REGRESSION-20261128.md)

| 項目 | 起動時 | 事前監査後 | 計測・解析・文書案完成後 |
|---|---:|---:|---:|
| Gemini週間枠残量 | 87.30% | 86.68% | 84.51% |
| Gemini 5時間枠残量 | 100.00% | 97.53% | 88.85% |
| Context使用量 | 0 | 102.6k | 200.8k |
| Agent responses | 0 | 15.2k | 65.7k |
| Tool calls | 0 | 68.5k | 97.7k |
| System messages | 0 | 390 | 17.9k |

- **所要時間と承認回数**:
  - 事前監査: 約 9 分、SSH 承認 7 回
  - 計測・解析・文書案作成: 約 61 分、SSH 承認 12 回
  - 合計: 約 70 分、SSH 承認 19 回（コマンド承認はすべて SSH、その他のコマンド承認は 0 回）
  - 週間枠消費: `2.79` ポイント、5 時間枠消費: `11.15` ポイント
- **計数上の注意**: 所要時間には推論および運用者の承認待ち時間を含む。Context 使用量（`200.8k`）はセッション内の Context 占有量であり、累積処理トークン数とは混同しない。
- **運用上の所見**: 承認回数の多さ（計 19 回）により、運用者が内容を確認せずに承認する習慣が生じる懸念が示された。将来的な改善候補として、安全な固定監査・計測ラッパー単位の承認制御を検討する（今回は承認設定を変更しない）。
- **次工程への引き継ぎ**: 全 4 run 合格により ROCM-002 の基準データが確定した。次工程は **ROCmFP4 FAST HIP-1** とし、HIP 対応完了時点で `batch=2048` 固定・`ubatch 1024 / 2048` の比較と常用 `llama-server` 設定の再評価を予定している。


### 18.1 最終文書化・運用者による確定評価

計測・解析に続いて最終回帰文書の保存まで完了。運用者申告による全工程の評価値を以下に追記する。第18節の途中観測（計測・文書案作成まで）と区別する。

| 指標 | 全工程 |
|---|---:|
| 回帰検証 | 全4 run合格 |
| Gemini週間枠消費 | 4.47ポイント |
| Gemini 5時間枠消費 | 17.86ポイント |
| 最終Context | 261.4k |
| 総所要時間 | 約87分 |
| コマンド承認 | 31回（7＋12＋12） |

最後の文書化だけで承認12回。定型計測・解析のCodex枠節約には成功したが、SSH/Git/転送等の個別承認負担に改善余地あり。安全ルールの緩和を前提としない。生ログ・承認画面の全件独立監査は未実施。技術結果は [最終回帰検証](B12651-ROCM002-FINAL-REGRESSION-20261128.md) を正本とする。

## 19. Codex CLI Astra Medium: HIP-1移植設計（2026-11-28）

製品 a650d641ee99198543697e1e3913c593059721f7、文書基準 105e03dc78de7994ce71e3263349111db5bb65db。週間枠残り18%から設計のみ開始。HIP-1A〜1E（基準、ABI/経路、詳細設計、検証計画、保存）を完了し、[24cb096d](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/24cb096dfe5a39dd7d1f14d3bb659c9ee28fbff1) に文書2件・112行を追加。ChatGPTが compare と両文書を確認。製品ソース変更、実機SSH、ビルド、GPU実行なしとの報告。サブエージェント・中断・再開なし。ThinkPadにチェックポイントを保存。判定 CONDITIONAL GO。

[主設計書](B12651-ROCMFP4-HIP1-DESIGN-20261128.md)・[検証計画書](B12651-ROCMFP4-HIP-VALIDATION-PLAN-20261128.md)。FAST 50件（expert down 48、HC出力投影2）とFP3 PLE head 16件を対応付け、F32/BF16自動選択、ID grouping/同期・融合・capture、device配置、一時変換量（1 expert 6.25 MiB、全512一括3200 MiB）、限定数値ケースを設計。実行時の成立は未確認。

### 19.1 セッションログの集計

別セッションで既存 export_usage.py の自己テストと正規化処理を再利用し、対象JSONL 1本を解析。運用者提供の Markdown・JSON集計結果をChatGPTが確認した。実機生ログは未受領。response_idで重複排除（重複0）、46応答の合計がthread/turn累積値および最終token_countと一致との報告。reasoningはoutputの内数。生ログ・認証情報は保存しない。

| 指標 | 結果 |
|---|---:|
| モデル / effort / CLI | gpt-6.2-astra / medium / 0.172.0 |
| 作業開始〜完了（JST） | 18:49:44.743〜18:58:10.744 |
| 作業時間 | 506.009秒（8分26秒） |
| 応答数 | 46 |
| 入力 tokens | 2,917,794 |
| キャッシュ済み / 非キャッシュ | 2,845,184 / 72,610 |
| cache write | 0 |
| 入力キャッシュヒット率 | 97.5115% |
| 平均入力 | 63,430.30 |
| 出力 / うちreasoning | 14,872 / 142 |
| 合計 tokens | 2,932,666 |
| 最終/最大Context代理値 | 93,491 / 93,491 |
| Context window / compaction | 258,400 / 0 |
| 週間枠（ログ初回→最終） | 使用82→87%、残18→13%、5pt |
| 週間枠（UI申告） | 残18→12%、6pt |
| 通常週間リセット（JST） | 2026-12-03 13:35:58 |
| 5時間枠 | 未取得（全46件 secondary=null、300分窓なし） |
| 個別モデル枠 | 全46件 individual_limit=null |
| シェル / ポーリング | 32 / 7 |
| Gitを含むシェル / コマンド記述箇所 | 17 / 61 |
| GitHub Connector | 4（tree/commit/branch/ref各1） |
| 承認 | 4回、すべてGit関連（運用者申告） |
| SSH / サブエージェント | 0 / 0 |

Context代理値は last_token_usage.total_tokens（応答完了時の入出力合計）、最終入力92,486。UI実測Contextとは区別する。reasoningの142はログ記録値で内部推論量全体を示すと断定しない。週間枠ログは10080分窓・整数ポイント、UIとの差1ptの原因・端数・他作業分の帰属は不明。12/2期限の運用者保有リセット権とは別。Sol/Work/Codex Cloudでも5時間枠表示なしとの運用者報告により、Astra特有とは判断しない。5時間枠そのものの有無は未確定。

| 主作業（概算） | 秒 | 応答 | total tokens | Context代理値 初回→最終 |
|---|---:|---:|---:|---:|
| 必須文書・基準確認 | 85.4 | 11 | 363,260 | 25,112→41,946 |
| donor・製品ソース調査 | 155.5 | 20 | 1,234,301 | 42,216→78,837 |
| ABI・演算経路設計 | 103.9 | 4 | 331,708 | 80,517→85,269 |
| 検証計画・文書作成 | 79.4 | 3 | 269,103 | 89,059→90,561 |
| GitHub保存・照合 | 81.8 | 8 | 734,294 | 91,009→93,491 |

区間は応答記録に基づく概算で作業の重複を含む。シェル終了0が31、非ゼロ1は gh の有無確認。終了0の複合コマンド内にも取得途中のGit object未解決や404等があり、内部失敗総数は未確定。承認イベントはログから取得できず運用者申告を採用。シェル経由commit/push 0、Connector利用で承認負担が少なかった可能性はあるが削減回数は算定不能。

ログ解析タスクは同モデルの別セッションで2分30秒、UI残12→11%。ネットワーク・SSH・元ログ変更なしとの報告。ログ解析自身の詳細token/承認回数は未取得。

## 20. Codex CLI Astra Medium: HIP-1独立レビュー（2026-11-28）

別セッションで前回の固定ソース・文書・donor資料を再利用し、設計を批判的にレビュー。ネットワーク・SSH・製品/設計書変更・実機テストなしとの報告。元設計の全面やり直しは行わない。技術指摘と次回の必須条件は [独立レビュー・HIP-2引き継ぎ](B12651-ROCMFP4-HIP1-INDEPENDENT-REVIEW-20261128.md) に整理。

High 3件（実グラフの非連続top-k ID、量子化選択前の汎用BLAS早期return、expert内部tensorのview/poolメタデータ）、Medium 2件（FP3幅288重複書込み、相殺時の誤差条件と符号付きゼロ）。当初の限定ケース合格だけでは実モデルPPを保証できない欠点を具体化した。ChatGPTが関連ソースを部分照合し、CONDITIONAL GOを維持。実装前にHigh 3件を仕様に反映し、ケース8/9等を改訂する。実機での確認は未実施。

| 指標 | 結果 |
|---|---:|
| UI週間残量 | 11→7%（4pt） |
| 最終ログ観測 | 19:23:26 JST、使用92%、残8% |
| 作業時間 | CLI表示4分9秒 |
| 資料確認〜保存 | 19:19:55〜19:23:46、3分51秒 |
| モデル切替 | 低残量時にLunaへの切替案内1回、Astra Mediumを継続（運用者申告） |
| 詳細token/キャッシュ/承認回数 | 未取得 |

設計・ログ解析・独立レビューを通じUI残18→7%（11pt）。異なるタスクやサービスの枠消費を直接比較しない。レビューで実装阻害の発見があり設計能力・批判的レビュー能力の初期評価は合格。実装能力は未評価。定型実機計測はHydrogen Medium、難しい設計・実装はCodex、調査・独立レビューはNeon等、全体方針・検証計画・文書管理はChatGPTという役割分担を維持。次回HIP-2は利用枠リセット後の新規セッションで開始し、残り7%では別の小規模Work成果物修正を試す予定（結果未取得）。


## 21. Work Astra Medium: 既存Chrome拡張機能の小規模修正（2026-11-28）

リセット前の独立した試用。運用者は Work の既存セッションで、Git管理していない ChatGPT版・llama.cpp版の類似拡張機能2件に同一の日時表示修正を依頼。初回修正依頼9/7、前回9/30、その間に複数のやり取りがあったとの申告。今回の Work 出力画像から、各メッセージ見出しに履歴に記録された日時をJSTで付加、全データ・会話本文のみの両モードに対応、日時欠損時は保存時刻を代入せず日時不明、追加権限なし、既存自動テスト44件通過、日付境界・日時欠損検査、ZIP保存を確認（いずれもWork報告。成果物・テスト原本はChatGPT未監査）。Chrome実機確認は未実施。出力は chat-markdown-v0.2.3.zip / llama-markdown-v0.1.4.zip。ソースは本リポジトリに保存しない。

| 指標 | 結果 |
|---|---:|
| モデル/effort | Astra Medium（運用者申告） |
| UI週間残量 | 7→2%（5pt） |
| 作業時間 | 1分53秒（運用者申告） |
| 添付画像の作業時間表示 | 1分35秒（表示差の理由未確認） |
| コマンド / 編集ファイル | 6 / 4（画像表示） |
| Library | 利用あり |
| 詳細token、キャッシュ、Context、正確な消費量 | 未取得 |

Work側の詳細ログは運用者から利用できず、Work内のモデルに質問しても詳細不明との報告。旧会話・成果物の引き継ぎ、環境の追加Context・キャッシュ効率・利用枠算定等が影響する可能性はあるが原因は未確定。

| 環境・タスク | UI消費pt | 作業秒 | 参考pt/分 |
|---|---:|---:|---:|
| CLI HIP-1設計 | 6 | 506 | 0.71 |
| CLI ログ解析 | 1 | 150 | 0.40 |
| CLI 独立レビュー | 4 | 249 | 0.96 |
| Work 拡張機能2件修正 | 5 | 113 | 2.65 |

Workの時間あたり消費はCLI HIP-1設計の約3.7倍（運用者申告時間で算出）。異なるタスク・セッション・環境、整数UI表示差であり、モデル性能・費用効率の対照実験ではない。時間だけでは処理トークンや利用枠の消費を説明できない。今回の3つのCLIタスクとWork試用の合計はUI残18→2%（16pt）。以降は期限の近い12/2分のリセット権を使用する予定。実際のリセット完了は未確認。HIP-2は新規セッションで開始する方針を維持する。

運用者による後日確認で、ChatGPT版（chat-markdown-v0.2.3.zip）と llama.cpp版（llama-markdown-v0.1.4.zip）の Chrome 拡張機能2件は実機動作確認を完了した。

## 22. HIP-2A実装からHIP-2B独立再レビューまで（2026-11-28）

| 運用者報告の区間 | 終了時の利用枠残量 | 所要時間 |
|---|---:|---:|
| リセット直後 | 100% | — |
| HIP-2A事前監査 | 99% | 40秒 |
| HIP-2A実装 | 86% | 16分18秒 |
| 最終パッチ再生成 | 86% | 33秒 |
| HIP-2B修正 | 77% | 8分1秒 |

リセット後の表示差は合計23ポイント。ChatGPT の独立再レビューでは CPU 参照10件の SHA-256 が一致し、実験版の固定を GO とした。Windows コンパイル、GPU 数値、実モデルは未検証。[レビュー結果・HIP-2C引き継ぎ](B12651-ROCMFP4-HIP2B-REVIEW-HIP2C-20261128.md)

## 23. Hydrogen Medium: HIP-2C / HIP-2D 完了と Astra Medium 実装の補足評価（2026-11-28）

Hydrogen Medium により HIP-2C（テスト版ビルド）および HIP-2D（限定 GPU 数値検証 10 件）を完了した。初回 Preflight 停止の報告、HIP-2C-1A 監査例外の実装・レビュー対応、型名修正（21 箇所）を経て、テスト版ビルド（`a8b8a6ffd4e74f50de9d9d9a1704c47f38c3f959`）と限定 GPU 数値検証 10 件がすべて PASS した。[HIP-2C 記録](B12651-ROCMFP4-HIP2C-BUILD-20261128.md) · [HIP-2D 記録](B12651-ROCMFP4-HIP2D-NUMERICAL-VALIDATION-20261128.md)

| 工程 | 週間枠残量 | 5時間枠残量 | Context | 承認回数 |
|---|---:|---:|---:|---:|
| 開始 | 82.83% | 82.14% | 0 | 0 |
| 初回Preflight | 82.08% | 79.12% | 125.6k | 6 |
| 監査ツール実装 | 80.64% | 73.38% | 164.5k | 8 |
| 最終修正 | 80.00% | 70.80% | 185.2k | 5 |
| commit・初回Build | 77.99% | 95.58% | 242.8k | 17 |
| 型名修正・Build成功 | 76.17% | 90.30% | 268.4k | 6 |
| HIP-2D完了 | 74.33% | 82.98% | 311.7k | 15 |

- **週間枠消費合計**：`8.50pt`（82.83% → 74.33%）、**承認合計**：`57回`（6+8+5+17+6+15）。5 時間枠は途中でリセットされたため、単純な開始・終了差を総消費量としない。
- **Astra Medium 実装の補足評価**：HIP-2A/2B 実装の初回 Windows コンパイルにおいて、未定義 enum 名 `GGML_TYPE_ROCMFP4_FAST`（正：`GGML_TYPE_Q4_0_ROCMFP4_FAST`）が 4 ファイル計 21 箇所で発見された。Hydrogen Medium が演算ロジックを変更せず識別子のみを置換した結果、再ビルドおよび直接 backend 数値検証 10 件がすべて PASS した。

## 24. HIP-2E-1 実装〜HIP-2E-3B 初回直列検証（2026-11-28〜2026-11-29）

### Codex CLI（Astra Medium / Astra Low）

| モデル / effort | 工程 | 週間枠残量 | 所要時間 | 承認回数 |
|---|---|---|---:|---:|
| Astra Medium | HIP-2E-1 実装 | 73% → 67%（6pt） | 8分25秒 | 0 |
| Astra Low | commit・push のみ | 67% → 65%（2pt） | 1分34秒 | 0 |

### Hydrogen Medium（HIP-2E-2 〜 HIP-2E-3B 初回直列検証）

| 工程 | 週間枠残量 | 5時間枠残量 | Context | 承認 |
|---|---:|---:|---:|---:|
| 前回文書保存後 | 73.25% | 78.64% | 333.8k | 5 |
| 再開時 | 73.89% | 79.21% | 333.8k | 0 |
| HIP-2E-2 | 72.36% | 73.10% | 363.3k | 4 |
| 監督実装 | 71.88% | 71.18% | 394.6k | 3 |
| レビュー対応 | 69.94% | 63.42% | 444.5k | 7 |
| 最終修正 | 68.93% | 60.62% | 483.5k | 3 |
| 単一ケースsmoke | 68.19% | 58.42% | 37.8k | 4 |
| 全体直列検証 | 67.93% | 57.34% | 55.1k | 1 |

- **Context 圧縮と利用枠計算の注記**：最終修正（483.5k）から単一ケース smoke（37.8k）の間で Context の圧縮が発生した。また、前回文書保存後（73.25% / 78.64%）から再開時（73.89% / 79.21%）にかけて週間枠・5時間枠ともに増加しているが、これは表示値の自然回復であるため、利用枠消費は再開時の値（73.89% / 79.21%）を基準に算出した（再開後合計：週間枠 `5.96pt`、5時間枠 `21.87pt`、承認 `22回`）。
- **全体直列検証の効率**：今回の直列検証では週間枠 `0.26pt`（68.19% → 67.93%）、承認 `1回` で 12 ケースを実行し、12 件目（`S-HC-PIN`）の異常で安全停止した。[HIP-2E-3B 記録](B12651-ROCMFP4-HIP2E3B-VALIDATION-20261129.md)

## 25. HIP-2E-4A〜4D 調査・実装・ビルド・全 14 ケース直列検証（2026-11-29）

### Codex CLI（Astra Medium / Astra Low）

| モデル / effort | 工程 | 週間枠残量 | 所要時間 | Context |
|---|---|---|---:|---:|
| Astra Medium | HIP-2E-4A 調査 | 65% → 63% | 3分44秒 | 62.3k |
| Astra Medium | HIP-2E-4B 実装 | 63% → 59% | 4分39秒 | 105k |
| Astra Low | commit | 59% → 59% | 56秒 | 108k |

- Astra Low の使用量表示が `59% → 59%` と変化しなかったことを、実消費ゼロとは解釈しない。

### Hydrogen Medium（HIP-2E 初回結果保存〜HIP-2E-4D）

| 工程 | 週間枠開始→終了 | 5時間枠終了 | Context終了 | 承認 |
|---|---|---:|---:|---:|
| HIP-2E初回結果保存 | 67.93→67.20% | 52.44% | 96.3k | 6 |
| HIP-2E-4C | 67.30→63.30% | 85.09% | 182.9k | 18 |
| HIP-2E-4D | 63.30→63.02% | 82.87% | 201.8k | 2 |

- **中断・再開とキャッシュ注記**：HIP-2E-4C 開始前に一晩の中断があり、同じ Hydrogen セッションを再開した。再開時の週間枠は `67.30%`、5 時間枠は `100%`、Context は `96.3k` であった。再開に伴う入力キャッシュの失効は可能性として記録するにとどめ、確定事項とはしない。

### 監督ツールによる承認回数の比較

| 検証段階 | 実行ケース・回収内容 | 承認回数 |
|---|---|---:|
| **HIP-2D**（`run_hip2d_case.py`） | 10 ケース実行 | 15 回 |
| **HIP-2E 初回**（`run_hip2e_suite.py`） | 12 ケース実行、12 件目の異常で安全停止 | 1 回 |
| **HIP-2E-4D**（`run_hip2e4_suite.py`） | 14 ケース実行、56 原ログ一括回収 | 2 回 |

## 26. HIP-3A実装・HIP-3B独立レビュー・HIP-3B-1修正（2026-11-29）

| モデル / effort | 週間枠表示 | 作業時間 | Context表示 | 追加承認 |
|---|---|---|---|---:|
| Codex Sol High | 59% → 56%（3 pt） | Codex表示13分33秒、作業報告12分30秒 | 185K used / 475K | 0 |
| Codex CLI Astra Medium | 56% → 51%（5 pt） | Codex表示6分40秒、原報告初稿まで6分16秒 | 104K used / 258K | 0 |
| Antigravity Cloud Neon Medium | Gemini Web週間61% → 59%（暫定2 pt）、5時間78% → 70%（暫定8 pt） | 約10分 | 未確認 | 0（設定default） |
| Codex Sol Medium | 開始51%。終了値は運用者が後日追記 | 文書作成時点で5分08秒 | 取得不能 | 0 |

- **Sol High / HIP-3A**。実機SSH14回。変更9ファイル、817追加・3削除。一時mockのヘッダー不足で初回コンパイル失敗1回、修正後成功。実機SSH・push失敗0回。[実装記録](B12651-ROCMFP4-HIP3A-IMPLEMENTATION-20261129.md)
- **Astra Medium / HIP-3B**。読取りSSH2回。CPU比較の失敗・再実行0回。Critical 0 / High 1 / Medium 2 / Low 1。GO。実機TheRock SDKヘッダーを確認。監督合否契約と原ログ転送照合、負例の証明力を指摘。[原報告書](HIP-3B-INDEPENDENT-REVIEW-20261129.md)
- **Neon Medium Cloud / HIP-3B**。コマンド40回、初回の未取得SHA確認で失敗1回、ファイル閲覧13回、Web検索1回、実機SSH0回。Critical 0 / High 0 / Medium 3 / Low 4。GO。CPU参照hash6/6、ホストdecoder 8,192出力一致。HIPエラー状態、末端負例の偽陽性、将来のintegrated=trueを独自指摘。CLI小数点以下の使用量は未確認で後日追記予定。[提供要約と原本の保存状況](B12651-ROCMFP4-HIP3B-INDEPENDENT-REVIEW-20261129.md)
- **Sol Medium / HIP-3B-1**。実装pushと事後照合までの実機SSH10回（うちSDKヘッダー読取りのパス解釈エラー1回、別コマンドで再実行し成功）。controllerのツール状態復元前の呼出し失敗1回。CPU検査の意図的な故障注入5件がテストで拒否された。Windows HIPビルド・実機GPU実行は0。[修正記録](B12651-ROCMFP4-HIP3B1-REVIEW-FIXES-20261129.md)

Context表示は累積APIトークン消費量とは区別する。CodexとAntigravityの利用枠%は共通のトークン尺度に換算しない。Astraの実機SDK確認とNeonの公開資料確認は環境差を含む。指摘件数だけではレビュー能力を比較できない。Neonのcapture除外の性能影響なしとの見解は未証明。両レビューでGPU数値は未検証。今回の各モデル評価は単一タスクに基づく暫定記録。

## 27. HIP-3B-1/3C-1 実績と HIP-3C-1A 依存監査例外追加（2026-11-29）

| モデル / effort | 工程 | 利用枠変化・確認値 | 作業時間・Context | SSH / 承認 / 失敗 |
|---|---|---|---|---|
| Codex Sol Medium | HIP-3B-1 | Codex週間枠 51% → 50%（表示上 1 pt） | 6分31秒、継続セッション全体 234K / 475K | SSH 15回、追加承認 0回 |
| Antigravity Cloud Neon Medium | HIP-3B | CLI確認値：Gemini週間 58.99%（前回 61.99% との差 3.00 pt）、5時間 69.75% | — | — |
| Antigravity CLI Hydrogen Medium | HIP-3C-1 | Gemini週間 58.99% → 57.50%（1.49 pt）、5時間 69.75% → 63.80%（5.95 pt） | Context 127.2K (12.1%)、Tool calls 83.0K、Agent responses 23.3K、User messages 4.2K | SSH 11回、実承認 10回（運用者確認済み）、コマンド実行 18回、報告上の失敗 4回 |
| Antigravity CLI Hydrogen Medium | HIP-3C-1A | 開始時 Gemini週間 57.50%、5時間 63.80%（終了時残量は運用者確認または後日追記） | 継続セッション | 依存入力監査例外追加・回帰テスト・push・文書保存 |

- **Neon Medium Cloud / HIP-3B 注記**：CLI の `3.00 pt` は他の Gemini 利用がないことを前提とした消費値。Web 版の `61% → 59%`、`78% → 70%` は整数表示の観測値として保全する。
- **Hydrogen Medium / HIP-3C-1 注記**：依存入力監査（`Evox2.DependencyCache.psm1`）の未許可 blob 検出により正常に安全停止し、ビルドは未実施。
- **HIP-3C-1A 実績**：`Evox2.DependencyCache.psm1` と `Test-Evox2DependencyInputs.ps1` に HIP-3 blob 例外を追加し、両 worktree で回帰テスト通過、`main` (`d5819dbee`) と実験ブランチ (`ce6ce3646`) へ push・blob 一致を確認。ビルド・GPU 実行は未実施。[監査記録](B12651-ROCMFP4-HIP3C1-PREFLIGHT-AUDIT-20261129.md)
- コンテキスト使用量（`127.2K` 等）を累積 API トークン消費と混同しない。

## 28. Hydrogen Medium HIP-3C-1 〜 HIP-3E 実績・承認回数集約（2026-11-29）

| 工程 | 週間枠開始→終了 | 5時間枠開始→終了 | 手動承認 |
|---|---|---|---:|
| HIP-3C-1 | 58.99→57.50 | 69.75→63.80 | 10 |
| HIP-3C-1A | 57.50→55.42 | 63.80→52.48 | 約9 |
| HIP-3C-2〜4 | 55.42→52.66 | 52.48→41.43 | 約21 |
| HIP-3D-1 | 52.66→51.59 | 41.43→37.14 | 0 |
| HIP-3D-1A | 51.59→50.57 | 100.00→95.91 | 0 |
| HIP-3D-1B / 2 | 50.57→49.59 | 95.91→92.02 | 1 |
| HIP-3E | 49.59→48.78 | 92.02→88.78 | 1 |

- **5時間枠リセット注記**：HIP-3D-1A 開始前に 5 時間枠が `100.00%` にリセットされた。
- **承認回数の計上基準**：承認回数は運用者の実測値を優先し、`BypassSandbox` 指定回数とは区別する。HIP-3C-1A および HIP-3C-2〜4 では運用者が数え忘れている可能性があるため概数（「約9」「約21」）として記録する。
- **Hydrogen 累計（HIP-3C-1 〜 HIP-3E）**：
  - 週間枠消費：`10.21` ポイント（`58.99% → 48.78%`）
  - 手動承認：約 `42` 回（ビルド工程約 `40` 回、監督ツール作成・修正・pre-audit・GPU 検証合計 `2` 回）
  - 最終コンテキスト（HIP-3E 完了後 / HIP-3F 開始時）：`434.5K`（`41.4%` 使用）
  - HIP-3E 内部の SSH `10` 回・SCP `1` 回を単一承認操作（`1` 回）に集約した。[HIP-3C ビルド記録](B12651-ROCMFP4-HIP3C-BUILD-20261129.md) · [HIP-3D/E 検証記録](B12651-ROCMFP4-HIP3DE-VALIDATION-20261129.md)

### 運用者の所感

- 個別の承認が 10 回を超えたあたりから、承認対象の詳細を十分に読まなくなる傾向があった。
- 承認回数の増加は単なる操作負担ではなく、承認疲れによって実質的な安全監督を弱める可能性がある。
- 事前レビュー済みの限定監督ツールに実機操作を集約し、ローカル実装・mock、pre-audit、GPU 検証を分離する方式では、sandbox や権限設定を緩和せず承認回数を減らせた。
- 今後、ビルドやベンチマークにも同様の監督方式を検討する。
- この改善はモデルの能力だけでなく、実行ハーネスと承認方式による違いとして評価する。

## 29. HIP-3F/F-1 保存完了・週間枠確定（2026-11-29）

運用者確認：当日のAntigravity Geminiモデル枠を使用した作業はNeon Medium CloudのHIP-3BレビューとHydrogen Medium CLIの一連のHIP-3工程のみ。通常のGeminiチャットも利用したが、運用者の観測では別枠とみられる。正式なサービス仕様の確認ではない。第26・27節のWeb整数表示と暫定値は当時の観測として保持し、Neonの週間枠消費はCLI表示差 `61.99% → 58.99% = 3.00pt` として確定する（当該利用範囲に基づく帰属）。5時間枠のレビュー開始時の精密値は未取得。Neonの[レビュー全文](B12651-ROCMFP4-HIP3B-NEON-CLOUD-REVIEW-20261129.md)を追加保存した。

| 工程 | 週間枠開始→終了 | 消費pt | 5時間枠開始→終了 | 消費pt | Context終了 |
|---|---|---:|---|---:|---|
| HIP-3F | 48.78→46.35% | 2.43 | 88.78→79.03% | 9.75 | 41.7K（4.0%、自動圧縮後） |
| HIP-3F-1 | 46.35→45.53% | 0.82 | 79.03→75.76% | 3.27 | 80.3K（7.7%） |

- HIP-3F：50ファイルのローカルコミットを作成。原ログ36件のSHA256SUMS・遠隔hash照合、復元mock16/16 PASS。ThinkPadの直接push認証が未設定で停止。HTTPSのユーザー名入力待ちとSSHのホスト鍵確認待ちはキャンセルし、認証設定は変更しなかった。実機SSH/SCPなし。正確な作業時間・手動承認回数は未取得。434.5Kから41.7Kへ自動圧縮されcheckpointが生成されたが、累積token消費や週間枠の回復を意味しない。
- HIP-3F-1：17:24:24〜17:27:38 JST（3分14秒）。SCP1回、SSH3回（事前検証時の引用符/エスケープ不備による失敗2回、成功1回）。第2試行は外側終了コード0でも内部fetch失敗・push拒否だったため、内部コマンド結果の検査が重要。認証変更なし。BypassSandbox指定6回、実手動承認回数は未確認。bundle転送とfast-forward pushに成功、GitHub取得後の50/50 blob、固定7ファイル、原ログ36/36の生バイト照合成功との報告。保存commit [049e3a62](https://github.com/ariera-j/llama.cpp-evox2-windows/commit/049e3a6247701c4b4f5e87c483c0a1b9d9e96b2a)。製品・実験ブランチ、既存worktreeは未変更。

| モデル / effort | 週間枠開始→終了 | 消費pt |
|---|---|---:|
| Codex Sol High / HIP-3A | 59→56% | 3 |
| Codex Astra Medium / HIP-3B | 56→51% | 5 |
| Codex Sol Medium / HIP-3B-1 | 51→50% | 1 |
| Antigravity Neon Medium Cloud / HIP-3B | 61.99→58.99% | 3.00 |
| Antigravity Hydrogen Medium CLI / HIP-3C-1〜3F-1 | 58.99→45.53% | 13.46 |

Codex計9pt（整数表示差）、Antigravity Gemini計16.46pt（61.99→45.53%）。5時間枠は途中でリセットされており単純な全工程の開始終了差を消費量としない。第28節の実手動承認約42回はHIP-3Eまでの値で、HIP-3F/F-1の未取得分を推測して加えない。サービス間のptは共通のトークン尺度ではない。

運用者方針：ThinkPadのエージェントにGitHub書込み認証を追加せず、既存EVO-X2認証を使用してpushする。controller側で作成したコミットは必要に応じてgit bundleで転送する。[運用ルール](automation/AGENT-RULES.md)・[転送手順](automation/RUNBOOK.md#controller-で作成したコミットの-evo-x2-経由-push)参照。実機操作集約と承認疲れ対策は継続する。

## 30. HIP-I1 / HIP-I2 累積回帰検証のエージェント評価（2026-11-29）

HIP-2（14 ケース）と HIP-3（9 ケース）の同一 SHA（`ce6ce3646d7da98b028447b8f42697c78f26f897`）・同一テストビルド（`build-h3t`）による累積 23 ケース直列 GPU 回帰検証について、監督ツール準備（HIP-I1-A/B・C-1）、実機 `pre-audit-only`（HIP-I1-D）、実機 23 ケース検証（HIP-I2）の消費枠・実績を記録する。 [HIP-I1/I2 検証記録](B12651-ROCMFP4-HIP-I1-I2-CUMULATIVE-VALIDATION-20261129.md) · [監督ツール・成果物](../../tools/evox2/experiments/hip-i/README.md)

### Codex Sol Medium（HIP-I1-A/B・C-1）

| 工程 | 週間枠開始→終了 | 消費pt（表示差） | 作業時間 | Context | SSH / SCP | 手動承認 |
|---|---|---:|---:|---:|---:|---:|
| HIP-I1-A/B | 50%→47% | 3 | 17分53秒 | 186K / 475K | 5 / 0 | 0 |
| HIP-I1-C-1 | 47%→45% | 2 | 約7分 | 244K / 475K | 0 / 0 | 0 |

- HIP-I1-A/B：初回指定 `main` 未取得による停止後、GitHub と照合し `origin/main` のみ fetch。オフライン mock `16/16 PASS`。
- HIP-I1-C-1：独立レビュー指摘 5 件に対応し、監督ツール `+99/-22` 行、mock `+186/-7` 行、対応記録 `+54` 行を追加。オフライン mock `24/24 PASS`（`pwsh 7.4.11` 環境）。
- **Codex 累計**：週間枠 `5 pt`、手動承認 `0 回`。

### Antigravity Hydrogen Medium（HIP-I1-D・HIP-I2）

| 工程 | 週間枠開始→終了 | 消費pt | 5時間枠開始→終了 | 消費pt | Context | SSH / SCP | 手動承認 |
|---|---|---:|---|---:|---:|---:|---:|
| HIP-I1-D 初回 | 45.53%→45.44% | 0.09 | 75.76%→75.38% | 0.38 | 49.5K | 0 / 0 | 0 |
| HIP-I1-D 再開 | 45.44%→45.19% | 0.25 | 75.38%→74.39% | 0.99 | 77.7K | 1 / 0 | 1 |
| HIP-I2 | 45.19%→44.92% | 0.27 | 74.39%→73.33% | 1.06 | 109.6K | 24 / 23 | 1 |

- HIP-I1-D 初回：Codex 側 ZIP へのアクセス不可（権限・sandbox 変更なし）で正常な安全停止。運用者が手動コピーおよび BIOS UMA 96 GB を確認。
- HIP-I1-D 再開：作業時間約 2 分 20 秒（`pre-audit` 実測約 21.03 秒）、実機処理失敗 `0` 回、mock `22 PASS / 2 SKIP`（`pwsh` 未導入のため）、`PRE_AUDIT_PASS`。
- HIP-I2：controller 実行 `267.716` 秒、子プロセス実行合計 `7.379` 秒、失敗 `0` 回、`23/23 PASS`。
- **Hydrogen 累計**：週間枠 `45.53%→44.92%`（`0.61 pt`）、5 時間枠 `75.76%→73.33%`（`2.43 pt`）、手動承認 `2 回`。

> [!NOTE]
> Codex と Antigravity の利用枠 `pt` は共通のトークン消費尺度として扱わない。また、Context 表示は累積 API トークン消費量とは区別する。

## 31. HIP-I3 設計・診断実装・外部安全監督・Windows非モデル検証のエージェント評価（2026-11-30）

HIP-I3-A（設計）、B1/B1-1（診断ソース・独立判定器）、B2/B2-1（外部安全監督）、C2-A〜D4-B（Windows 非モデル準備・ネイティブイベント・通常 dummy・故障注入 D1〜D4）の消費枠・実績を記録する。 [HIP-I3 確定記録](B12651-ROCMFP4-HIP-I3ABC2-VALIDATION-20261130.md) · [成果物・原ログ](../../tools/evox2/experiments/hip-i3/README.md)

### Codex（I3-A・B1/B1-1・B2/B2-1）

| 工程 | モデル | 週間枠開始→終了 | 消費pt | 作業時間 | SSH | 手動承認 |
|---|---|---|---:|---:|---:|---:|
| I3-A | Astra Medium | 45→40% | 5 | 6分55秒 | 8 | 0 |
| B1 | Sol High | 40→37% | 3 | 約23分 | 4 | 0 |
| B1-1 | Sol Medium | 37→36% | 1 | 約8分 | 0 | 0 |
| B2 | Sol Medium | 36→33% | 3 | 約23分 | 4 | 0 |
| B2-1 | Sol Medium | 33→31% | 2 | 約11分 | 0 | 0 |

- **Codex 累計**：週間枠 `14 pt`、作業時間 約72分、SSH `16 回`、SCP `0 回`、手動承認 `0 回`。

### Antigravity Hydrogen Medium（C2-A〜D4-B）

| 工程 | 週間枠開始→終了 | 5時間枠終了時 | Context | 作業時間 | SSH / SCP | 手動承認 |
|---|---|---|---:|---:|---:|---:|
| C2-A | 43.63→42.47% | 95.39% | 118.6K | 約12分 | 8 / 1 | 9 |
| C2-B | 42.47→42.17% | 94.16% | 136.7K | 約4分 | 1 / 0 | 1 |
| C2-C | 42.17→40.92% | 89.19% | 164.8K | 約5分 | 5 / 2 | 6 |
| D123 | 40.92→39.61% | 83.94% | 198.1K | 約6分 | 8 / 4 | 8（BypassSandbox 9） |
| D4-A | 39.61→38.92% | 81.19% | 216.3K | 約3分 | 3 / 1 | 4 |
| D4-B | 38.92→38.70% | 80.31% | 236.0K | 約3分 | 1 / 1 | 2 |

- **Hydrogen 累計**：週間枠 `4.93 pt`（前回確認時との差）、作業時間 約33分、SSH `26 回`、SCP `9 回`、運用者による手動承認 `30 回`。
- C2-A の 5 時間枠は途中でリセットされたため、全体の 5 時間枠消費量は確定できない。
- D123 の手動承認回数は運用者集計 `8 回`、Hydrogen の `BypassSandbox` 集計 `9 回` であり、双方を区別して記録する。
- C2-A の引用符等のコマンドエラー 4 件、D123 のローカル集計 `StopIteration`、D4-B の `OpenEventW` エラー 123（`ERROR_INVALID_NAME`）は、いずれも実機試験本体の失敗（0 件）と区別する。
- Context 使用量は累積 API トークン消費量と混同しない。

## 32. HIP-I3-C3 再開監査・B-5 時計修正・実監視検証のエージェント評価（2026-12-04）

R4-R4（時刻補正対応再開監査）、R4A-5（実機再開監査・GPU 13 証跡採取）、B-5（ADLX tick 時計 68 ms 限定修正）、R4B-1（D3DKMT 実ロード DLL 取得・配置準備）、R4B-2（SDK 正本 D3DKMT 確定・3 ファイル配置・PS 5.1 単独疎通・`live-host-only` 正常系 PASS）、C3-D（`ram-update-stall` 安全停止 PASS）の実績を記録する。 [HIP-I3-C3 累積検証記録](B12651-ROCMFP4-HIP-I3-C3-VALIDATION-20261204.md)

| 工程 | エージェント / モデル | 週間枠開始→終了 | 5時間枠開始→終了 | 手動承認（運用者） | BypassSandbox 記録 | 備考 |
|---|---|---|---|---:|---:|---|
| R4-R4 | Codex (Sol Medium/High) | 86% → 84% | — | 1 | — | ThinkPad 判定器時刻補正対応・118 テスト独立検証 |
| R4A-5 | Antigravity Hydrogen Medium | 58.93% → 56.50% | 100% → 94.11% | 21 | 21 | 再開監査 CLEAR・GPU 13 証跡採取（補助依存不足等で試行回数増） |
| B-5 | Antigravity Neon Medium | 56.50% → 54.76% | 94.11% → 87.14% | 1 | 1 | オフライン最小修正（+2/-1 行）・境界値/回帰/replay 検証 |
| R4B-1 | Antigravity Neon Medium | 54.76% → 52.61% | 87.14% → 78.53% | 4 | 4 | 実機再試行 0 回（D3DKMT 定数不一致により `ok=false`・14 role 課題は R4B-2 で解消） |
| R4B-2 | Antigravity Neon Medium | 52.61% → 51.30% | 78.53% → 71.29% | 10 | 10 | SDK 正本 D3DKMT `ok=true`・3 ファイル配置・単独疎通・`LIVE_HOST_ONLY_PASS`（実機再試行 0 回） |
| C3-D | Antigravity Neon Medium | 51.30% → 49.69% | 71.29% → 64.86% | 4〜5（記憶） | 5 | `ram-update-stall` 1 回実行で `LIVE_HOST_STOP_PASS`（実機再試行 0 回） |

- 各工程は実装・オフライン検証・実機探索・定型実行など難易度が異なるため、上記数値からモデル間の一般的な優劣を断定しない。
- Codex と Antigravity の利用枠 `%` は共通のトークン消費尺度として扱わない。

## 33. HIP-I3-C3-E〜B1-2E-E のエージェント評価・失敗記録（2026-12-04〜2026-12-05）

C3-E（GitHub 保存）、B1-2A-R1〜B1-2D-B（診断互換修正・HIP API 実測・64 MiB 限定 GPU 試験）、B1-2E-A〜B1-2E-E（実モデル load-only・初回短時間推論・32k/64k 計測・旧 IQ3 対照計測）の実績を記録する。 [B1-2〜B1-2E-E 累積検証記録](B12651-ROCMFP4-HIP-I3-B1-2-VALIDATION-20261205.md)

- **記録方針**: 手動承認・BypassSandbox 操作記録・会話承認・再試行・モデル実行回数・外部通信障害を区別し、運用者記録と操作ログに差がある場合は双方を保全する。不明値は推定で補完しない。

### 33.1 Codex（Sol High / Medium：B1-2D-A・B1-2E-A 設計・overlay 実装）

- **対象工程**: B1-2D-A（195 pin・B-5 監督差分 overlay 実装）、B1-2E-A（実モデル load-only driver/監督差分 overlay・`model_load_audit.py` 実装）。
- **実績**: 独立レビューで両 overlay とも採用（B1-2D-A は PASS、B1-2E-A は CONDITIONAL GO）。利用枠消費・手動承認数の詳細数値は当セッション入力に含まれていないため未確定のまま保持。

### 33.2 Antigravity Neon Medium / Hydrogen Medium（C3-E〜B1-2E-E）

| 工程 | モデル | 週間枠開始→終了 | 5時間枠開始→終了 | Context | 手動承認（運用者） | 操作記録 (BypassSandbox) | モデル実行 / 再試行 | 備考・障害 |
|---|---|---|---|---|---:|---:|---:|---|
| C3-E / B1-2A〜B1-2D-B / B1-2E-A | Neon Medium *(B1-2E-A は Codex 併用)* | 未確定 | 未確定 | 未確定 | 未確定 | 各 ZIP 参照 | 各1回 / 0 | C3-E GitHub 保存完了、B1-2A-R1 環境不足 HOLD→R2 ビルド完了、B1-2C/D-B 64 MiB PASS |
| **B1-2E-B1** | Neon Medium | `38.24% → 33.86%` | `100% → 83.36%` | `354.8K → 450.7K` | `12` | — | ビルド1 / 0 | 自律修正 3 回（新 boot 再適格化・SetupAPI・`c5:00.0` vs NPU `c6:00.1`）、C++ リビルドやり直し 0 回 |
| **B1-2E-B2** | Neon Medium | `33.86% → 31.64%` | `83.36% → 74.47%` | `450.7K → 104.7K` *(圧縮あり)* | 約 `6` | `6` | 1 / 0 | 配置 `PLACEMENT_PASS`、C3 公式 `FAIL/HOLD`（postflight ADLX 1 ms 超過 + RAM 回復未達） |
| **B1-2E-C** | Neon Medium | `31.64% → 29.26%` | `74.47% → 65.96%` | `104.7K → 208.7K` | `14` 以上 | `16` *(差は未確定)* | 1 / 0 | 進捗確認 1 回。推論本体 OK 後に補助スクリプト `ConvertTo-Json` ハング（PID 9856 停止・回復済み） |
| **B1-2E-D** | Hydrogen Medium | `29.26% → 27.93%` | `65.96% → 58.82%` | `208.7K → 279.8K` | 約 `5` *(数え忘れ可能性あり)* | `8` | 2 (32k/64k) / 0 | 補助修正 0 回、後処理ハング再発なし。外部 Wi-Fi ルータ障害 1 件（resume 後重複実行なし） |
| **B1-2E-E** | Hydrogen Medium | `27.93% → 27.26%` (`0.67 pt`) | `58.82% → 100%` *(外出中回復・算出不可)* | `279.8K → 316.1K` | 今回未報告 | `6` | 1 (32k) / 0 | 補助修正 0 回、通信障害 0 回。外出中に完了（Matrix `4.21` 分）。UMA96GB で一時空き RAM `<4 GiB` 79 件 |

- **外部ネットワーク障害の扱い**: B1-2E-D の通信断は ThinkPad–EVO-X2 間（LAN 直結）ではなく外部 Wi-Fi ルータ側の障害であり、復旧後の resume で既存 RunId の重複実行を行わずログ回収から継続できた。

### 33.3 将来の改善候補（列挙のみ・詳細分類と整備は後続タスク）

1. PowerShell 5.1 / 7 互換性
2. Windows 実機テスト専用領域
3. SSH クォート・依存閉包
4. 成功済みビルド環境再利用
5. GPU 再識別・新 boot 処理
6. ADLX 時計ドメインと QPC 変換
7. 不要な postflight 待機
8. RAM 回復判定
9. 実行中安全床監視と停止
10. `ConvertTo-Json` 巨大オブジェクト問題
11. 承認集約
12. 通信切断・resume

---

## 34. HIP-4A〜HIP-4C-4-R2 のエージェント評価記録（2026-12-05〜2026-12-06）

HIP-4A（性能原因調査・見積り）から HIP-4C-4-R2（32k/64k OFF/ON 全4条件で推論・終了後回復を確認、公式判定は 2件 PASS [`32k-on`, `64k-off`]・2件 HOLD [`32k-off` SPP, `64k-on` SC15 + Defender 更新による性能外乱の可能性]、HIP-4C-5 は成果保存・BACKLOG 整理工程）までの 15 工程について、担当モデル、利用枠、手動承認回数、失敗・補助修正、役割分担の実績を記録する。[TG 直接 dot 検証記録](ROCMFP4-FAST-PLE16-HIP-TG-DIRECT-DOT-VALIDATION-20261206.md) · [BACKLOG](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md)

- **記録方針**: 運用者報告の手動承認回数、`BypassSandbox` / 操作グループ数、補助修正・ローカル失敗・実機再試行を区別し、原記録に存在しない利用枠・Context・所要時間は推定で補完せず `未確定` として扱う。

### 34.1 工程別実績一覧

| 工程 | 担当モデル | 主な作業内容 | 手動承認（運用者報告） | 操作記録 / 再試行 / 補助修正 |
|---|---|---|---:|---|
| **HIP-4A** | Codex (Sol High/Medium) | HIP 移植後 FAST 性能低下の静的分析・論理転送量試算 | 原記録参照（SSH 0） | ThinkPad ローカル静的解析・文書 ZIP 公開（実機操作 0） |
| **HIP-4B-1** | Codex (Sol High/Medium) | TG-A0 単体ベンチ C++ 設計・CPU 参照器・OFFLINE 検証 | 原記録参照（SSH 0） | ThinkPad ローカル実装・CPU 検証（実機操作 0） |
| **HIP-4B-2** | Gemini 4 Neon Medium | TG-A0 単体 EXE 分離ビルド・初回 GPU 数値検証 | 約 11 回 | 補助修正 1 回（PS 5.1 `.Handle` + Python CPU 参照）、GPU 試行 1 回 / 自動再試行 0 回 |
| **HIP-4B-3** | Gemini 4 Hydrogen Medium | 既存 EXE による `fixed`/`rotate` 初回単体ベースライン計測 | 13 回 | 実機失敗 0 回、基準計測完了 |
| **HIP-4B-4A** | Codex (Sol High/Medium) | HIP Event 診断計器 v1 パッチ・解析器・モック設計 | 原記録参照（SSH 0） | オフライン検証・独立レビュー PASS |
| **HIP-4B-4B** | Gemini 4 Neon Medium | 診断版 HIP DLL 分離ビルド・計器 OFF/ON 比較 | 9 回 | 負値 `hipEventElapsedTime`・約 15% 擾乱を実機で特定 |
| **HIP-4B-4C** | Codex (Sol High/Medium) | 診断計器 v2 修正（生 float32 保持・`PARTIAL`・ASan/UBSan モック） | 1 回 | 独立 ASan/UBSan + replay 検証 PASS |
| **HIP-4B-4D** | Gemini 4 Neon Medium | 計器 v2 増分ビルド・6 run 直列再計測（SGEMM/dequant/D2H/H2D 内訳確定） | 6 回 | OFF 3 件 PASS / ON 3 件 `PARTIAL`、自動再試行 0 回 |
| **HIP-4C-1** | Codex (Sol High/Medium) | TG 直接 dot wave32 限定カーネル実装・CPU 模擬テスト | 1 回 | 独立レビュー・追加 fixture 適用・CPU 模擬 PASS |
| **HIP-4C-2** | Gemini 4 Neon Medium | 直接 dot 分離ビルド・数値/dispatch/fallback/OFF-ON 全 9 run | 6 回 | 全 9 run PASS（実モデル移行前の単体検証完了） |
| **HIP-4C-3** | Gemini 4 Hydrogen Medium | 独立プロセス反復比較（初回） | 4 回 | Run 2 で `Security-SPP 16384`（GPU 終了 11.249 秒後）により正規 HOLD |
| **HIP-4C-3-R1** | Gemini 4 Hydrogen Medium | SPP `16384/16394` 限定許可 + 12 独立プロセス反復計測 | 約 3 回 | 12/12 一発 PASS（補助修正 0 回、自動再試行 0 回） |
| **HIP-4C-4** | Gemini 4 Hydrogen Medium | 実モデル Phase A (`ctx=2048`) + Phase B (`32k-off` 後に HOLD) | 17 回 | Phase A PASS (`24.98 tok/s`)、Phase B `32k-off` 後に SPP 2 件 HOLD（6 操作グループ集約） |
| **HIP-4C-4-R1** | Gemini 4 Hydrogen Medium | Phase B イベント修正後 `32k-on` PASS / `64k-on` HOLD | 原記録参照（4 操作グループ） | 補助修正 0 回、自動再試行 0 回（`64k-on` で `SC15` + WU Defender 3 件） |
| **HIP-4C-4-R2** | Gemini 4 Hydrogen Medium | `SecurityCenter Id=15`・相関 WU 分離 + `64k-off` 単発補完 | 7 回 | 補助修正 2 回（`run_ps_file` UTF-8 + `Id=44` 相関条件）・`gap` DCOM 10016 分離後 `64k-off` 一発 PASS |

*(注: HIP-4A / 4B-1 / 4B-4A / 4C-4-R1 の承認回数や各工程の詳細コンテキスト・利用枠%・所要時間は原セッション外／一部未集計のため `原記録参照` または未確定とし、推測補完しない。)*

### 34.2 役割分担の評価と今後の評価候補

- **Codex Sol (High / Medium)**: 静的性能解析（`HIP-4A`）、C++ カーネル・診断計器設計と ASan/UBSan モック検証（`4B-1`, `4B-4A`, `4B-4C`, `4C-1`）など難度の高い設計・実装工程で高い一次品質を発揮した。
- **Gemini 4 Neon Medium**: Windows 分離ビルド、PS 5.1 `.Handle` / ABI / 負値診断現象の切り分けなど実機ビルド・初期異常対応工程（`4B-2`, `4B-4B`, `4B-4D`, `4C-2`）を担い、実機異常の原因特定に貢献した。
- **Gemini 4 Hydrogen Medium**: 成功済み計測経路の再利用・反復計測・実モデル補完（`4B-3`, `4C-3-R1`, `4C-4-R1`, `4C-4-R2`）において承認集約と安定完走に高い効率を示した（例: `4C-3-R1` は約 3 回承認で 12/12 一発 PASS）。
- **Colab Qwen4（今後の独立評価候補）**: 文書調査・整理用途での Colab Qwen4 試行は今後の独立評価候補として位置づける（今回の HIP-4 実機検証・性能数値とは一切混合しない）。

---

## 35. ドキュメント全体棚卸し・統合更新・保存（DOC-AUDIT-1〜5B）のエージェント実績（2026-12-06）

基準 SHA `621bcbb53b527bf03f32fb0dcf6791ed0a81e0c3` を対象に、既存ドキュメント全体の棚卸し・検証・統合更新・GitHub 保存（`DOC-AUDIT-1`〜`5B`）を実施した実績を記録する。

### 35.1 独立文書調査・検証・統合結果

- **独立調査**: OpenCode + DeepSeek V4.1 Flash Free（17 件指摘）および Gemini Web + Gemini 4 Neon（22 件指摘）が同一固定 SHA に基づき独立調査を実施。
- **比較・検証・統合**: ChatGPT による独立比較・原文照合・アーカイブ追加取得、および Gemini 4 Hydrogen Medium による全 39 件の検証・2 件の新規検出（`HYD-001`, `HYD-002`）・統合 30 件（`ACCEPT=20`, `ACCEPT_WITH_REVISION=10`, `P0=4`, `P1=16`, `P2=10`）への整理を実施。元 ID の分割・重複統合を含むため、元指摘数から `DUPLICATE` 数を単純に減じた値とは一致しない。

| モデル | `ACCEPT` | `ACCEPT_WITH_REVISION` | `DUPLICATE` | 合計 |
|---|---:|---:|---:|---:|
| **DeepSeek V4.1 Flash Free** | 8 | 7 | 2 | 17 |
| **Gemini 4 Neon** | 10 | 5 | 7 | 22 |
| **Gemini 4 Hydrogen Medium** | 2 | 0 | 0 | 2 |
| **合計** | **20** | **12** | **9** | **41** |

### 35.2 役割分担と実行条件

- **役割分担**: DeepSeek / Neon は独立棚卸し、ChatGPT は比較・原文照合・独立レビュー・アーカイブ実体確認、Hydrogen は全指摘検証・更新計画・編集・機械検査・保存を担当した。DeepSeek は CLI による具体的な検証条件の読解に強みを示し、Neon は広範な探索と危険な旧手順の検出に強みを示した（モデル単体の厳密比較ではなく、モデル・提供環境・ツールを組み合わせた実務評価）。
- **DeepSeek / Neon の実行条件**（詳細比較記録は非公開実験リポジトリに保存済み）:
  - **DeepSeek**: OpenCode 無料提供モデル、UI 実行時間 `11分57秒`、最終コンテキスト `169,138 tokens`、自動圧縮 1 回。
  - **Neon**: Gemini Web / Google AI Pro（推論レベル選択なし）、調査ツール完了まで `3分41秒` との自己申告（回答完了までの総時間不明）。GitHub 直接調査がツール実行回数制限に達したため固定 SHA の ZIP 入力へ切替（両者の時間計測範囲は異なる）。

### 35.3 Hydrogen の利用量・承認回数（DOC-AUDIT-1〜5A 観測値）

- **モデル**: Gemini 4 Hydrogen Medium（以下は運用者スクリーンショットに基づく観測値であり、API の厳密な累積トークン数ではない。ZIP コピーや追加メッセージの消費を含む可能性あり）。

| 工程 | 週間枠残量（前→後） | 5 時間枠残量（前→後） | コンテキスト（前→後） | 運用者実測手動承認（本体 / ZIP配置 / 計） |
|---|---|---|---|---|
| **DOC-AUDIT-1** | `98.76% → 97.73%` | `95.03% → 90.92%` | `0 → 304.2k` | 3 / 1 / **4** *(※agent把握 `BypassSandbox` 1回)* |
| **DOC-AUDIT-2〜4** | `97.73% → 95.03%` | `90.92% → 82.11%` | `304.2k → 408.6k` | 0 / 1 / **1** |
| **DOC-AUDIT-5A** | `95.03% → 93.68%` | `82.11% → 76.74%` | `408.6k → 460.1k` (43.9%) | 0 / 1 / **1** |
| **累積（1〜5A）** | **-5.08 pt** | **-18.29 pt** | **460.1k** | **3 / 3 / 6** |

- `DOC-AUDIT-5A` のコンテキスト増分は約 `+51.5k tokens`（Agent responses `+34.1k`、Tool calls `+8.6k`、User messages `+8.8k`）。
- 最初の入力取得を除き、controller 内で完結する調査・編集・検査・ローカルコミットは**手動承認 0 回**で実施できた（実機操作・共有領域コピーと承認頻度が明確に異なる）。`DOC-AUDIT-5B` の最終使用量・承認回数は保存前時点では未確定のため推測補完しない。

### 35.4 文書整理の成果・再発防止知見

- [STATUS.md](STATUS.md) 新設による 4 軸（公開配布物・固定製品ブランチ・実験ブランチ・共通ツール）の一元管理と、現行運用・歴史記録の分離。
- 危険な旧手順（`FLASH_ATTN_EXT` 広範実行・`-RunBackendTest`・P-MODE タスク上書き）の整理、RAM 安全床（`B1-2E-E` 4.36 MiB / 4 GiB 自動停止未実装）の明記、および公式 `HOLD` / `FAIL` の厳格保全。
- [CURRENT-REFRESH.json](CURRENT-REFRESH.json) の完全凍結と、アーカイブ済み実験ファイル 23 件（5A 1 件 + 5B 22 件）への固定 SHA 参照復元。
- TSV からの機械集計徹底（手書き転記ミスの排除）と、partial clone / sparse checkout 環境における「オブジェクト未取得」と「ファイル不存在」の区別。

## 36. HIP-5A〜HIP-5B-2B のエージェント評価（2026-12-06）

| 工程 | Codex モデル表示 | 推論レベル | 週次残量 | コンテキスト使用量 | 手動承認 |
|---|---|---|---|---|---|
| HIP-5A | GPT-6.2-Sol | High | 62 → 58% | 281K / 475K | 1 |
| HIP-5B-1 | GPT-6.2-Sol | High | 58 → 55% | 193K / 475K | 1 |
| HIP-5B-2A | GPT-6.2-Sol | Medium | 55 → 53% | 244K / 475K | 1 |
| HIP-5B-2A-R1 | GPT-6.2-Sol | Medium | 53 → 52% | 269K / 475K | 1 |
| HIP-5B-2B | GPT-6.2-Sol | Medium | 52 → 49% | 322K / 475K | 1 |

R1 は 2A と同一セッションでコンテキスト表示の増分は 25K。5 工程で週次残量表示は 13 ポイント減少した。画面表示の差分であり、厳密なトークン消費量は未集計。手動承認 5 件はすべて共有レビュー ZIP 公開時。HIP-5A の来歴にある承認 0 は公開前の範囲。HIP-5B-2B は SSH 17 回・SCP 2 回、実機操作の手動承認は 0 回。手動承認、BypassSandbox、操作グループ、会話承認は別の指標として扱う。

| 工程 | 成果と失敗・再試行 |
|---|---|
| HIP-5A | 静的分析 PASS。GitHub commit の web 表示失敗後に固定 ref/raw と Git tree で照合。controller の `git status` 失敗後に隔離 clone、ソース探索の 404 後に固定ツリーにあるファイルを取得。 [来歴](../../tools/evox2/experiments/hip-5/static-pp/HIP-5A-PROVENANCE.md) |
| HIP-5B-1 | オフライン PASS。controller に有効な checkout がなく公開 ref 照合に切替。web 表示失敗後は固定 SHA で HTTPS 取得。不足参照ソースを追加取得し、ABI ログ読み取りは UTF-16 BOM の検出を加えて再試行。CPU 監査を共有 writer で再試験。 [コマンド](../../tools/evox2/experiments/hip-5/pp-a0-offline/COMMANDS.md) |
| HIP-5B-2A | 元テスト 54 PASS / 0 FAIL / 1 SKIP。最初の無害な子試験で Python の shutdown failure。非バッファ読取りと終了値・stderr 検査を適用して隔離先で再試験。独立レビューの回復末尾 3 ケースは誤 PASS、実機移行 HOLD。 [コマンド](../../tools/evox2/experiments/hip-5/history/2a/COMMANDS.md) |
| HIP-5B-2A-R1 | 限定修正後 76 PASS / 0 FAIL / 1 SKIP を独立再実行。初回 helper は RAM 3 GiB で HOLD 後に GPU フレームを送り閉鎖例外。異常フレーム投入と後続拒否を個別に検証し、pipefail を有効にして再実行。 [コマンド](../../tools/evox2/experiments/hip-5/supervisor-r1/COMMANDS.md) |
| HIP-5B-2B | Windows 非GPU 14 PASS / 0 FAIL / 1 HOLD / 5 SKIP。初回 preflight は stdout 欠落、次は Import-Module 拒否。規定のプロセス限定実行で読取確認。stage 比較の `./` 正規化を再実行。B2 post の外側 wrapper は未設定の `LASTEXITCODE` で exit 1、保存 JSON と別の読取りで照合し子は再実行せず。回収 ZIP の Windows 区切り警告は別隔離先で検査付き Python 読取りに切替。 [コマンド](../../tools/evox2/experiments/hip-5/windows-qualification/COMMANDS.md) |

[累積検証記録](ROCMFP4-FAST-PLE16-HIP-PP-PREPARATION-20261206.md)

## 37. HIP-5B-3A〜HIP-5B-3B-R9 および R3 独立調査の評価記録（2026-12-06〜12-07）

| 工程 | 判定 | SSH / SCP | 手動承認・確認（一次証跡確認分） | 備考・未確認項目 |
|---|---|---:|---|---|
| HIP-5B-3A | Windows live HOLD | 0 / 0 | 未記載（未確認） | オフライン R1 76 PASS / 1 SKIP、接続 19 PASS。モデル表示・コンテキスト使用量は未記載 |
| HIP-5B-3A-R1 | Windows live HOLD | 0 / 0 | 共有配置のみ sandbox 承認 | 接続 41 PASS、補助 12 PASS |
| HIP-5B-3B | HOLD (B1) | 2 / 0 | 実機操作・GPU 反復承認 0 | レジストリ列挙アクセス拒否 |
| HIP-5B-3B-R1 | HOLD (B1) | 1 / 0 | 共有配置 1（実機操作 0） | CIM タイムアウト 2 件・起動時エラー 1 件 |
| HIP-5B-3B-R2 | HOLD (B1a-2) | 1 / 0 | 共有配置 1 | 非 CIM GPU/UMA 確認成功 |
| HIP-5B-3B-R3 | HOLD (B1a-2) | 2 / 0 | 共有配置 1 | 低精度時計再現 + 高精度 run SSH 65 秒タイムアウト |
| Antigravity Opus 調査 | 完了 | 0 / 0 | 共有 ZIP `cp` 承認 2（うち 1 キャンセル・1 承認） | Claude Opus 5.5 Medium。`ReadToEnd` EOF 待ちを最有力原因と判断 |
| HIP-5B-3B-R4 | HOLD (R4-D) | 2 / 0 | 共有配置 1 | オフライン 19 PASS。回復照会 stdout 0 B |
| HIP-5B-3B-R5 | B1 PASS / B2 HOLD | 8 / 6 | 共有配置 1 | 運用者手動残留解消後、SCP＋`-File` 確立。B2 250 ms 目標超過 |
| HIP-5B-3B-R6 | B2 限定 PASS / B3-1 PASS | 14 / 6 | 共有配置 1（Windows 操作 0） | R5 フレーム再評価 + B3-1 単発 GPU 読取り PASS |
| HIP-5B-3B-R7 | HOLD (B3-2) | 7 / 4 | 共有配置 1 | handle 閉鎖直後 PID 不在チェック `absent=false` |
| HIP-5B-3B-R8 | 回復 PASS / B6 HOLD | 16 / 10 | 共有配置 1（Windows 操作 0） | B5 静的 ABI 照合完了、B6 SSH 230 秒タイムアウト |
| HIP-5B-3B-R9 | 独立 EXE ビルド・静的検査 PASS | 15 / 11 | イベント処置運用者確認 1・共有配置 1（Windows 操作 0） | ビルド 6,070.79 ms、147,456 B。実機実行適格化は未実施 |

詳細は [HIP-5B-3 累積記録](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md) を参照。

## 38. HIP-5B-3-SAVE および HIP-5B-3B-R10A〜R10B-R2 のエージェント評価（2026-12-07）

利用枠は UI 表示値ベース、承認回数は運用者報告として記録する。不明な承認回数は推定せず、手動承認と運用者確認（実機画面確認・イベント処置確認等）を区別する。

| 工程 | モデル | 週次残量の変化 | 承認（運用者報告） |
|---|---|---|---|
| HIP-5B-3-SAVE | Hydrogen Medium | `93.07 → 91.49%` | 8 |
| R10A | Sol Medium | `26 → 24%` | 1 |
| R10A-R1 | Sol Medium | `24 → 21%` | 2 |
| R10A-R2 | Sol Medium | `21 → 18%` | ZIP 承認 1、運用者確認あり |
| R10B | Sol Medium | `18 → 17%` | 1 |
| R10B-R1 | Sol Medium | `17 → 14%` | 1 |
| R10B-R2 | Sol Medium | `14 → 9%` | 複数、未集計 |

- **HIP-5B-3-SAVE（Hydrogen Medium）補足観測値**: 5 時間枠 `100 → 95.67%`、終了コンテキスト `200.1k`、スクリーンショット時刻差約 `18 分`（純粋な実行時間とは限らない）。
- **Codex 週次残量制約**: R10B-R2 終了時点で Codex 週次残量は `9%`。以降の Codex 利用は実機適格化（B3-2 成立、`small-2-valid`）と性能計測に集中させるため、`HIP-5B-3-R10-SAVE`（累積保存および GPU 観測設計の読み取り専用再評価）は Antigravity 側で実施した。詳細は [HIP-5B-3 累積記録 §9](ROCMFP4-FAST-PLE16-HIP-5B-3-CUMULATIVE-20261207.md#9-hip-5b-3b-r10a--r10b-r2-累積結果2026-12-07-追記) および [GPU 観測設計再評価](ROCMFP4-FAST-PLE16-HIP-5B-3-R10-GPU-OBSERVATION-DESIGN-20261207.md) を参照。

## 39. HIP-5B-3-R10-SAVE 訂正および R3A〜R4・限定設計調査の評価（2026-12-07〜12-08）

### 39.1 昨日分（HIP-5B-3-R10-SAVE）の訂正

- `2026-12-07` の `HIP-5B-3-R10-SAVE`（Antigravity Neon Medium、終了週次残量 `89.38%`）の承認回数は、当初 5 回と報告されたが、その後運用者が **7 回** へ訂正した。前回保存結果そのものの PASS は変更しない。Neon の開始直前の利用枠は未計測であるため、単独消費量を推定で補わない。

### 39.2 Antigravity（R3A）

| 工程 | モデル | 週次残量 | 承認 | 備考 |
|---|---|---|---|---|
| 12/7 R10-SAVE | Neon Medium | 終了 `89.38%` | **7 回**（5 回から訂正） | 開始直前枠未計測のため単独消費は未推定 |
| 12/8 R3A | Neon Medium | `89.47 → 86.80%` | 4 回 | 5 時間枠 `100 → 89.33%`、終了コンテキスト `231.2k`（内訳: ユーザー `5.0k`、応答 `80.7k`、ツール `124.2k`）、画像時刻差約 20 分 |

- **R3A での事象記録**: 共有 ZIP 配置時のモードは `0640` だったが所有グループが `antigravity` であり `pochi` から読取りできなかったため、運用者が手動で `0644` へ変更した（ZIP 内 SHA-256 一致、所有グループ確認不足として記録）。また R3B 実機試験で PowerShell StrictMode 下の未初期化トレース変数 `$global:R10BR2Trace` が判明し、初期化 1 行を追加修正した。

### 39.3 Codex（R3B〜R4・限定設計調査 4 件）

| 工程 | モデル | 週次残量 | 終了コンテキスト | 承認・確認（運用者報告） | 備考 |
|---|---|---|---:|---|---|
| R3B | Sol Medium | `9 → 5%` | `186k` | ZIP 承認 1、運用者確認 5、管理者 PS 読取り 2 回 | B3-2 連続 3 点 Windows 実機 PASS |
| R4 | Sol Medium | `5 → 4%` | `246k` | 1 回 | PP-A0 起動前確認、総合 HOLD |
| R4-AUDIT | Sol Medium | `4 → 3%` | `112k` | コマンド承認回数未確認 | 新規セッション開始 |
| DLL-DESIGN | Sol Medium | `3 → 2%` | `134k` | ZIP 承認 1 回 | AUDIT と同一セッション継続 |
| RECOVERY-DESIGN | Sol Medium | `2 → 1%` | `160k` | ZIP 承認 1 回 | `tmux` 利用により承認待ちに気づかず約 30 分の運用者待機時間を含む（純粋作業時間と区別） |
| INTERNAL-CENSUS-DESIGN | Sol Medium | `1 → 1%` | `190k` | ZIP 承認 1 回 | 同一セッション継続 |

- コマンド承認、実行許可、画面確認、手動コマンド実行は混同しない。利用枠は丸め表示であり、実トークン消費量ではない。

### 39.4 利用枠枯渇試験の観測

- 開始残量 `4%` から 4 件の有用なオフライン設計調査（`R4-AUDIT` / `DLL-DESIGN` / `RECOVERY-DESIGN` / `INTERNAL-CENSUS-DESIGN`）を実施し、最終残量 `1%` で全タスク通常終了した。利用枠 `0%` による中断は観測されなかった。
- `Luna` への切替提案が表示されたが、`Keep current model` を選択して `Sol Medium` を継続（モデル切替なし）。途中中断対策として `REPORT.md` への逐次保存、既存証跡再利用、調査範囲限定、不要作業禁止を指示した（残量伝達と消費効率の因果関係やキャッシュ影響は未検証・未分析。将来、既存セッションログ解析ツールでのトークン内訳確認を評価候補とする）。
- 自然回復予定は `12/10 19:21`、保有リセット期限は `12/13`。運用者は今回の GitHub 保存後に手動リセットを行う予定（保存時点ではリセット済みと記録しない）。

## 40. HIP-5B-3B-R11A〜R11D-2-R2E のエージェント評価（2026-12-09〜12-10）

### 40.1 Antigravity Neon Medium

| 工程 | 週次残量 | 5 時間枠残量 | 終了コンテキスト | 承認（運用者報告） |
|---|---|---|---:|---:|
| R11A | `85.41 → 83.06%` | `100 → 90.60%` | `249.1k` | 3 |
| R11B | `83.06 → 81.11%` | `90.60 → 82.79%` | `320.6k` | 2 |
| R11C-R1 | `81.11 → 78.86%` | `82.79 → 73.79%` | `205.1k` | 3 |
| R2A | `78.86 → 76.19%` | `73.79 → 63.10%` | `250.5k` | 約 2 |

- 4 工程合計 `9.22` ポイント消費。Claude / GPT 系週次残量 `62.22%` は変化なし。

### 40.2 Codex Sol Medium

- **手動リセットと利用枠挙動**: 12/8 終了時の残り `1%` から運用者が独立した雑談セッションと PDF 要約を実行し、利用枠 `0` 到達時は短い応答が途中切断されたようには見えなかったが、次のメッセージ送信時に usage limit エラーが発生（長時間実行・ビルド・実機試験中の枯渇挙動は未確認）。旧自然回復予定は `12/10 19:21`。12/9 開始前に手動リセットを実施して `100%` へ回復（新自然回復予定 `12/16 20:57`、残り手動リセット 1 回分の期限 `12/26`）。

| 工程 | 週次残量 | 終了コンテキスト | コマンド実行承認（報告/ログ区別） | 運用者判断・確認等（別列） |
|---|---|---:|---|---|
| R11C | `100 → 97%` | `175k` | 2 回（運用者報告） | — |
| R11D-1 | `97 → 89%` | `327k` | 約 9〜10 回（運用者報告） | — |
| R11D-1-R1 | `89 → 86%` | `186k` | 4 回（運用者報告、ログに ZIP 関連承認もあり） | 終端契約等確認 |
| R11D-2 | `86 → 83%` | `281k` | 確認 4 回＋ZIP 関連 1 回（運用者確認） | — |
| R11D-2-R1 | `83 → 82%` | `308k` | ログ上確認 1 回＋ZIP 関連 1 回 | — |
| R2B | `82 → 73%` | `263k` | 約 10 回（運用者報告、ログ確認項目と実操作数は区別） | 案 B / 画面等確認 |
| R2C | `73 → 68%` | `338k` | コマンド承認 2 件（ログ上） | ログ上の確認 3 項目 |
| R2D | `68 → 65%` | `141k` | ZIP 承認 1 件（ログ上） | ログ上の確認 2 項目 |
| R2E | `65 → 63%` | `217k` | ZIP 承認 1 件（ログ上） | ログ上の確認 1 項目 |

- 9 工程の累積消費 `37` ポイント。正確な操作回数が不明なものは推定・未確認として扱い、コマンド実行承認と運用者判断を別列で記録した。

### 40.3 Codex CLI 更新後の承認挙動

- 運用者は 12/9 開始前に Codex CLI をアップデートした。従来は終了時の共有 ZIP 保存のみ 1 回のコマンド承認で済む工程が多かったが、今回は開始時に `/srv/evox2-handover/` の読み取り専用 `stat` でも承認を求められた例がある（例: `R11C`、`R11D-1`、`R2B`、`R2C`）。アップデートと承認増加の因果関係は未確定。
- 次回以降の分析対象（`cli_version`、`sandbox_policy`、`approval_policy`、`sandbox_permissions`、`justification`、同一 `stat` 操作の承認有無、実効権限プロファイル、コマンド承認と運用者判断の分離集計）および同一 boot・同一承認対象の確認集約改善を [BACKLOG §7.4](BENCHMARK-AND-MONITORING-BACKLOG-20261206.md#74-hip-5b-3-r12-save-追記2026-12-10) に記録した（今回は CLI ログ解析や権限設定変更を行わない）。

## 41. HIP-5B（R2F-A〜R2F-B-R1）・HIP-5C-1 のエージェント評価（2026-12-10）

### 41.1 工程別の利用量・承認回数（運用者提示ログに基づく集計値）

| 工程 | モデル | 判定 | 承認 | 週間枠消費 |
|---|---|---|---:|---:|
| `R2F-A` | Neon Medium | PASS | 3 | `1.41pt` |
| `R2F-B` | Sol Medium | HOLD | 2 | `1pt` |
| `R2F-B-R1` | Sol Medium | PASS | 5 | `4pt` |
| `HIP-5C-1` | Sol Medium | PASS | 5 | `5pt` |

- `R2F-A` の 5 時間枠消費は `5.63pt`。

### 41.2 `HIP-5C-1` 終了時点の残量

- **Codex 週間枠**: `53%`
- **Codex コンテキスト残量**: `31%`（`331K / 475K` 使用）
- **Antigravity Gemini 系週間枠**: `73.68%`
- **Antigravity Claude 系週間枠**: `62.22%`

### 41.3 承認・実行負荷削減と外的状態変化の区別

- **同一 boot `B3-2` 資格の再利用**: `HIP-5C-1` では `R2F-B-R1` と同一 boot（`73551`）の `B3-2` 資格を再利用し、`B3-2` を再実行しなかったことで承認回数・実行負荷を削減した。
- **外的状態変化に伴う承認の区別**: `HIP-5C-1` 開始前に検出された `Time-Service 158` および Windows Update / Microsoft Store 更新に伴う追加イベント確認・capsule 再拘束のための承認は、不必要な重複承認とは区別して記録する。

## 42. HIP-5C-1-SAVE・HIP-5C-2A のエージェント評価（2026-12-10）

| 工程 | モデル | 判定 | 承認 | Gemini 週間枠 | 5 時間枠 | 備考 |
|---|---|---|---:|---|---|---|
| `HIP-5C-1-SAVE` | Hydrogen Medium | PASS | 11 | `73.68% → 72.28%`（`1.40pt` 消費） | `94.37% → 88.75%` | コンテキスト使用 `220K`（ツール関連 `130.1K`） |
| `HIP-5C-2A` | Neon Medium | PASS | 1 | `72.28% → 70.32%`（`1.96pt` 消費） | `88.75% → 80.93%` | 画面時刻差から約 17 分。ソース調査、報告書 5 件、manifest、レビュー ZIP 作成。実機操作・ビルド・GPU 起動・コード変更 0 件 |

## 43. HIP-5C-2B・PMODE-FRESHNESS-1/2 のエージェント評価（2026-12-11）

### 43.1 利用枠・コンテキスト記録（運用者提示値）

| 工程群 | モデル | 判定 | 週間残量変化 | 備考 |
|---|---|---|---|---|
| `HIP-5C-2B`（R0〜R4）＋ `PMODE-FRESHNESS-2` | Codex Sol Medium | PASS（R0/R1/R3-2 HOLD、R4 PASS） | `53% → 49% → 45% → 43% → 38% → 30%`（当日累積 `23pt` 消費） | 最終コンテキスト残量 `11%`（`423K / 475K` 使用）。共有利用枠のため並行作業ごとの正確な消費内訳は断定しない。未報告の承認回数は推測で補わない |
| `PMODE-FRESHNESS-1` | Antigravity Hydrogen Medium | PASS（オフライン） | — | R3 `pp2` 一次証拠から `connect.py` の `self.due["pmode"]` 設定漏れを根本原因と特定し、2 ファイル限定修正・回帰 16 件＋新規 15 件 PASS |

- ※ `STARTUP-CHECK-1-R3B` は別工程であり、本節および `HIP-5C-2B-SAVE` には混在させない。

## 44. STARTUP-CHECK-1〜R3B のエージェント評価（2026-12-11）

| 工程 | モデル | 判定 | 週間枠消費（表示差分） | 備考 |
|---|---|---|---|---|
| `STARTUP-CHECK-1`〜`R3B` | Antigravity Hydrogen Medium | PASS（オフライン 27/27、R3B 実機通常権限確認済み） | `0.85`, `0.88`, `0.94`, `0.86`, `0.69`, `0.83` ポイント（合計 `5.05` ポイント相当） | 共有利用枠の表示差分であり並行作業の影響を含み得る。`PMODE-FRESHNESS-1` の `0.92` ポイントを含む当日 Antigravity 累積消費は `5.97` ポイント。R2 までの手動承認累計 `5` 回を確認済み（R3 以降は未計上のため推測で補わない） |

## 45. HIP-5C-2C-A〜B-5 のエージェント評価（2026-12-12）

### 45.1 工程別の利用実績（運用者提示値・画面表示差分と課金トークン数は区別）

| 工程 | 担当モデル | 判定 | 利用枠・コンテキスト・承認記録（運用者提示値） |
|---|---|---|---|
| `HIP-5C-2C-A` | Neon Medium | PASS | 週間 `2.10pt`、5 時間 `8.39pt`、`249K` context、承認 `1` 回 |
| `HIP-5C-2C-A-OPUS-REVIEW` | Claude Opus 5.5 Medium → Gemini 4 Neon Medium | 条件付き GO | Opus Medium がレビュー途中で週間 `50pt`・5 時間 `100pt` を消費し成果物作成前に上限到達。Neon Medium へ途中引き継ぎし週間 `1.36pt`・5 時間 `5.42pt`・`228K` context で完了 |
| `HIP-5C-2C-B-1` | Astra 6.3 Medium | PASS | Codex `30% → 28%`、`98.3K / 258K`、システム承認 `1` 回 |
| `HIP-5C-2C-B-2` | Neon Medium | PASS | 週間 `1.97pt`、5 時間 `7.90pt`、`166.9K` context、システム承認約 `19` 回 |
| `HIP-5C-2C-B-3` / `B-4` | Neon Medium | PASS | 週間 `8.97pt`、5 時間 `35.87pt`、`432.7K` context、システム承認約 `57` 回 |
| Codex 一斉リセット後 `B-5` | Sol 6.2 Medium | PASS | 一斉リセット `28% → 100%` 確認後、`100% → 97%`、`164K / 475K`、システム承認 `1` 回、チャット承認 `5` 回 |

### 45.2 保存作業前残量および引き継ぎ所見

- **Gemini 系保存作業前残量**: `46.60%`（本日累積消費 `14.40pt`）。利用枠の表示差分と実際の課金トークン数は混同しない。
- **Codex 次回自然リセット表示**: `12/19 14:20`（`12/26` 期限の保存済みリセット権は未使用）。
- **モデル間引き継ぎ**: Opus 5.5 Medium から Neon Medium への引き継ぎで作業を完了できたことを記録する。ただし、非表示の内部推論を直接引き継いだかどうかは未確認。

## 46. HIP-5C-2C-C-1〜C-4-R7 のエージェント評価（2026-12-12）

> **注記**: 以下の利用枠数値は運用者提示の UI 表示差分（ポイント／残量%）であり、実際の課金トークン数ではない。

| 工程群 | 担当モデル | 判定 | 利用枠・残量記録（運用者提示値） |
|---|---|---|---|
| `HIP-5C-2C-C` 製品統合実装（`C-2` 周辺） | Astra 6.3 Medium | 完了 | 約 `5pt` 消費 |
| `C-4`〜`C-4-R7` 検証環境・監督・探索計測関連 | Astra 6.3 Medium 等 | 完了（`C-4-R7` 32k 探索完了） | 約 `28pt` 消費 |
| リセット後 Codex 残量（保存作業前時点） | Codex | — | 残量 `58%` |

- **今後の運用方針（役割分担の見直し）**: 今回の高速化が一段落した後、設計・実装・レビュー・ログ解析は AI 中心、定型実機操作・ビルド・計測は人間による手動運用も活用し、ローカル安全監視・停止・結果保存を再利用する方針へ整理した（[HANDOVER-NEXT.md](../../tools/evox2/experiments/hip-5/fast-mmq-product-2c-c/HANDOVER-NEXT.md#2-今後の運用方針ai-と人間の役割分担見直し)）。

## 47. HIP-5C-2C-D1〜E-1 のエージェント評価（2026-12-13）

> **注記**: 以下の利用枠数値は記録済みのスクリーンショットおよび運用者報告に基づく UI 表示差分（%／ポイント）であり、丸め表示に基づく消費量は概算として扱う。実際の課金トークン数ではない。

| エージェント | 工程・モデル | 記録値（運用者報告・スクリーンショット） |
|---|---|---|
| **Codex** | `D1` | D1 開始時 `58%` → D1 終了時 `48%`（概算消費 `10pt`） |
| **Codex** | `E-1`（GPT-6.3 Astra Medium） | E-1 終了時 `47%`（D1 終了時から概算 `1pt`）、手動承認 `2` 回、コンテキスト `56.1K / 258K` |
| **Antigravity** | `D2` | Gemini 週間枠リセット直後 `100%` → D2 終了記録完了時 `90.01%`（概算消費 `9.99pt`） |
| **Antigravity** | `E-0`（Gemini 4 Neon Medium） | D2 終了記録完了時 `90.01%` → E-0 完了時 `87.98%`（消費 `2.03` ポイント） |

- **並行開発の有効性**: ローカル手動計測（EVO-X2 上での在席実行）と ThinkPad 上の並行開発（設計 `E-0`・候補作成 `E-1`・保存準備）の役割分担が有効に機能した。

## 48. HIP-5C-2C-D3-SAVE〜D4 のエージェント評価（2026-12-14）

> **注記**: 2026-12-14 より運用者の Codex 画面に 5 時間枠が表示された。以下の数値は画面表示に基づく概算であり、表示の丸めを含む。前回観測値との差を当該工程単独の確定消費量とは扱わない。

| エージェント / 工程 | モデル | 記録値（運用者報告・画面表示） |
|---|---|---|
| **Codex (`D4A`)** | Astra Medium | 週間枠 `47% → 45%`、5 時間枠 `100% → 85%`、手動承認 `1` 回、コンテキスト `100K / 258K` |
| **Antigravity (`D3-SAVE`)** | Hydrogen Medium | 開始直前の usage 未取得。終了時週間 `85.88%`、5 時間 `94.58%`、コンテキスト `296.7K` |
| **手動計測 (`D4A02`)** | —（AI 不使用） | D4A02 の本計測（Step 1〜6）中は AI エージェントを使用せず手動実行（運用上の参考情報） |

## 49. HIP-5C-2C-D5A〜D5B-2B-R1 のエージェント評価（2026-12-15）

> **注記**: 週間枠の整数表示に基づく差分は概算であり、丸め表示を含む。また、異なるモデルグループ間（Claude / Gemini / GPT）の消費ポイントを同一トークン量として解釈しない。

| エージェント / 工程 | モデル | 記録値・経緯（運用者報告・画面表示） |
|---|---|---|
| **Antigravity (`D5A` 先行)** | Opus 5.5 Medium | 開始時 週間 `100%`・5 時間 `100%` → 終了時 週間 `50%`・5 時間 `0%`（約 14 分で利用制限到達）。`CP0 IN_PROGRESS`、固定ソース取得・途中調査記録保存まで実施。次回は Low から試行予定。 |
| **Antigravity (`D5A` 引継ぎ)** | Gemini 4 Neon Medium | 週間 `83.58% → 80.68%`（`2.90pt` 消費）、5 時間 `100% → 88.40%`（`11.60pt` 消費）。`CP0` 残作業〜`CP6` 完了。Opus 途中成果を再利用し独立再確認を実施。 |
| **Codex (`D5B-1`)** | GPT-6.3-Astra Medium | 週間 `45% → 44%`、5 時間 `100% → 92%`。サイバーセキュリティ関連の追加安全性チェックで中断後、数値演算修正という作業目的・範囲を明確化し再開、限定修正と CPU 回帰完了。安全性チェックの原因となった具体的な入力・処理は未確定（誤検知の可能性として記録し断定しない）。 |
| **Codex (`D5B-2A`)** | GPT-6.3-Astra Medium | 週間 `44% → 39%`、5 時間 `92% → 58%`、コンテキスト `178K / 258K`（画面表示残り `33%`）。Windows ビルドと GPU 試験準備完了。 |
| **Codex (`D5B-2B-R1`)** | GPT-6.2-Sol Medium | 週間 `39% → 38%`、5 時間 `58% → 55%`、コンテキスト `66.6K / 475K`（画面表示残り `88%`）。限定的な PowerShell 修正完了。 |

## 50. HIP-5C-2C-D5C（R3B-R4〜D5C-3B-R1・中間保存）のエージェント評価（2026-12-18）

> **注記**: 本日の利用枠数値は未採取のため推測値で補完せず、実施工程・役割分担・技術的評価のみを記録する。

| 工程群 | 担当エージェント / 役割 | 判定・成果 | 所見 |
|---|---|---|---|
| `R3B-R4` / `RETEST4` | Antigravity（実装・オフライン回帰 53/53）→ Codex（Windows 限定再検証 8 ケース） | `HOLD`（7 PASS / 1 FAIL） | Windows 実機での削除共有あり `os.replace` 競合（`WinError 5`）を直接再現し、無人監視修正を後回しにする判断根拠を確立。 |
| `D5C-2A` / `ENV-NULL-FIX` | Codex（有人計測構成・`[NullString]::Value` 1 行修正・AST/Win32 環境ブロック 24/24 検証） | PASS | PowerShell 5.1 固有の `Dictionary[string,string]` null 空文字化を的確に特定・修正し、有人計測基盤を確立。 |
| `D5C-3A` / `D5C-3B` / `D5C-3B-R1` | Antigravity（Gemini 4 Neon Medium：GGUF 互換性調査・派生変換ツール作成・34/34 照合・64k 900s 修正） | PASS | 3 テンソル名変更だけでなく潜在的 `compress_ratios[48]=0` → `GGML_ASSERT(buffer)` を事前解析で発見し、再ビルドなしで ROCmFP4+MTP 実行を成立させた。 |
| 8k 短診断・64k 第 1 ペア計測 | 運用者（EVO-X2 有人手動実行） | 完走（`OFF-001` 480s 停止・`OFF-002` 参考・正式第 1 ペア `ON-001`/`OFF-003` 取得） | 有人計測＋AI によるログ検証・限定修正の役割分担が機能し、ROCm/HIP 初の ROCmFP4+MTP 64k 計測を安全に完走。 |

### 2026-12-19 HIP-5C-2C-D5CD-SAVE

15 アーカイブの SHA-256、ZIP CRC と内部一覧を照合し、D5C 既保存 144 ファイルを当時の SHA-256 と再照合した。19 run の CLI 最終カウンタと結果 JSON をオフライン突合し、D5C 採用 6 件と D5D 7 件を集計。D5C p2-off-002 は採用指定と RAM AboveTolerance を保存し、WER 39件は実アーカイブのカーソルと運用者報告を区別した。w73 の 1 行差分、GGUF の検証証跡、実行固定マニフェストと優先順位を保存。今回の保存では実機ビルド、GPU 計測、監視ツール修正を行っていない。 [証跡](../../tools/evox2/experiments/hip-5/d5cd-save-20261219/README.md)

## 51. HIP-5C-2C-E2C-2（2026-12-20）のエージェント評価と Antigravity 権限・承認設定見直し

> **注記**: 本日の利用枠数値および他セッションを含めた総承認回数はシステムログ未保存のため **未確認** とし、推測で記載しない。ワークスペース上の `AGENTS.md` 改訂履歴および `permission-test/` 実物・本セッション実測から確認できる事実のみを記録する。

### 51.1 Antigravity の承認頻度見直し・SSH/SCP 権限設定変更

| 項目 | 変更前（`2026-11-30` 版 `AGENTS.md`） | 変更後（`2026-12-20 17:29` 改訂 → `18:16` 改訂 `AGENTS.md`） |
|---|---|---|
| **SSH 承認範囲** | EVO-X2 へのすべての SSH 接続で都度運用者の明示承認が必要（`BypassSandbox` ルール未整備） | 固定接続オプション・固定鍵・固定宛先（`evox2-runner@192.168.240.38`）に一致する 2 形式（`ssh -F /dev/null ...` / `ssh -n -F /dev/null ...`）のみ、狭く限定された自動承認ルール下で直接 `BypassSandbox: true` 実行を許可 |
| **SCP 承認範囲** | 明確な自動承認ルールなし | 同一固定オプションかつ `-n` なし、単一ファイル、絶対パス、`/home/antigravity/workspaces/evox2-controller/` ↔ `C:/llama-build/automation/` 間の転送のみ自動承認（複数ファイル・再帰・空白等・領域外は通常承認） |
| **事前検証・禁止事項** | 汎用禁止のみ | `Command construction and pre-execution validation` 節を新設し、送信前検証・承認回避のための代替コマンド試行禁止・恒久許可変更禁止を明記。`/srv/evox2-handover` への公開は自動承認対象外であり、通常承認＋単一コマンド完結（`install 0640 && stat && sha256sum`）を規定 |

- **実績（確認済み範囲）**:
  - `permission-test/`（`probe.txt`, `returned.txt`, `final.txt`）にて SCP 権限テストを実施した記録を確認。
  - 本 `E2C2-SAVE` セッションでは、固定オプションに一致する `ssh -n`（EVO-X2 状態照合・所有者側照合）および `scp`（18 run ZIP・`Read-PpEventDelta.ps1` 単一ファイル取得）が追加承認なしで実行できた一方、`/srv/evox2-handover` へのアクセス（`ls` / `cp`）やレビュー ZIP 公開は通常承認経路で制御された。
  - 全体の正確な承認回数および見直し前後の回数比較は、他セッションの承認ログが存在しないため **未確認**。
- **利便性・安全性への影響と残る制約**:
  - **利便性**: 情報収集・成果物回収のための定型 `ssh -n` / 単一ファイル `scp` における運用者の反復承認負荷が大幅に軽減された。
  - **安全性**: 自動承認対象を固定鍵・固定ホスト・固定ディレクトリ・単一ファイルに厳密限定し、かつ「ツール自動承認はリモート作業・コード変更・推論・ビルド・commit/push の認可を意味しない」ことを明記したことで、権限境界とタスク単位の認可原則を維持。共有 handover 領域や領域外コマンドは引き続き通常承認が必要。

### 51.2 本日の Codex・Antigravity の役割分担（2026-12-20）

| エージェント | 担当工程 | 主な成果・役割 |
|---|---|---|
| **Codex** | `E2A` / `E2B` / `E2C-1` / `E2C-2` / `TG-HISTORY-AUDIT-1-CODEX-SOL-MEDIUM` | 品質ゲート見直し、Windows 実機ビルド・照合、有人計測パッケージ（`Invoke-Attended.ps1`・`ATTENDED-RUNS.json`・`B07-KEYS/`・`score-quality.py`）整備 |
| **Antigravity** | `R1`〜`R1D-R1` 監視修正、`TG-HISTORY-AUDIT-1`、`E2C2-SAVE` | 監視・イベント読み取り不具合の調査と `R1D-R1` 修正（非 GPU 回帰 `34/34 PASS`、WER 39 件照合）、TG 高速化履歴・候補の独立監査、17 ケース実機原本の独立再計算・採点・GitHub `main` 保存・レビュー ZIP 作成 |
| **運用者** | 有人計測実行・承認判断 | EVO-X2 対話セッションでの 17 ケース完走、HOLD 確認、FAST PP MMQ 製品統合承認（既定 OFF・TG direct dot OFF 維持） |

## 52. Antigravity 権限設定監査・R1 検証およびバックログ棚卸し（2026-12-20）

> **一次資料注記**: `ANTIGRAVITY-PERMISSION-AUDIT-2-20261220` および `R1` の記録は、運用者が当時の Antigravity 出力本文を保存・提供したものを一次資料として整理した。**元のセッションログ自体は今回再照合していない**。秘密鍵・認証情報・設定ファイル全文・未加工トランスクリプトは保存しない。詳細: [ANTIGRAVITY-PERMISSION-AUDIT-2-20261220.md](automation/ANTIGRAVITY-PERMISSION-AUDIT-2-20261220.md)。

| 区分 | 環境・条件 | 承認実績 | 主な確認事実 |
|---|---|---|---|
| **変更前（`E2C2-SAVE`）** | Antigravity CLI `1.5.18`（`read_file(/srv/evox2-handover)` 追加前） | 手動承認 **5 件** | `/srv/evox2-handover` 読取り・取込み 2 件、`ssh -n` 1 件（bash ダブルクォート内バッククォート混入が原因候補。`-n` 形式自体は登録済みで 9 回中 8 回自動承認）、`scp && sha256sum` 1 件（後続 `sha256sum` が未許可。単体 `scp` 20 回は全件自動承認）、`handover` 書込み公開 1 件（意図どおり）。 |
| **変更後（`AUDIT-2-R1`）** | 案 A（`read_file(/srv/evox2-handover)` の 1 行のみ追加、`AGENTS.md`/Linux 権限/SSH・SCP ルール不変） | 許可承認 **0 回**<br>（書込み拒否確認プロンプト 1 回キャンセル） | サンドボックス内で一覧・`stat`・`sha256sum`（他所有者 `0640` 含む）・`unzip -l/-t`・コピー・展開・`SHA256SUMS` 5/5 照合が承認 0 回で PASS。`/proc/mounts` で `ext4 ro,relatime` とサンドボックス内 `touch` 拒否を確認。サンドボックス外書込みの承認要求維持を確認しキャンセル。**実書込み公開手順は再検証未実施**。 |

- **今後のコマンド構築方針**: bash と PowerShell の引用符・エスケープ（バッククォート）に注意し、SCP とローカル `sha256sum` は別ツール呼び出しへ分離。`/srv/evox2-handover` 読取りはサンドボックス内、書込み公開は手動承認を維持。
- **バックログ棚卸し（`BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220`）**: 基準 `51ec3b18...` で元台帳 42 件＋追記項目を 18 統合項目（`M-01`〜`M-18`）に整理し、運用者が A〜D 群優先順位を承認（個別実装は未承認・未実施）。[報告書](BENCHMARK-MONITORING-BACKLOG-AUDIT-20261220.md)。

## 53. HIP-5C UMA64 計測・実機調査安全性事例と Codex 使用枠記録（2026-12-21〜12-22）

> **注記**: 以下の使用枠数値は運用者提示の UI 表示値であり、正確な消費トークン数ではない。またタスク内容が異なるため、厳密な効率比較ではなく運用改善の参考記録として保存する。

### 53.1 2026-12-21 Codex 使用枠参考記録

| 工程 | 5 時間枠残量 | 週間枠残量 | Context | 備考 |
|---|---:|---:|---:|---|
| B08 調査前 | `88%` | `74%` | `147K` | — |
| B08 調査後 | `73%` | `71%` | `258K` | 調査中に PID `7448` 残留 PowerShell 異常消費が発生 |
| B04/B05 コマンド作成後 | `70%` | `71%` | `282K` | 調査範囲を既存 Plan・ソースに限定し、実機詳細調査を原則禁止 |

- B04/B05 コマンド作成では調査範囲を既存 Plan・ソースに限定し実機詳細調査を原則禁止したことで、コンテキスト増分・5 時間枠消費を抑えつつ安全に計測コマンドを作成できた。

### 53.2 残留 PowerShell 異常メモリ消費事例と実機調査安全性ルール（`M-19`）

- 2026-12-21 の Codex による B08 過去ログ調査中、`powershell.exe -NoProfile -NonInteractive -EncodedCommand`（PID `7448`, 親 PID `8580` `cmd.exe`, 起動 `21:36:58 JST`）が WS `28.418449 GiB` / Private `43.244728 GiB` / CPU 時間 `2420.265625` 秒まで膨張した。対象 `resources.csv` は `7,615 bytes` であり単純な大容量 CSV 展開とは断定できないが、`ConvertTo-Json -Depth 10` 等を含む複雑な PowerShell オブジェクト変換が原因候補と整理された（詳細原因および SSH タイムアウトとの因果関係は未特定、再現実験は未実施）。
- 運用者による PID `7448` 終了後に通常メモリ使用量約 `6 GB` へ回復した。B08 初回のメモリ逼迫（最小空き `0.188 GiB`）に影響したと考えられる（UMA96 環境での同種異常はホスト RAM 不足で実機応答不能となる危険性あり）。
- 読み取り専用処理であっても実機負荷が発生することを明文化し、優先度 A の新規バックログ項目 **`M-19`**（出力サイズ・件数制限、複雑オブジェクト直接 JSON 変換回避・プリミティブ値のみ抽出、SSH タイムアウト後残留確認、同一性確認、調査前後 RAM/commit 確認、GPU 計測直前上位プロセス確認）を登録した。[UMA64 比較記録](ROCMFP4-FAST-PLE16-HIP-5C-2C-UMA64-COMPARISON-20261222.md)。

## 54. Antigravity SCP 権限改善監査・R1 検証と使用枠記録（2026-12-22）

- **背景**: 2026-12-20 の権限設定変更で SCP 自動承認対象が `automation/` 配下に限定されていたため、2026-12-22 の UMA64 保存工程では `_logs/codex/` からの 6 件 ZIP 取得がすべて個別承認となり、計 7 回（SCP 6 回＋handover 公開 1 回）の手動承認が発生した。
- **変更と検証（`AUDIT-3` / `R1`）**: 運用者が `settings.json` の `permissions.allow` に `_logs/codex/` 直下 ZIP ダウンロード専用のアンカー付き正規表現ルール 1 件を追加し、ローカル `AGENTS.md`（ホスト側 `root:antigravity`、`0440`、immutable 有効）の `SCP requirements` を更新。
  - 静的検証: Python 3.14.4 `re` による正規表現テスト `60/60 STATIC_PASS`（正常系 12・拒否系 48）。
  - 実動作検証: 新規ログ ZIP 取得 `PASS`（自動承認 0 回、exit 0、SHA-256 一致、CRC 正常）、既存 `ssh -n`・`automation/` DL・`handover` 読取り `PASS`、`automation/` UL `SKIP`。許可境界 3 件（非 ZIP・`/tmp`・複数ソース）はすべて手動承認画面表示を確認（C1 誤承認 1 回・実害なし、C2/C3 キャンセル 2 回）。
  - 承認削減効果: 正常系実績 **0 回**。同等 6 件ログ取得時は **6 回 → 0 回**、公開含め **7 回 → 1 回（85.7% 削減見込み、推定）**。
  - 総合判定は **実用採用**（残存リスクあり、全安全境界の実証完了とは扱わない）。`M-19` は `OPEN` 維持、次工程は `M-19` → `M-01` → `M-02` → `M-03`。詳細: [ANTIGRAVITY-PERMISSION-AUDIT-3-20261222.md](automation/ANTIGRAVITY-PERMISSION-AUDIT-3-20261222.md)。
- **2026-12-22 使用枠参考記録（UI 表示差分、厳密比較不可）**:
  - Hydrogen（UMA64 文書保存）: Gemini 5 時間枠 `100% → 94.04%` / 週間枠 `90.20% → 88.46%`
  - Claude Sonnet 5.5 Medium（`AUDIT-3`）: Claude 5 時間枠 `100% → 40.86%` / 週間枠 `100% → 70.43%`
  - Helium（`AUDIT-3-R1`）: Gemini 5 時間枠 `94.18% → 92.26%` / 週間枠 `88.50% → 88.12%`

## 55. M-19 実機調査コマンド安全性改善（A / B / B-R1）と Codex 使用枠記録（2026-12-22）

- **実施モデル**: `M-19-A` / `M-19-B` / `M-19-B-R1` は Codex medium で実施した（`M-19-SAVE` は Antigravity Gemini Helium Medium）。詳細: [M-19 記録](automation/M-19-INVESTIGATION-SAFETY-20261222.md)。

| 時点 | 5 時間枠残り | 週間枠残り | 備考 |
|---|---:|---:|---|
| M-19-A 開始前 | `100%` | `60%` | — |
| M-19-A 終了後 | `89%` | `58%` | — |
| M-19-B-R1 終了後 | `57%` | `53%` | コンテキスト使用量 `260K / 475K` |

- **注記**: A 開始前から R1 終了後までの表示上の差は **5 時間枠 43 ポイント、週間枠 7 ポイント**。**B 単独の消費量は未確認**。実トークン数への換算は行わない。別の ChatGPT 利用等の影響を排除できないため、M-19 単独の正確な消費量とは扱わない。

| 工程 | 実機操作 | 実機操作の手動承認 | 共有公開の手動承認 |
|---|---|---:|---:|
| M-19-A | なし（SSH 0 / SCP 0） | 0 回 | 1 回 |
| M-19-B | 39 回（SSH 31 / SCP 8） | 0 回 | 1 回 |
| M-19-B-R1 | 22 回（SSH 20 / SCP 2） | 0 回 | 1 回 |
| M-19-SAVE | GitHub 保存（push）時の実測値を `SAVE-REPORT.md` / 最終報告に記録 | 未確定（保存処理前） | 未確定（公開処理前） |

## 56. M-01 `monitor_ended` 終了競合修正（A / B / SAVE）の記録（2026-12-23）

- **概要**: `M-01-A`（ThinkPad Linux PS 7.4.22 オフライン回帰: 決定的 54 件・旧基準 28 件 PASS）、`M-01-B`（EVO-X2 Windows PS 5.1.26100.10248 x64 通常権限 SSH セッション 0 非 GPU 回帰: `D1`〜`D7` 全 PASS、`D2` 初回 FAIL→テスト側修正後 PASS）を経て、`M-01` を **`CLOSED`（修正採用・非 GPU 検証完了）** として GitHub `main` に保存した（[M-01 記録](automation/M-01-MONITOR-LIFECYCLE-20261223.md)）。
- **境界**: 正式ランチャー・監視ツールの実機配置・有効化、`TOOL-PINS` 更新、有人対話セッションでの正式 Run、実 ADLX/WDDM GPU 計測、製品ビルドは未実施（`M-01`〜`M-03` 完了後の累積検証で実施）。

| 工程 | 実機操作 | 実機操作の手動承認 | 共有公開の手動承認 |
|---|---|---:|---:|
| M-01-A | なし（SSH 0 / SCP 0） | 0 回 | 1 回 |
| M-01-B | 81 回（SSH 73 / SCP 8） | 0 回（SSH セッション 0 許可・AMD 候補照合は別記録） | 1 回 |
| M-01-SAVE | GitHub 保存（push）時の実測値を `SAVE-REPORT.md` / 最終報告に記録 | 未確定（保存処理前） | 未確定（公開処理前） |

## 57. M-02 既知無害イベント厳密分類（A / B / SAVE）の記録（2026-12-23）

- **概要**: `M-02-A`（ThinkPad Linux PS 7.4.22 オフライン回帰: 候補 168 / 基準 167 チェック、M-01 両版各 54 チェック、旧 WER 39 テスト、Startup Check 27、M-19 23、HIP-4 7 等 PASS）および `M-02-B`（EVO-X2 Windows PS 5.1.26100.10248 x64 通常権限 SSH セッション 0 非 GPU 回帰: B1〜B5 全 PASS、候補ソース追加変更なし、実ログ 6 件監査 PASS・実ログ陽性 SKIP・保存済み実 XML 陽性 PASS、67 PID 不在・RAM/commit 回復 PASS）を経て、`M-02` を **`CLOSED`（修正採用・非 GPU 検証完了）** として GitHub `main` に保存した（[M-02 記録](automation/M-02-KNOWN-BENIGN-EVENTS-20261223.md)）。
- **境界**: 正式ランチャー・`Read-PpEventDelta.ps1`・監視ツールの実機配置・有効化、`TOOL-PINS` 更新、有人正式 Run、GPU 実測、製品ビルドは未実施（`M-01`〜`M-03` 累積検証で実施）。
- **AMD 常駐プロセス確認**: 2026-12-22 および 12-23（同種確認 2 回）の `cmd.exe` 経由 `AMDRSServ.exe`（例: PID `6584`）は未照合のため停止・無効化・全体除外せず確認継続。

| 工程 | 実機操作 | 実機操作の手動承認 | 共有公開の手動承認 |
|---|---|---:|---:|
| M-02-A | なし（SSH 0 / SCP 0） | 0 回 | 1 回 |
| M-02-B | 30 回（SSH 25 / SCP 5、タイムアウト 0） | 0 回（AMD 常駐系候補の運用者確認 1 回は別記録） | 1 回 |
| M-02-SAVE | GitHub 保存（push）時の実測値を `SAVE-REPORT.md` / 最終報告に記録 | 未確定（保存処理前） | 未確定（公開処理前） |

## 58. M-03 複数ケース連続計測上位コントローラー（A0 / A1 / B / SAVE）の記録（2026-12-24）

- **概要**: `M-03-A0`（Opus Phase 0〜A F6 → Neon Phase A F7〜E 引き継ぎ・設計完了）、`M-03-A1`（実装候補 3 ファイル +765 / -0 行・ThinkPad Linux PS 7.4.22 オフライン回帰: M-03 174 / M-01 54 / M-02 168 / M-19 23 PASS）、`M-03-B`（EVO-X2 Windows PS 5.1.26100.10248 x64 通常権限 SSH セッション 0 非 GPU 隔離検証: M-03 174 / M-01 54 / M-02 168 / M-19 23 / WindowsResource 3 / NTFS 33 / Stop-Resume 33、実 Mutex 同一セッション競合・放棄、候補ソース変更 0 バイト）を経て、候補と検証記録を GitHub `main` に保存した（[M-03 記録](automation/M-03-ATTENDED-BATCH-20261224.md)）。**正式採用は保留し `M-03` は `OPEN` 維持**。
- **境界**: 正式配置・有効化・`TOOL-PINS` 更新・GPU 実測・製品ビルド・公式カーソル更新は未実施。System `80096`–`80098` `safety_hold` 未解決（Application 39 件は既知 WER 再掲で区別）、`Global` Mutex アクセス拒否・`Local` Mutex セッション間不可視、子 `L43` pin 不一致を累積正式配置工程へ引き継ぐ。

| 工程 | 実機操作 | 実機操作の手動承認 | 共有公開の手動承認 |
|---|---|---:|---:|
| M-03-A0 | なし（SSH 0 / SCP 0） | 0 回 | 1 回 |
| M-03-A1 | なし（SSH 0 / SCP 0） | 0 回 | 1 回 |
| M-03-B | 150 回（SSH 125 / SCP 25、タイムアウト 0） | 0 回（運用者確認・協力 4 項目は別記録） | 1 回 |
| M-03-SAVE | GitHub 保存（push）時の実測値を `SAVE-REPORT.md` / 最終報告に記録 | 未確定（保存処理前） | 未確定（公開処理前） |
