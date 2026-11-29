# HIP-I3-B2 自己レビュー

B2-1の変更と最新検証は [B2-1レビュー指摘対応](HIP-I3-B2-1-REVIEW-RESPONSE.md) と [Windows非モデル試験計画](WINDOWS-NON-MODEL-TEST-PLAN.md) に記録した。以下は修正前B2の経緯。

**判定は独立レビュー待ち。実モデルロードは HOLD。**

## 確認した境界

- 指定 main の運用文書5本、リポジトリ AGENTS、監視ソースの blob、標準 Build-ROCm の引数を調べた。通常 Monitor、RamDetail、ADLX wrapper/実装は既存ローカルコピーと固定 main の blob が一致した。I1/I2 の fixture runner は SSH と原ログ照合、イベントカーソルの設計参照とした。
- B1-1 のアーカイブと21収録対象およびマニフェスト本体を固定原本に照合。patch、driver、CMake、参照は B1 の元 ZIP と同一。B1-1 は同一バイトの ZIP を同梱した。オフラインの B1 判定は固定 audit/reference の SHA を読み合わせ、承認由来の limits・モデルパス・mode を別入力として渡す。
- 未応答の lease challenge は1件。遅延応答、以前の deadline を越えた応答、stop 後の通知は復活に使えない。B1 用 heartbeat の期限と壁時計経過は別に検査。監視ログの CSV 行を生バイト SHA で結び、通常/PID・RamDetail・ADLX の取得値、時系列、PID/FILETIME、前後窓を再検査する。外部監督の JSONL と B1 ログをともに boot tick で照合する。
- 上流遮断、監視欠測、期限切れで stop を先に要求し、heartbeat を停止。stop event delivery、grace deadline、terminate、終了確認期限、実終了値を記録する。保持ハンドルの同一性が足りないときは強制停止せず、終了・回復が観測できなければ運用者確認待ち。
- 総合モデル成功条件は外部の一回承認、実行物・DLLと来歴、B1 audit 50 FAST・16 FP3・1,239 tensor、実終了0、開始/終了と lease/deadline、監視の整合、重大イベントなし、P-MODE/boot維持、解放・残留なし・資源回復、原バイト完全一致。現行リリースゲートは model 成功発行を保留する。

## オフライン結果

B2 Python 49件中 **48 PASS、1 SKIP**。SKIP は Windows のネイティブイベント種別、初期状態、衝突の試験。固定 B1-1 を一時展開して35件中 **32 PASS、3 SKIP**。B1-1 の SKIP は patched source を要する静的項目。Linux PowerShell 7.4.11 で2ファイルの PowerShell AST、UTF-8 BOM、予約変数の不使用を確認した。JSON Schema 2020-12 の構造と合成 fixture を検査した。

独立レビューで指摘された 1,124,580 ms の driver 単調時計差を再現。B1-1 CLI は `PLACEMENT_PASS` を記録し、B2 は承認値 900,000 ms に対して `FAIL` を返した。監督が実測した process 全時間の超過は別の異常注入で拒否した。終了後 RAM 差、イベント分類偽装、監視原行の hash 差、原ログ欠落/破損、実終了と driver 終了不一致もそれぞれ拒否した。

Linux の実子試験では通常終了、上流 EOF、controller の強制終了、lease 失効時の協調 stop、hang 後の保持対象の終了、同一 run ID の再試行拒否を確認した。初回の実子試験で buffered stdin を保持する daemon thread が CPython 終了を妨げたため、生の複製ファイル記述子による通信へ変更した。再実行で終了コードと raw 回収が整合した。

## Windows 前の未検証

1. B2 は Win32 非モデル経路を実装した。標準ライブ監視を正規化して期限ループへ渡す adapter、イベント通知・回復の実機収集、および B1 起動の配線は接続設計段階。pre-audit と非モデル code から model 起動は到達不能。
2. Windows 5.1 と選定 CPython での OpenSSH/stdio 挙動、SCP/SFTP の Windows パス、時刻精度と監視の時計校正、既存 SSH ジョブとの関係、SDDL と handle 寿命、実 Win32 API、確実な stop/grace/exit、TTL と故障注入を実機で確認する。起動ラッパーの自己ハッシュは信頼済み既存 staging ACL に依存する。パスや DLL を読み取りから起動まで固定する実機運用を別レビューする。
3. WDDM の target PID カウンターは GPU コンテキスト生成前に未出現の可能性がある。既存ソースでは対象プロセス生存中のサンプルを得られるが、B1 start 前に必須値が得られるかは未検証。開始前に適用可能なシステム/adapter 指標と、GPU コンテキスト生成後に必須となる PID 指標の扱いを実機計測で決定する。取得失敗はゼロへ変換しない。RamDetail の標準 flush は1秒周期なので、250 ms の取得周期と有効データ公開遅延を別に測り、必要なら B2 専用の短い公開経路をレビューする。
4. GPU または OS が停止すると supervisor、ログ、終了確認も停止し得る。監督自体を失った場合、B1 の handle/heartbeat は協調点でのみ機能する。Job Object を導入しておらず、強制復旧を保証できない。raw 回収は終了済みファイルのみ。異常時に復旧済みとは判定しない。

物理上界が未確認の状態では full charge。固定 92,951,820,544 B と4 GiB床で約90.568 GiBを要し、24.97 GiB参考値では拒否される。このレビューの完了はモデル解除条件の成立を意味しない。別承認の短い build、非モデル監督/故障注入、無負荷 API、限定割当と停止遅延、その結果に基づく一回承認が必要。
