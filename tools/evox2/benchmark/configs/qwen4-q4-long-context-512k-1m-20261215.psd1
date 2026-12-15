@{
    SchemaVersion = 1
    Name = 'qwen4-q4-long-context-512k-1m-20261215'

    # Four target runs, one attended run at a time.
    # Complete and inspect Vulkan 512K before Vulkan 1M.
    # ROCm is a separate follow-up, --no-host matches the successful baseline.
    # SafetyGate is between-run only; no in-run automatic RAM stop.
    Settings = @{
        CooldownSeconds = 45
        ContinueOnError = $false
        SafetyGate = @{
            MinimumAvailableGiB = 20
            MaxCommitGrowthGiB = 4
            MaxGpuGrowthGiB = 2
            PMode = 'Performance'
        }
    }
    Defaults = @{
        CliParameters = @{
            KvType = 'f16'
            UBatch = 1024
            Batch = 1024
            Threads = 4
            GpuLayers = 999
            CpuMoe = 0
            FlashAttn = '1'
            Verbosity = 4
            GenerationTokens = 1024
            PromptCacheMiB = 0
            Temperature = 0.2
            TopP = 0.8
            Reasoning = 'off'
            Fit = 'off'
            Mtp = $false
            UmaLabel = '96GB'
            ResourceMonitor = $true
            ResourceIntervalSeconds = 2
            AdlxIntervalMs = 2000
            RamDetail = $true
            RamDetailIntervalMs = 250
            RamDetailTimeoutSeconds = 14400
            ExtraArgs = @()
        }
        Environment = @{
            ROCBLAS_TENSILE_LIBPATH         = $null
            HIPBLASLT_TENSILE_LIBPATH       = $null
            GGML_HIP_FAST_PP_MMQ_LOG        = $null
            GGML_HIP_FAST_PP_MMQ            = $null
            GGML_CUDA_ENABLE_UNIFIED_MEMORY = $null
            EVOX2_ABBA_RUN                  = $null
            GGML_CUDA_NO_PINNED              = $null
            LLAMA_ARG_THINK_BUDGET           = $null
            LLAMA_ARG_REASONING              = $null
            LLAMA_ARG_REASONING_EFFORT       = $null
            LLAMA_ARG_LOAD_MODE              = $null
            LLAMA_ARG_LAZY_MODE              = $null
        }
    }
    Jobs = @(
        @{
            Name = 'vk-512k'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Cases = @(
                @{ Name = '512k'; Parameters = @{ Context = 524288; InputKey = '512k' } }
            )
        }
        @{
            Name = 'vk-1m'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Cases = @(
                @{ Name = '1m'; Parameters = @{ Context = 1048576; InputKey = '1m' } }
            )
        }
        @{
            Name = 'rocm-512k'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ ExtraArgs = @('--no-host') }
            Cases = @(
                @{ Name = '512k'; Parameters = @{ Context = 524288; InputKey = '512k' } }
            )
        }
        @{
            Name = 'rocm-1m'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ ExtraArgs = @('--no-host') }
            Cases = @(
                @{ Name = '1m'; Parameters = @{ Context = 1048576; InputKey = '1m' } }
            )
        }
    )
}
