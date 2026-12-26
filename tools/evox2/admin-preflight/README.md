# EVO-X2 Admin Preflight (`tools/evox2/admin-preflight/`)

- **対象スクリプト**: `Invoke-Evox2AdminPreflight.ps1`
- **状態**: Phase 1 A4 限定修正版・オフライン静的/仕様モデル検証済み（**Windows PowerShell 5.1 実機非 GPU 検証未実施・正式採用 HOLD**）
- **位置づけ**: 計測セッション開始前の管理者権限による一括環境点検ツール（読取り専用・自己完結型・非 CIM 専用）

## 1. 役割と境界

- **目的**: 運用者が管理者 PowerShell 5.1 で毎回手動実行していた環境確認（全ユーザー BITS、Delivery Optimization + PerfSnap、Windows Update 状態・ワーカー、再起動保留 4 キー、Windows Time 同期状態・関連イベント、指定 PID の非 CIM 個体照合、同時刻 RAM/commit 参考値）を 1 コマンドで採取し、圧縮 JSON と短い要約（`SUMMARY.md`）を生成する。
- **計測運用上の位置づけ**:
  - 以下の 3 種類の計測に共通する「一連の計測セッション開始前」の点検として使用する:
    1. 実績がある条件での手動計測
    2. 初回条件での手動計測
    3. 自動・連続計測
  - 連続計測の各ケースごとに管理者一括点検を繰り返す必要はない。ただし既存のケース単位安全ゲート・イベント確認・RAM/commit・残留・回復判定は省略しない。
  - 鮮度条件は**計測セッション開始時に同一 Boot かつ原則 30 分以内**（30 分は各計測の実行時間制限ではない）。再起動・HOLD・更新処理発生・異常終了・状態変化時は再点検を要求する。
- **非代替・非干渉**:
  - M-19 (`Read-Evox2InvestigationState.ps1`) の代替ではなく、M-19 原判定を解除しない（`replaces_m19=false`, `clears_m19_hold=false`）。
  - GPU 計測の正式承認を生成しない（`authorizes_gpu_benchmark=false`）。
  - 公式イベントカーソル（`System 75226` / `Application 49460`）を更新しない。
  - Windows 設定・サービス・プロセス・イベントログ・ACL を変更しない（ACL 自動修正禁止）。
  - 既存 `startup-check` / `Read-PpEventDelta.ps1` / `M-01`〜`M-03` 累積版 A1 に一切干渉しない。

## 2. CommandLine 取得の分離・個人識別情報最小化（A2 変更）

- 通常点検から CommandLine 取得機能（旧 `-IncludeCimCommandLine` およびマスク処理）を削除した。
- PID 個体照合では `pid`、`image_path`、`creation_filetime`（100ns 文字列）、`owner_sid`、`session_id`、`parent_pid` のみを取得する。アカウント表示名（`owner_account` / `DOMAIN\User`）は収集・保存しない。
- **不明プロセスの CommandLine が必要な場合の個別調査手順**:
  - 通常点検で不明 PID を検出した場合は、運用者が既存の個別確認手段（例: 既存の Process Explorer、または対象 PID を限定した管理者 PowerShell での手動読取り確認）で個別に確認し、秘密情報・認証情報を含めない形で必要情報のみを記録する。

## 3. 保護配置と事前準備（運用者手動・エージェント直接配置禁止）

- **ソース取得元**: `C:\llama-build\llama.cpp-evox2-windows-r6`（運用者が GitHub `main` と同期）
- **管理者実行コード配置先（第一候補）**: `C:\llama-build\admin-tools`
- **代替配置先**: `C:\Program Files\Evox2\AdminTools`（第一候補または祖先ディレクトリで安全性を確保できない場合に使用。`C:\llama-build` の ACL は広範囲に変更しない）
- **点検結果出力先**: `C:\ProgramData\Evox2\AdminPreflight`
- **禁止**: `C:\llama-build\automation` 等のエージェント書込み可能領域からの管理者実行は禁止（スクリプト本体でも拒否する）。
- 詳細な配置・ACL・SHA-256 確認手順は `ADMIN-DEPLOYMENT-PROCEDURE.md` を参照。

## 4. 実行例（Phase 1-B 実機承認・保護配置後）

```powershell
# 基本実行（保護配置先から絶対パスで実行）
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned `
    -File C:\llama-build\admin-tools\Invoke-Evox2AdminPreflight.ps1

# 指定 PID 照合付き（非 CIM 個体照合のみ・重複自動排除・最大 16 PID）
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned `
    -File C:\llama-build\admin-tools\Invoke-Evox2AdminPreflight.ps1 -TargetPids 6584, 1234
```

## 5. 出力ファイル

`C:\ProgramData\Evox2\AdminPreflight\admin-preflight-<yyyyMMdd-HHmmss>-<PID>-<8hex>\` 配下に原子的に確定する。

1. `admin-preflight.json`: 圧縮 JSON（UTF-8 無 BOM、上限既定 `16,384 B`、超過時は異常理由を保持した fail-closed `INCOMPLETE_OUTPUT_LIMIT`）
2. `SUMMARY.md`: 運用者・AI 向け短い要約（設計目標 `<= 16 KiB`、異常・未確認項目を優先保持）
3. `MANIFEST.json`: 成果物一覧・SHA-256・後続アーカイブ用ライフサイクルメタデータ（30 日通常参照・自動削除なし）
4. `SHA256SUMS`: 上記 3 ファイルの SHA-256（確定前に全 4 ファイルの読戻し検証を実施）

## 6. 終了コード

| 終了コード | 意味 |
|---:|---|
| `0` | `CLEAR_SNAPSHOT`（全項目取得完了・異常なし。ただし運用者目視確認項目は別途必須） |
| `2` | `ATTENTION_REQUIRED`（全項目取得完了だが、稼働中/非クリア転送・更新ワーカー・再起動保留・時刻未同期/同期エラー・対象 PID 要確認・旧 `.staging` 残留等あり） |
| `3` | `INCOMPLETE_FAIL_CLOSED`（1 項目以上の取得失敗・タイムアウト・残留プロセス疑い・アクセス拒否・未対応・PID 識別情報欠損・出力上限超過） |
| `1` | 引数不正・非管理者拒否・配置先/出力先/親/祖先 ACL または reparse 信頼境界違反・上書き拒否・致命的例外 |
