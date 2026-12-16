@{
    SchemaVersion = 1
    Name = 'qwen4-q4-speculative-sweep-32k-20261216'
    # 16 single-run exploratory conditions. First five are attended.
    # Run one job at a time until full-prompt generation is validated.
    # SafetyGate is between-run only; no in-run memory-floor stop.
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
            Context = 32768
            InputKey = '32k'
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
            DraftPMin = 0.0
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
            Name = 'off'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'none'; DraftMax = 2 }
        }
        @{
            Name = 'embedded-2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 2 }
        }
        @{
            Name = 'external-bf16-2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 2; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-BF16.gguf' }
        }
        @{
            Name = 'external-q8-2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 2; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-Q8_0.gguf' }
        }
        @{
            Name = 'dflash2-4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-dflash2'; DraftMax = 4; DraftModel = 'C:\llama\models\qwen4\MTP\dflash-Qwen4-35B-A3B-Q8_0.gguf' }
        }
        @{
            Name = 'embedded-1'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 1 }
        }
        @{
            Name = 'embedded-3'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 3 }
        }
        @{
            Name = 'embedded-4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 4 }
        }
        @{
            Name = 'external-bf16-1'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 1; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-BF16.gguf' }
        }
        @{
            Name = 'external-bf16-3'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 3; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-BF16.gguf' }
        }
        @{
            Name = 'external-bf16-4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 4; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-BF16.gguf' }
        }
        @{
            Name = 'external-q8-1'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 1; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-Q8_0.gguf' }
        }
        @{
            Name = 'external-q8-3'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 3; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-Q8_0.gguf' }
        }
        @{
            Name = 'external-q8-4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 4; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-Q8_0.gguf' }
        }
        @{
            Name = 'dflash2-2'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-dflash2'; DraftMax = 2; DraftModel = 'C:\llama\models\qwen4\MTP\dflash-Qwen4-35B-A3B-Q8_0.gguf' }
        }
        @{
            Name = 'dflash2-8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-dflash2'; DraftMax = 8; DraftModel = 'C:\llama\models\qwen4\MTP\dflash-Qwen4-35B-A3B-Q8_0.gguf' }
        }
    )
}
