# B-2 Windows ビルド手順（未実行）

対象は TheRock 10.0.0、AMD clang++ 23.0.0git、MSVC x64、gfx1151。Windows 作業の別承認後、固定 main の AGENTS、STATUS、AGENT-RULES、RUNBOOK と既存ビルド監督・適格化手順に従う。以下は監督下のコマンド引数。単独での実行許可を与えない。各工程の終了コードが非ゼロ、入力差異、診断未解決、静的検査不成立なら停止しログを返す。

1. 共有 ZIP を担当者の作業領域へコピーし通知された外側 SHA-256 と CRC を確認。作業領域だけで展開し SHA256SUMS 全件を照合。未使用の C:\llama-build\automation\d53c2cb に pp-source と MANIFEST.json、SHA256SUMS を承認された方法で転送、全転送ファイルを再照合。build、runtime を新規作成。ログは既定ログ領域へ。既存 d53r11c、w68、d53r9c と SDK は読み取り専用。診断ビルドは別の新規ルート・別 EXE pin とする。
2. 固定 main の tools/evox2/experiments/hip-5/r10-qualification/pp-build/compile-start.json と PP-A0-BUILD-MANIFEST.json を元に clang、ggml include、両 import lib、bcrypt、SDK、環境を照合。VS2022 x64 既定環境を使う。以下の PowerShell 5.1 断片で候補を列挙し、複数・欠落なら自動選択しない。ヘッダと lib が同じ TheRock 10.0.0 成果物であること、dumpbin /headers と /all で x64、参照先 amdhip64_7.dll、全 HIP API シンボル対応を確認。未確認のパスを固定しない。

~~~powershell
$ErrorActionPreference='Stop'
$root='C:\llama-build\automation'
$stage="$root\d53c2cb"
$src="$stage\pp-source"
$sdk='C:\TheRock\build\.venv\Lib\site-packages'
$cc="$sdk\_rocm_sdk_devel\lib\llvm\bin\clang++.exe"
$libs=@(Get-ChildItem -LiteralPath $sdk -Recurse -File -Filter amdhip64.lib)
$hdr=@(Get-ChildItem -LiteralPath $sdk -Recurse -File -Filter hip_runtime.h | Where-Object { $_.Directory.Name -eq 'hip' })
$libs.FullName
$hdr.FullName
if ($libs.Count -ne 1 -or $hdr.Count -ne 1) { throw 'resolve SDK identity' }
$hiplib=$libs[0].FullName
$inc=$hdr[0].Directory.Parent.FullName
$pin=[ordered]@{path=$hiplib;bytes=$libs[0].Length;sha256=(Get-FileHash -LiteralPath $hiplib -Algorithm SHA256).Hash.ToLowerInvariant()}
$pin | ConvertTo-Json
~~~

3. build を cwd とし、まず --version、各 argv に -### を加えた dry run で実パス、device libs、gfx1151、wave32、CRT /MD、丸めフラグを確認。HIP SDK 自動検出が成立しない場合は既存の固定 SDK root と bitcode 所在を検証し --rocm-path / --hip-device-lib-path を明示して再審査。フラグ非対応や無視、近似除算への置換を許容しない。次は承認された個別コンパイル・リンクの引数。長時間コンパイルの PID、Creation FILETIME、CPU、メモリ、stdout/stderr、argv、終了コードを既存手順で保存する。

~~~powershell
Set-Location -LiteralPath "$stage\build"
$base=@('--target=x86_64-pc-windows-msvc','-std=c++17','-O2','-DNDEBUG','-fms-runtime-lib=dll','-fno-fast-math','-ffp-contract=off','-DPP_A0_FAST_MMQ_PROTO=1')
$hip=@('-x','hip','--offload-arch=gfx1151','-DGGML_USE_HIP','-D__HIP_PLATFORM_AMD__','-fhip-fp32-correctly-rounded-divide-sqrt',"-I$inc",'-c',"$src\fast_mmq_proto.hip",'-o','fast_mmq_proto.obj')
$gg="$root\w68\build-h3n\ggml\src\Release"
$link=@('-DGGML_SHARED','-DPP_A0_WINDOWS_GPU',"-I$root\d53r9c\ggml-include","$src\fixture.cpp","$src\main.cpp","$src\report.cpp","$src\gpu.cpp",'fast_mmq_proto.obj',"$gg\ggml.lib","$gg\ggml-base.lib",'C:\Program Files (x86)\Windows Kits\10\Lib\10.0.26100.0\um\x64\bcrypt.lib',$hiplib,'-o','evox2-pp-a0.exe')
& $cc @base @hip
if ($LASTEXITCODE -ne 0) { throw 'HIP compile' }
& $cc @base @link
if ($LASTEXITCODE -ne 0) { throw 'worker link' }
~~~

診断専用時だけ両コマンドの前に $base += '-DPP_A0_MMQ_DIAG=1' を追加。通常版は無指定。HIP TU は非 RDC 単独 fat binary を想定。デバイス登録、__fdiv_rn、__shfl_xor、__builtin_amdgcn_perm、__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32、host/device のコンパイルとリンクは実機確認が必要。SDK の llvm-objdump 等で埋込 gfx1151、v_wmma_i32_16x16x16_iu8、wave32、LDS と spill を確認し記録。失敗時に別演算へ切替えない。

4. build の EXE に dumpbin /headers、/dependents、/imports を個別に実行。baseline の pp-build/exe-* と差分照合。追加直接依存は既存閉包内 amdhip64_7.dll のみ。HIP runtime の別版や追加 DLL は停止。pp-source/h3n-expected-runtime.tsv をタブ区切りで読み、元 d53r11c/runtime の relative_path ごとに bytes と SHA-256 を照合して新 runtime に同じ相対パスで複製。新 EXE のみ build から追加。再帰ファイル集合が TSV 261 件（DLL 11、data 250）と EXE の和集合であること、サイズ・hash 再一致、余分なファイルなしを確認。中間物、manifest、sidecar は runtime 外。外部5件 msvcp140、vcruntime140、vcruntime140_1、ucrtbase、libomp140.x86_64 は既存の承認済み絶対パス・版・hash を維持し配置変更しない。
5. 新規 PP-A0-BUILD-MANIFEST.json に上記 $pin を amdhip64.lib として格納し、全ソース・obj・EXE の path/bytes/sha256、元 SHA 群、SDK、引数、診断有無、runtime inventory、静的検査結果を保存。capsule.build_pins は exe、ggml.lib、ggml-base.lib、ggml.h、ggml-backend.h、ggml-alloc.h の6件のみ。exe path/bytes/sha256 と executable、argv、module_closure を新しい配置に拘束。静的工程で EXE を起動しない。
