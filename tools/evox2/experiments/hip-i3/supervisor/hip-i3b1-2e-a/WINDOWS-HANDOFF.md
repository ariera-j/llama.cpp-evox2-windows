# Windows handoff

**独立レビュー待ち。モデル実行を有効化していない。** 次回は事前検査・最小ビルド、個別承認済みload-only 1回、短い推論、標準計測の順。EVO-X2の既存B-5、w68、build-h3n/h3t、診断R2、製品は保全する。

## 1. 新boot／同一bootと配置・ビルド確認

- R4-R4の `Read-ResumeBoot.ps1` と再開判定、`GPU-REQUALIFICATION.md`、B-5 R4B-2のGPU binding/時計証拠を再利用。Kernel-General/12 XML StartTime、Kernel-Boot型、起動履歴、旧PID/creation寿命・named events、System/Applicationのカーソル、P-MODE、ドライバ/UMA、RAM/commit、競合・残留を照合。従来R4のCIMに入る前監査はこの工程では使えない。固定R4のnative boot/event収集とprocess censusを使い、候補の `-NoCim` 経路で前後のnative RAM、起動、P-MODEを取得。時計のスリープ・再開境界があればR4の適格化をやり直す。
- 同一bootなら既存bindingの実バイトと現在の登録、時計、環境を照合。新bootならR4-R4の既存GPU収集でHIP BDF / SetupAPI BDF / WDDM BDF、DXGI LUID、D3D12 node数、ADLX PNPStringとboot tick/QPC/UTCの照合を再取得し、新boot bindingを独立レビューで確定。固定ADLX exeを引き続き `C:\llama-build\automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe` から使用。旧boot原証跡と既存配置を保全。新bindingは **新規** `C:\llama-build\automation\hip-i3c3-b12ea\standard\adapter-binding.json` に置く。
- 既存B1-2CのPhase 1 read-only probeを必要なbootの予算確認に1回。EXE 200,192 B、SHA `e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49` とアプリディレクトリの3 HIP DLLを照合し、stdout/exitを保存。`boot-gpu-qualification.json` は `boot_filetime`、`probe_exit`、`probe_sha256`、`hip_pins`（3 DLL名とSHA）、`phase1`（probe JSONそのまま）から作りSHAを固定。HRESULT、0/0、gfx1151、runtime、LUID、BDF、single-node、HIP free、LOCALを確認。B1-2D-Bの64 MiB再試験は省略する。
- 新規source/buildで固定base `ce6ce3646d7da98b028447b8f42697c78f26f897` にB1-2 R2の `hip-i3b1-2.patch`、次に `B1-2-R2-to-B1-2E-A-driver.patch` を順に検査・適用。実体はdriver 1ファイル。成功済み `Build-ROCm.ps1` / build-h3n のSDK・VC・runtime条件を先にoffline preflightで照合。診断ターゲットはR2 ZIPの `evidence/run_b12a_r2_build.bat` の構成とツールchainを引き継ぎ、source/build/out先だけを新規短パスに変更。Ninja Multi-Config Release、VS2022 x64、TheRock 10.0.0 clang/clang++、gfx1151、`GGML_HIP=ON`、`GGML_HIP_GRAPHS=ON`、`GGML_HIP_NO_VMM=ON`、`GGML_BACKEND_DL=ON`、`LLAMA_EVOX2_LOAD_DIAG=ON`。`cmake --build <新規build> --config Release --target evox2-model-load-diag`。ビルド依存ライブラリはCMakeが必要分を作る。実行ディレクトリにはR2のpin済み5 DLLを再利用し、新ビルド依存物の暗黙置換を避ける。ABI static assertと `dumpbin` を実行し、新driverだけのpinを得る。フル製品ターゲット、GPUスモーク、OFF比較はこの段階に含めない。
- 既存R2 driverには `EVOX2_STRING_IMPL(x)` / `EVOX2_STRING(x)` の2段展開があり、`decltype(&hipGetDeviceProperties)` と同じヘッダー展開名 `hipGetDevicePropertiesR0600` を指定する。GetDeviceCount/GetDevice/RuntimeGetVersion/DeviceGetPCIBusId/MemGetInfo/PointerGetAttributesも同じ方式。固定DLLの `dumpbin /exports` と新driver・R2 plugin群の `/imports` / `/dependents` で7 API名と推移・遅延importを確認。AMD HIP直接importをdriverに追加しない。wmain 前のPE importの検索、System32 CRT、model-bin内の固定依存、起動CWD/PATHも確認する。wmain後のpluginは絶対パスでloadし、`APPLICATION_DIR | SYSTEM32`、環境 override拒否、実module pathを検査。
- stageはD-Aの照合済みB-5接続treeに本overlayを適用し、`WINDOWS-PINS.tsv` のstage行だけを新規配置。PS 5.1のParser.ParseFileで変更3 PS1と2標準モジュールを含む実行ファイルを構文検査。aliases/reparse、ACL変更が必要、旧pinの混在、部分配置、未承認データなら停止。新driver＋R2の5 DLLとh3nのruntime 8 DLLを新規 `model-bin` へ配置し、h3nの既存manifestと原ファイルを照合して `rocblas\library` の**全150ファイル**の相対名・サイズ・SHAを取得。16,956,915 B合計、ハッシュ一致、非reparseの同treeのみを使用。新ABI、rocBLAS dataのアクセス先、Python/PS pinを照合し、他のDLL/データや別ライブラリー検索先を許容しない。
- 型・stride・サイズ・割当・placement参照はSHAを固定した同梱 `fast-reference.json`。固定モデルSHAは既存の2026-11-26 bench台帳。実起動ではnativeの共有読み取りhandleで指定GGUFを保持し、size/mtime/SHAを同じhandleで実照合してから起動。SHA計算はモデルの読み取りを伴うので、この読み取りも当日の承認範囲に入れる。1シャードのみ。SHA読取によりファイルキャッシュ状態が変わり得るため、後続速度計測のcold/warm条件は別記録。

