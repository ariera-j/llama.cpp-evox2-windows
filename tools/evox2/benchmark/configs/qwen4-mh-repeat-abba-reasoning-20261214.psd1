@{
    SchemaVersion = 1
    Name = 'qwen4-mh-repeat-abba-reasoning-20261214'

    # 38 runs: B=4 ABBA, C=24 ROCm OFF, D=10 Vulkan ON.
    # D00 is the first full-size reasoning trial; run it attended first.
    # For a separate remaining batch select -OnlyJob 'b*','c*','d01*','d02*' (37 runs).
    # ROCm Fit=off + --no-host follows successful 20261213 ROCm summary runs.
    # Do not run unattended before representative ROCm and reasoning checks.
    # SafetyGate checks between runs only; not an in-run memory floor.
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
            Fit              = 'on'
            Mtp              = $false
            UmaLabel         = '96GB'
            ResourceMonitor  = $true
            ExtraArgs        = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05')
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
            Name = 'd00-reasoning-smoke-q4'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Reasoning = 'on'; GenerationTokens = 8192; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--reasoning-budget', '6144') }
            Cases = @(
                @{ Name = 'MH128K_S20261025_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A' } }
            )
            Variants = @(
                @{ Name = 'reasoning-on'; Environment = @{ EVOX2_ABBA_RUN = 'D00' } }
            )
        }
        @{
            Name = 'b1-abba-q6'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q6_K_XL')
            Parameters = @{ Batch = 1024; UBatch = 1024; FlashAttn = '1'; Fit = 'off'; Temperature = 0.2; GenerationTokens = 1024; ExtraArgs = @(); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = '128k'; Parameters = @{ Context = 131072; InputKey = '128k' } }
            )
            Variants = @(
                @{ Name = 'ramdetail'; Environment = @{ EVOX2_ABBA_RUN = 'B1' } }
            )
        }
        @{
            Name = 'b2-abba-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_Q8_0')
            Parameters = @{ Batch = 1024; UBatch = 1024; FlashAttn = '1'; Fit = 'off'; Temperature = 0.2; GenerationTokens = 1024; ExtraArgs = @(); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = '128k'; Parameters = @{ Context = 131072; InputKey = '128k' } }
            )
            Variants = @(
                @{ Name = 'ramdetail'; Environment = @{ EVOX2_ABBA_RUN = 'B2' } }
            )
        }
        @{
            Name = 'b3-abba-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_Q8_0')
            Parameters = @{ Batch = 1024; UBatch = 1024; FlashAttn = '1'; Fit = 'off'; Temperature = 0.2; GenerationTokens = 1024; ExtraArgs = @(); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = '128k'; Parameters = @{ Context = 131072; InputKey = '128k' } }
            )
            Variants = @(
                @{ Name = 'ramdetail'; Environment = @{ EVOX2_ABBA_RUN = 'B3' } }
            )
        }
        @{
            Name = 'b4-abba-q6'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q6_K_XL')
            Parameters = @{ Batch = 1024; UBatch = 1024; FlashAttn = '1'; Fit = 'off'; Temperature = 0.2; GenerationTokens = 1024; ExtraArgs = @(); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = '128k'; Parameters = @{ Context = 131072; InputKey = '128k' } }
            )
            Variants = @(
                @{ Name = 'ramdetail'; Environment = @{ EVOX2_ABBA_RUN = 'B4' } }
            )
        }
        @{
            Name = 'c-r1-mh128k-s20261025-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q6_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MH128K_S20261025_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C1' } }
            )
        }
        @{
            Name = 'c-r1-mh128k-s20261026-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q6_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MH128K_S20261026_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C1' } }
            )
        }
        @{
            Name = 'c-r1-mhh-20261112-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q6_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MHH_20261112_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C1' } }
            )
        }
        @{
            Name = 'c-r1-mhh-20261114-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q6_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MHH_20261114_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C1' } }
            )
        }
        @{
            Name = 'c-r2-mh128k-s20261025-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q6_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MH128K_S20261025_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C2' } }
            )
        }
        @{
            Name = 'c-r2-mh128k-s20261026-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q6_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MH128K_S20261026_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C2' } }
            )
        }
        @{
            Name = 'c-r2-mhh-20261112-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q6_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MHH_20261112_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C2' } }
            )
        }
        @{
            Name = 'c-r2-mhh-20261114-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Rocm')
            ModelKeys = @('TempQwen4_UD_Q6_K_XL', 'TempQwen4_Q8_0', 'TempQwen4_UD_Q4_K_XL')
            Parameters = @{ Fit = 'off'; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--no-host') }
            Cases = @(
                @{ Name = 'MHH_20261114_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A' } }
            )
            Variants = @(
                @{ Name = 'rocm-no-host'; Environment = @{ EVOX2_ABBA_RUN = 'C2' } }
            )
        }
        @{
            Name = 'd01-reasoning-q8-first'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_Q8_0')
            Parameters = @{ Reasoning = 'on'; GenerationTokens = 8192; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--reasoning-budget', '6144') }
            Cases = @(
                @{ Name = 'MH128K_S20261025_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A' } }
            )
            Variants = @(
                @{ Name = 'reasoning-on'; Environment = @{ EVOX2_ABBA_RUN = 'D01' } }
            )
        }
        @{
            Name = 'd02-mh128k-s20261026-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0')
            Parameters = @{ Reasoning = 'on'; GenerationTokens = 8192; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--reasoning-budget', '6144') }
            Cases = @(
                @{ Name = 'MH128K_S20261026_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A' } }
            )
            Variants = @(
                @{ Name = 'reasoning-on'; Environment = @{ EVOX2_ABBA_RUN = 'D02' } }
            )
        }
        @{
            Name = 'd02-mhh-20261112-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0')
            Parameters = @{ Reasoning = 'on'; GenerationTokens = 8192; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--reasoning-budget', '6144') }
            Cases = @(
                @{ Name = 'MHH_20261112_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A' } }
            )
            Variants = @(
                @{ Name = 'reasoning-on'; Environment = @{ EVOX2_ABBA_RUN = 'D02' } }
            )
        }
        @{
            Name = 'd02-mhh-20261114-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0')
            Parameters = @{ Reasoning = 'on'; GenerationTokens = 8192; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--reasoning-budget', '6144') }
            Cases = @(
                @{ Name = 'MHH_20261114_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A' } }
            )
            Variants = @(
                @{ Name = 'reasoning-on'; Environment = @{ EVOX2_ABBA_RUN = 'D02' } }
            )
        }
        @{
            Name = 'd02-mhh-20261114-b'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL', 'TempQwen4_Q8_0')
            Parameters = @{ Reasoning = 'on'; GenerationTokens = 8192; ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--reasoning-budget', '6144') }
            Cases = @(
                @{ Name = 'MHH_20261114_B'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_B' } }
            )
            Variants = @(
                @{ Name = 'reasoning-on'; Environment = @{ EVOX2_ABBA_RUN = 'D02' } }
            )
        }
    )
}
