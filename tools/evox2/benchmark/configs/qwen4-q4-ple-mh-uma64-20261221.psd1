@{
    SchemaVersion = 1
    Name = 'qwen4-q4-ple-mh-uma64-20261221'
    # First three jobs: attended full-context validation, then remaining 27.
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
            UBatch = 512
            Batch = 2048
            Threads = 4
            GpuLayers = 999
            CpuMoe = 0
            FlashAttn = 'auto'
            Verbosity = 4
            GenerationTokens = 512
            PromptCacheMiB = 0
            Temperature = 0.0
            TopP = 0.8
            Reasoning = 'off'
            Fit = 'on'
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
            Name = 'check-mh128k-s20261025-a-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'check-mh128k-s20261025-a-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'check-mh128k-s20261025-a-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mh128k-s20261025-b-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mh128k-s20261025-b-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mh128k-s20261025-b-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mh128k-s20261026-a-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mh128k-s20261026-a-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mh128k-s20261026-a-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mh128k-s20261026-b-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mh128k-s20261026-b-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mh128k-s20261026-b-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mhh-20261110-a-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261110_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mhh-20261110-a-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261110_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mhh-20261110-a-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261110_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mhh-20261112-a-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mhh-20261112-a-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mhh-20261112-a-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mhh-20261113-a-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mhh-20261113-a-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mhh-20261113-a-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mhh-20261113-b-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mhh-20261113-b-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mhh-20261113-b-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mhh-20261114-a-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
        @{
            Name = 'run-mhh-20261114-a-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mhh-20261114-a-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mhh-20261114-b-iq4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05') }
        }
        @{
            Name = 'run-mhh-20261114-b-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\Q8_0\Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf') }
        }
        @{
            Name = 'run-mhh-20261114-b-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_B'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--ple', 'C:\llama\models\qwen4\engram\Qwen4-35B-A3B-engram-BF16.gguf_file') }
        }
    )
}