## 2. 対象1回の実行・回収

固定pinsから `MODEL-CAPSULE-TEMPLATE.json` を補完。新規load-only RunId、期限、レビュー/運用者の承認、当該boot binding、新driverのサイズ/SHA、rocBLAS個別pin全件を確定し、原JSONのSHAを作る。RunIdディレクトリはexclusiveで一度だけ作る。途中停止したRunIdも同じ手順で再利用しない。候補の既定 `model` は従来どおり exit 3。

```text
python3 -I -B run_hip_i3_load.py model-experiment --approval <approved-json> --approval-sha <sha256> --out-root <local-output>
python3 -I -B run_hip_i3_load.py recover --approval <approved-json> --approval-sha <sha256> --out-root <local-output>
```

controller の既存SSH確認と承認ポリシーを使用する。既存の認証を保全し、D-Bの実行者固有SSH identity指定をこの候補に導入しない。起動は在宅で進行を確認。起動後、B-5のlease、held PID/creation、RAM 250 ms、host/ADLX/events 2 s。RAM/commit、HIP/DXGI、期限、監視、event異常、競合・残留、停止と回復は承認書の通り。監督のwallはchild spawnから180秒。ADLXは既定の収集処理で220秒の有界実行。準備・全ファイルSHA時間を含めたtransport上限900秒。開始後の新たなGPU allocationは1回。同期呼出しで7.5秒を超えた場合、child側guardは復帰時にheartbeat期限切れとして拒否し得る。上限延長や再実行は別承認。終了コード/manifestを受領した同一RunIdのrawを回収し、既存B-5 replayに独立判定させる。

合格条件は `LIVE_MODEL_LOAD_EXPERIMENT_PASS`、既存B1-2 `PLACEMENT_PASS`、FAST 50/FP3 16を含む1,239件の配置・参照照合、非 managed/ROCm0通常device、CPU embedding、guardとpost-arenaのPID生データ対応、解放、終了0、全監督・event・回復・残留zero。`model-pin.json` と固定run ledger・driver JSONLはraw manifestに入る。失敗時も回復取得を試み、失敗したまま保全。SSH/census/boot未確認はUNCONFIRMED。異常再起動・OS停止では自動再接続・再実行せず人手で復旧し、旧証跡を変更しない。

## 3. 短い推論と性能計測へ

load-only成功後に [PERFORMANCE-HANDOFF.md](PERFORMANCE-HANDOFF.md) の固定条件を別に承認する。初回は在宅中のみ。
