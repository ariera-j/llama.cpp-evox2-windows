# Windows Vulkan build

For b12651-series Vulkan builds with VS2026 Clang 22.1.3 under the VS2022 x64 host environment, follow the [standard Codex runbook](automation/RUNBOOK.md#b12651-の再現コマンド). The procedures below record earlier source and toolchain combinations.

The approved short worktree procedure was validated with CPU variants OFF, LLVM OpenMP 22.1.8, and Vulkan SDK 1.4.357.0. See the [Release and runtime verification record](automation/BUILD-VALIDATION-20261126.md).

> **2026-10-29 r6 verified CMake provenance / corrected post-tag tooling:** The b11908 Vulkan manifest from the G8-6 verification archive, its ROCm counterpart, and the independently saved Vulkan manifest all record the **VS2022 Build Tools CMake `3.31.6-msvc6`**, not `4.3.1`. Thus `tools/evox2/build/Build-Vulkan.ps1` now defaults to **`-ExpectedCMakeVersion '3.31.6-msvc6'`**. It recognizes Microsoft CMake suffixes and stops before configure/build for mismatches. Pass `-CMakeExe` only when selecting a different installed executable intentionally. `-PreflightOnly` checks the version, SDK and LLVM without building. Vulkan SDK `C:\VulkanSDK\1.4.357.0` and LLVM `C:\Program Files\LLVM\bin` are auto-selected if present and not overridden. [Current wrapper guide](../../tools/evox2/build/README.md). This is a tooling-only change; the validated b11908 binaries and published tag are untouched.


## Scope

This procedure builds the clean current-refresh Vulkan baseline on the Evo-X2.

Baseline source:

```text
pinned upstream: de7fa0a3c6a2e1b4cd9f22eb8d6bf5b12dbdb63b
branch: r5/upstream-refresh-20261009
```

The procedure below is carried as a **historical r5 reference** from the previously used r4 tooling and r3 toolchain (r5 Windows build/runtime validation was pending at that 2026-10-09 snapshot; see [R5-REFRESH-2026-10-09.md](R5-REFRESH-2026-10-09.md)). For current `b12651` builds, use [automation/RUNBOOK.md](automation/RUNBOOK.md#b12651-の再現コマンド).

## Previously tested toolchain (r3)

```text
Windows 11
Visual Studio Build Tools environment / Windows SDK
LLVM/Clang 20.1.8
Vulkan SDK 1.4.357.0
CMake 4.3.1
Ninja 1.13.2
7-Zip (required by `GGML_OPENMP_FETCH=ON`)
```

The build uses the repository's Windows LLVM toolchain file.

## Environment

Open an x64 Visual Studio Native Tools shell and then PowerShell.

Example:

```powershell
$env:VULKAN_SDK = 'C:\VulkanSDK\1.4.357.0'
$LlvmBin = 'C:\Program Files\LLVM\bin'
$SevenZipBin = 'C:\Program Files\7-Zip'

$env:PATH = "$LlvmBin;$SevenZipBin;$env:VULKAN_SDK\Bin;$env:PATH"

where.exe clang
where.exe cmake
where.exe ninja
where.exe 7z
clang --version
```

The exact installation paths can differ.

An explicitly selected LLVM directory should contain both `clang.exe` and
`clang++.exe`. Verify the path rather than allowing another Clang installation
already on `PATH` to be selected accidentally.

`GGML_OPENMP_FETCH=ON` uses 7-Zip while fetching/configuring OpenMP. If 7-Zip is
not already on `PATH`, add its installation directory before running CMake.

## Build wrapper (recommended)

From the current-refresh repository root in the prepared Native Tools PowerShell shell:

```powershell
.\tools\evox2\build\Build-Vulkan.ps1 `
  -BuildDir .\build-vulkan-clean `
  -VulkanSdk C:\VulkanSDK\1.4.357.0 `
  -LlvmBin 'C:\Program Files\LLVM\bin' `
  -Parallel 4
```

Pass `-BuildDir .\build-vulkan-clean` explicitly; the imported wrapper's default remains `build-vulkan-r4`. Use a new directory for the first refresh build. The wrapper records build provenance and runs identity/device
smoke checks; it does not run model-load or backend-ops validation.

## Configure (manual alternative)

From the repository root:

```powershell
cmake -S . -B .\build-vulkan-clean -G "Ninja Multi-Config" `
  "-DCMAKE_TOOLCHAIN_FILE=$PWD\cmake\x64-windows-llvm.cmake" `
  -DGGML_VULKAN=ON `
  -DGGML_NATIVE=OFF `
  -DGGML_BACKEND_DL=ON `
  -DGGML_CPU_ALL_VARIANTS=ON `
  -DGGML_OPENMP=ON `
  -DGGML_OPENMP_FETCH=ON `
  -DLLAMA_BUILD_BORINGSSL=ON `
  -DLLAMA_BUILD_EXAMPLES=OFF `
  -DLLAMA_BUILD_TESTS=ON `
  -DLLAMA_BUILD_TOOLS=ON `
  -DLLAMA_BUILD_SERVER=ON `
  -DLLAMA_BUILD_UI=OFF `
  -DGGML_RPC=ON
```

> **b12651 note:** The `cmake` command above is preserved as the historical r5/r3 configuration (`-DGGML_CPU_ALL_VARIANTS=ON`, without `-DLLAMA_USE_PREBUILT_UI=OFF`). Current `b12651` Vulkan builds use `-DGGML_CPU_ALL_VARIANTS=OFF` (to avoid ~7.5h Sapphire Rapids AMX compile), both `-DLLAMA_BUILD_UI=OFF` and `-DLLAMA_USE_PREBUILT_UI=OFF`, and VS2026 Clang `22.1.3` via [the standard Codex runbook](automation/RUNBOOK.md#b12651-の再現コマンド) ([BUILD-INTEGRATION.md](automation/BUILD-INTEGRATION.md), [BUILD-VALIDATION-20261126.md](automation/BUILD-VALIDATION-20261126.md)).

If dependency caches are used, keep them outside the source tree or in explicitly ignored build/cache directories.

## Build

```powershell
cmake --build .\build-vulkan-clean `
  --config Release `
  --parallel 4 `
  --target llama-cli llama-server llama-bench test-backend-ops
```

Expected binary directory:

```text
build-vulkan-clean\bin\Release
```

## Smoke checks

```powershell
$Bin = Join-Path $PWD 'build-vulkan-clean\bin\Release'

& "$Bin\llama-cli.exe" --version
& "$Bin\llama-cli.exe" --list-devices
```

Confirm that the Radeon 8060S appears as the Vulkan device and that the build identity matches the intended source.

## Backend and model-load checks

> **Safety policy (prohibited automatic/broad backend-op sweeps):** Under [AGENT-RULES.md](automation/AGENT-RULES.md) and [KNOWN-ISSUES.md](automation/KNOWN-ISSUES.md), automatic `test-backend-ops.exe` execution, `-RunBackendTest`, and broad `FLASH_ATTN_EXT` sweeps are **prohibited** on Windows/gfx1151. Do not run unfiltered `test-backend-ops.exe` commands; bounded, operator-only numerical GPU tests require explicit prior approval and strict op/type/shape filters.

```powershell
.\tools\evox2\benchmark\Measure-LlamaCli.ps1 `
  -BuildKey CleanVulkan -ModelKey UnslothOriginal `
  -Context 65536 -FlashAttn auto -AllocationOnly -ResourceMonitor
```

Use the actual Vulkan device name from `--list-devices` if it differs. Configure
`local.psd1` first. AllocationOnly uses a short prompt and 32 generated tokens;
it verifies allocation and real execution rather than long-context throughput.

## Baseline measurement

Use the workload defined in [BENCHMARKING.md](BENCHMARKING.md) and compare against [BASELINE.md](BASELINE.md).

*(Historical 2026-10-09 r5 snapshot)*: r5 clean-refresh results were pending at that time (see [BASELINE.md](BASELINE.md) for current `b12651` and `r6` records). The historical clean r3 b11247 Vulkan baseline is:

```text
PP: 265.10 tok/s
TG: 16.75 tok/s
```

## Notes

- Use a separate build directory for ROCm.
- Do not mix r2 QSA build flags or source changes into this baseline.
- Keep runtime DLLs beside the generated executables when required by the build.
- Treat any compiler, SDK, driver, or source revision change as a new measurement condition.
