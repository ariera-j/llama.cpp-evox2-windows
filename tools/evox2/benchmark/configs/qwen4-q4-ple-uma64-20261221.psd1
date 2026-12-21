@{
    SchemaVersion = 1
    Name = 'qwen4-q4-ple-uma64-20261221'
    # Smoke first; inspect actual table type before long runs.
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
            SpecType = 'none'
            DraftMax = 2
            DraftPMin = 0.0
            UmaLabel = '64GB'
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
            LLAMA_ARG_SHARD                  = $null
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
            Name = 'smoke-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 8192; AllocationOnly = $true; GenerationTokens = 32; ExtraArgs = @() }
        }
        @{
            Name = '32k-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 32768; InputKey = '32k'; ExtraArgs = @() }
        }
        @{
            Name = '64k-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 65536; InputKey = '64k'; ExtraArgs = @() }
        }
        @{
            Name = '128k-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = '128k'; ExtraArgs = @() }
        }
        @{
            Name = '256k-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 262144; InputKey = '256k'; ExtraArgs = @() }
        }
        @{
            Name = 'smoke-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 8192; AllocationOnly = $true; GenerationTokens = 32; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = '32k-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 32768; InputKey = '32k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = '64k-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 65536; InputKey = '64k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = '128k-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = '128k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = '256k-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 262144; InputKey = '256k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'smoke-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 8192; AllocationOnly = $true; GenerationTokens = 32; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = '32k-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 32768; InputKey = '32k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = '64k-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 65536; InputKey = '64k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = '128k-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = '128k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = '256k-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 262144; InputKey = '256k'; ExtraArgs = @('--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
    )
}
