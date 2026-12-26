# B 実機非 GPU 検証計画の独立レビュー（B-PLAN-REVIEW）

対象文書: `B-NON-GPU-TEST-PLAN.md`（A1 レビュー ZIP 同梱）

## 1. 全体評価

`B-NON-GPU-TEST-PLAN.md` は B0（開始前）→ B1（隔離配置・静的検証）→ B2（Windows 固有機能検証）→ B3（退出・回復確認）の 4 段階構成、旧配置・旧資産保護、試験用 dummy と配布ツリーの物理分離、公式カーソル不変の方針を適切に押さえている。

一方で、本書は別工程の `AUDIT-R1`/`AUDIT-R2`/`AUDIT-SAVE`（`42e33a7c555b0a22e538304399f8e3d8669c9b22`）完了前に作成されたため、以下の実機運用上の補完（`F-05`）および A1 コードレビュー由来の追加検証項目（`F-01`〜`F-04`）を B 開始前のチェックリストに反映する必要がある。

---

## 2. 各フェーズの整理と不足点の補完

### 2.1 B0（開始前条件）

- **R2 監査終端の反映（必須修正）**:
  - `B-NON-GPU-TEST-PLAN.md:7,9` は「A0 の末端」「A0 の別 session cmd」と記載しているが、すでに `AUDIT-SAVE`（`42e33a7c...`）で R1/R2 監査および運用者判断票（`OPERATOR-DECISIONS-R2.md`）が保存済みである。
  - B0 の追加イベント監査は **R2 監査終端（`System 80684` / `Application 55106`）** からの自然増分を小ページで監査する（連続性・`OLD 43744/38964` 不変・Boot `80475` 変化有無を確認）。
  - **公式イベントカーソル（`System 75226` / `Application 49460`）は絶対に更新しない**。
  - R2 で観測された未確認の **`powershell.exe` PID `14264`**（WS `109.7 MiB`, Private `85.9 MiB`）について、開始前に運用者が確認または終了する。
- **B 開始前に必要な運用者判断（事前ゲート）**:
  1. `OPERATOR-DECISIONS-R2.md`（`DEC-D1`, `DEC-D2`, `DEC-D3A/B`）の採否と未確認 PID `14264` の扱い確定。
  2. 隔離配置先 `C:\llama-build\automation\cum-a1-1226` への新規展開許可、および B 用一時試験ツリー（配布先外）の作成・非 GPU dummy 実行許可。
  3. RDP Session 1（`ai`）での運用者協力可否の確認（下記 §3）。

### 2.2 B1（隔離配置と静的検証）

- **配置と検証**:
  - 空の `C:\llama-build\automation\cum-a1-1226` に `M-01-M-03-CUMULATIVE-A1-DEPLOY-20261226.zip`（SHA-256 `d58f5e44...`）のみを展開し、`Verify-Stage.ps1` で `DEPLOYMENT-MANIFEST.tsv`（SHA-256 `218d1c86...`）と全 130 件・BOM・PS 5.1 AST・reparse point を照合する。
  - **ACL 確認の追加（必須）**: `evox2-runner`（SSH）で展開した場合でも、通常ユーザー `ai`（RDP Session 1）が `cum-a1-1226\launcher\batches`・`runs` および親の `C:\llama-build\automation\Evox2-Attended.owner` に対して作成・排他書込み・削除権限を持つことを B1 で事前確認する（権限変更は禁止。不足時は停止して運用者判断）。
  - **大文字小文字規約の確認（`F-07`）**: `Assert-A1Location` と `Test-AttendedInputs.ps1:33` は `-ceq`/`-cne` のため、呼び出しパスは厳密に `C:\llama-build\automation\cum-a1-1226\launcher` とする。
- **329 件の外部依存照合方法の明確化（必須）**:
  - 内訳は `RUNTIME-PINS.json` 316 件（ROCm 274 / Vulkan 19 / external 23）、`FIXED-INPUTS.json` 11 件（models 3 / inputs 8）、`TOOL-PINS.json` 外部 2 件（ADLX / WDDM 補助 EXE）。
  - 小容量 **326 件** は読み取り専用でパス・サイズ・SHA-256・非 reparse point を直接照合する（実行・ロード禁止）。
  - 大容量 GGUF **3 件**（数十 GiB 級）は、`Test-AttendedInputs.ps1:60-63` の契約に合わせて **パス・サイズ・`LastWriteTimeUtc`・非 reparse point** の照合＋既存 A0/過去証跡の SHA-256 参照を基本とし、Standby/Metafile RAM 圧迫を避けるため無計画な一括フルハッシュ計算を行わない（フルハッシュを行う場合は運用者判断で 1 件ずつ RAM 回復確認付きで実施）。
