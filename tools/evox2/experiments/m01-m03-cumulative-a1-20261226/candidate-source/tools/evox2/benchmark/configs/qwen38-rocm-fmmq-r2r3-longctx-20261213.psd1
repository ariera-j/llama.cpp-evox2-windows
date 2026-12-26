@{
    SchemaVersion = 1
    Name = 'qwen38-rocm-fmmq-r2r3-longctx-20261213'

    # 46 runs total (Qwen3.8 ROCmFP4 on w71/build-r-fmmq1):
    #   1) R2: 10 MH128K/MHH inputs x 2 FMMQ patterns (1 -> 0) = 20 runs
    #   2) R3: 10 MH128K/MHH inputs x 2 FMMQ patterns (0 -> 1) = 20 runs
    #   3) Longctx: 64k / 128k / 256k x 2 FMMQ patterns (0 -> 1) = 6 runs
    # Uses existing temporary overlay -LocalConfig:
    #   $env:TEMP\evox2-local-qwen4-qwen38-fmmq-20261213.psd1
    Settings = @{
        CooldownSeconds = 45
        ContinueOnError = $true
    }

    Defaults = @{
        CliParameters = @{
            KvType           = 'f16'
            UBatch           = 512
            Batch            = 2048
            Threads          = 4
            GpuLayers        = 999
            CpuMoe           = 0
            FlashAttn        = 'auto'
            Verbosity        = 4
            GenerationTokens = 512
            PromptCacheMiB   = 0
            Temperature      = 0.0
            TopP             = 0.8
            Reasoning        = 'off'
            Fit              = 'off'
            Mtp              = $false
            UmaLabel         = '96GB'
            ResourceMonitor  = $true
            ExtraArgs        = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host', '--load-mode', 'none', '-dev', 'ROCm0')
        }
        Environment = @{
            ROCBLAS_TENSILE_LIBPATH         = 'C:\llama-build\automation\w71\build-r-fmmq1\bin\Release\rocblas\library\gfx1151'
            HIPBLASLT_TENSILE_LIBPATH       = 'C:\llama-build\automation\w71\build-r-fmmq1\bin\Release\hipblaslt\library'
            GGML_HIP_FAST_PP_MMQ_LOG        = '0'
            GGML_HIP_FAST_PP_MMQ            = $null
            GGML_CUDA_ENABLE_UNIFIED_MEMORY = $null
            EVOX2_ABBA_RUN                  = $null
        }
    }

    Jobs = @(
        # --- Round R2 (20 runs: FMMQ 1 -> 0) ---
        @{
            Name      = 'r2-mh128k-mhh-rocm'
            Tool      = 'cli'
            BuildKeys = @('TempW71RocmFmmq1')
            ModelKeys = @('TempQwen38_ROCmFP4_FAST_v2_PLE16')
            Cases     = @(
                @{ Name = 'MH128K_S20261025_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A' } }
                @{ Name = 'MH128K_S20261025_B'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_B' } }
                @{ Name = 'MH128K_S20261026_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A' } }
                @{ Name = 'MH128K_S20261026_B'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_B' } }
                @{ Name = 'MHH_20261110_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261110_A' } }
                @{ Name = 'MHH_20261112_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A' } }
                @{ Name = 'MHH_20261113_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_A' } }
                @{ Name = 'MHH_20261113_B';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_B' } }
                @{ Name = 'MHH_20261114_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A' } }
                @{ Name = 'MHH_20261114_B';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_B' } }
            )
            Variants  = @(
                @{ Name = 'fmmq-1'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '1'; EVOX2_ABBA_RUN = 'R2' } }
                @{ Name = 'fmmq-0'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '0'; EVOX2_ABBA_RUN = 'R2' } }
            )
        }

        # --- Round R3 (20 runs: FMMQ 0 -> 1) ---
        @{
            Name      = 'r3-mh128k-mhh-rocm'
            Tool      = 'cli'
            BuildKeys = @('TempW71RocmFmmq1')
            ModelKeys = @('TempQwen38_ROCmFP4_FAST_v2_PLE16')
            Cases     = @(
                @{ Name = 'MH128K_S20261025_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A' } }
                @{ Name = 'MH128K_S20261025_B'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_B' } }
                @{ Name = 'MH128K_S20261026_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A' } }
                @{ Name = 'MH128K_S20261026_B'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_B' } }
                @{ Name = 'MHH_20261110_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261110_A' } }
                @{ Name = 'MHH_20261112_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A' } }
                @{ Name = 'MHH_20261113_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_A' } }
                @{ Name = 'MHH_20261113_B';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_B' } }
                @{ Name = 'MHH_20261114_A';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A' } }
                @{ Name = 'MHH_20261114_B';     Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_B' } }
            )
            Variants  = @(
                @{ Name = 'fmmq-0'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '0'; EVOX2_ABBA_RUN = 'R3' } }
                @{ Name = 'fmmq-1'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '1'; EVOX2_ABBA_RUN = 'R3' } }
            )
        }

        # --- Additional Long-Context (6 runs: 64k / 128k / 256k x FMMQ 0 -> 1) ---
        @{
            Name       = 'longctx-rocm'
            Tool       = 'cli'
            BuildKeys  = @('TempW71RocmFmmq1')
            ModelKeys  = @('TempQwen38_ROCmFP4_FAST_v2_PLE16')
            Parameters = @{
                UBatch           = 1024
                GenerationTokens = 1024
                Fit              = 'off'
                ExtraArgs        = @('-tb', '4', '--ctx-checkpoints', '0t', '--seed', '1234', '--no-host', '--load-mode', 'none', '-dev', 'ROCm0')
            }
            Cases      = @(
                @{ Name = '64k';  Parameters = @{ Context = 65536;  InputKey = '64k' } }
                @{ Name = '128k'; Parameters = @{ Context = 131072; InputKey = '128k' } }
                @{ Name = '256k'; Parameters = @{ Context = 262144; InputKey = '256k' } }
            )
            Variants   = @(
                @{ Name = 'fmmq-0'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '0'; EVOX2_ABBA_RUN = 'LONGCTX' } }
                @{ Name = 'fmmq-1'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '1'; EVOX2_ABBA_RUN = 'LONGCTX' } }
            )
        }
    )
}
