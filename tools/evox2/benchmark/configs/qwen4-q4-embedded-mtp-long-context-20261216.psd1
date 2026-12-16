@{
    SchemaVersion = 1
    Name = 'qwen4-q4-embedded-mtp-long-context-20261216'
    # Six Vulkan embedded-MTP runs; existing OFF results are historical controls.
    # One attended job at a time, inspect recovery before proceeding.
    # SafetyGate checks between runs only. No automatic in-run RAM floor stop.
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
            SpecType = 'draft-mtp'
            DraftMax = 2
            DraftPMin = 0.0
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
            LLAMA_ARG_SPEC_TYPE              = $null
            LLAMA_ARG_SPEC_DRAFT_MODEL       = $null
            LLAMA_ARG_SPEC_DRAFT_HF_REPO     = $null
            LLAMA_ARG_MODEL_DRAFT            = $null
            LLAMA_MTP_DRAFT_PREFILL_KV_CROP  = $null
            LLAMA_MTP_EH_PROJ_FLATTEN        = $null
        }
    }
    Jobs = @(
        @{
            Name = 'vk-64k-mtp2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 65536; InputKey = '64k'; DraftMax = 2 }
        }
        @{
            Name = 'vk-128k-mtp2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = '128k'; DraftMax = 2 }
        }
        @{
            Name = 'vk-128k-mtp3'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = '128k'; DraftMax = 3 }
        }
        @{
            Name = 'vk-256k-mtp2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 262144; InputKey = '256k'; DraftMax = 2 }
        }
        @{
            Name = 'vk-512k-mtp2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 524288; InputKey = '512k'; DraftMax = 2 }
        }
        @{
            Name = 'vk-1m-mtp2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 1048576; InputKey = '1m'; DraftMax = 2 }
        }
    )
}