- **dummy から GPU・モデルへの実行経路遮断**:
  - 配置候補 ZIP には dummy が 0 件であることを A1 独立レビューで確認済み。B 用の試験 dummy は必ず別の一時ディレクトリに配置し、モデルパス・`llama-cli.exe`・`llama-bench.exe`・ADLX/GPU API 呼び出しが存在しないこと、および試験用 Mutex 名・所有ファイル・パイプ名・出力先が本番と物理分離されていることを二者で確認してから実行する。

### 2.3 B2（Windows 固有機能検証 — 追加推奨項目）

`B-NON-GPU-TEST-PLAN.md` の既存 B2 表に加え、今回の独立レビュー（`F-01`〜`F-04`）から以下を B2 必須確認項目に追加する。

1. **`Add-Type` P/Invoke と偽 peer 接続競合（`F-04`）**: Desktop PS 5.1 x64 で `Evox2A1.Peer`（`GetNamedPipeClientProcessId` / `GetNamedPipeServerProcessId`）が正常コンパイル・動作し、別プロセスが先にパイプ接続した場合に `Wrong child` / `Wrong supervisor` で即拒否されること。
2. **パイプ `Flush()` ブロック境界（`F-01`）**: 接続後に読取りせず停止・終了する異常子プロセスを注入し、親が無期限ハングせず規定動作することを確認する。
3. **`Start-Process` 直後の `MainModule.FileName` 連続耐性（`F-02`）**: 連続起動（例: 10 回程度）で `Win32Exception (299 / ERROR_PARTIAL_COPY)` による誤 HOLD が発生しないか確認する。
4. **dispatch 例外時の子終了確認（`F-03`）**: `STOP during dispatch` または grant 失敗注入後、親が `HALTED_HOLD` で終了した直後に子が速やかに終了し、M-19 で残留 0 件であること。
5. **実 NTFS ジャンクション / シンボリックリンク（`INV-03`）**: 一時試験ツリー内でジャンクションを作成し、`Assert-A1Location` および `Receive-A1Grant` が確実に拒否すること。

### 2.4 B3（退出・回復確認）

- 事前・事後の M-19 診断（PID・Creation FILETIME・絶対パス、RAM/commit 両ランキング、残留 0 件）、R2 終端以降の自然イベント増分監査、旧配置・旧資産のハッシュ不変確認、一時試験ツリーの片付け（本番 `cum-a1-1226` は `APPROVED-SEQUENCE.json` `HOLD`・0 件のまま保全）を完了して閉じる。

---

## 3. 通常ユーザー（RDP Session 1 `ai`）と SSH（Session 0 `evox2-runner`）の役割分担

| 工程・項目 | 実行主体・セッション | 運用者協力の要否 |
|---|---|---|
| B0 事前 M-19・イベント増分監査・旧資産ハッシュ記録 | SSH Session 0 (`evox2-runner`) | 任意（PID `14264` 確認のみ運用者） |
| B1 配置 ZIP 転送・展開・`Verify-Stage.ps1`・外部 329 件静的照合 | SSH Session 0 (`evox2-runner`) | 承認のみ |
| B1 `ai` 書込み ACL 確認・`Test-Preparation.ps1 -Mode Plan`（Desktop 5.1） | **RDP Session 1 (`ai`)** | **必須** |
| B2 単一セッション内 M-01 / M-02 / M-19 / M-03 / Pipe / 原子保存 | **RDP Session 1 (`ai`)**（有人デスクトップ 5.1） | **必須**（または運用者起動） |
| B2 別セッション間 `Global` Mutex 競合・AccessDenied 実証 | **SSH Session 0 (`evox2-runner`) ＋ RDP Session 1 (`ai`) 同時** | **必須** |
| B3 事後 M-19・イベント増分・旧資産不変確認・ログ回収 | SSH Session 0 (`evox2-runner`) | 結果確認・B 完了判定 |

## 4. 実機操作の上限と停止条件（推奨基準）

- **M-19 診断**: `-Top 20`、出力上限 64 KiB、コマンド上限 30 秒。
- **イベント監査**: 1 ページ上限 100 件、最大 5 ページ（R2 終端 `80684` / `55106` 以降）。
- **B2 個別試験**: 1 ケースあたり上限 60 秒（合成低負荷ダミーのみ、GPU・モデル呼び出し 0 回）。
- **即時停止条件**: SSH タイムアウト、予期しない新規 Level 1/2/3 または未分類イベント、空き物理 RAM `< 18 GiB` または commit 余裕 `< 110 GiB`、未知プロセス残留、旧資産ハッシュ変化、ACL 拒否（権限変更禁止）。
