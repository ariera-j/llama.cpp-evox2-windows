@{
    SchemaVersion = 1
    Name = 'qwen38-iq3-original-mh-supervised-20261214'

    # 10 runs, ATTENDED ONLY. Never run as an overnight batch.
    # Old IQ3 / UMA96GB / load_mode=none is prohibited for unattended reruns.
    # mmap + lazy is a candidate, not validated on this exact combination.
    # Select exactly one job with -OnlyJob and -MaxRuns 1; stop if RAM approaches 4 GiB.
    # Confirm effective load mode/lazy state and full offload before continuing.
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
            Name = 'a01-mh128k-s20261025-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MH128K_S20261025_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_A' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a02-mh128k-s20261025-b'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MH128K_S20261025_B'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261025_B' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a03-mh128k-s20261026-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MH128K_S20261026_A'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_A' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a04-mh128k-s20261026-b'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MH128K_S20261026_B'; Parameters = @{ Context = 131072; InputKey = 'MH128K_S20261026_B' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a05-mhh-20261110-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MHH_20261110_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261110_A' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a06-mhh-20261112-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MHH_20261112_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261112_A' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a07-mhh-20261113-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MHH_20261113_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_A' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a08-mhh-20261113-b'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MHH_20261113_B'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261113_B' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a09-mhh-20261114-a'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MHH_20261114_A'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_A' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
        @{
            Name = 'a10-mhh-20261114-b'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen38_UnslothOriginal')
            Parameters = @{ ExtraArgs = @('-tb', '4', '--ctx-checkpoints', '0', '--seed', '1234', '--top-k', '20', '--min-p', '0.05', '--load-mode', 'mmap', '--lazy-mode', 'on'); RamDetail = $true; RamDetailIntervalMs = 250 }
            Cases = @(
                @{ Name = 'MHH_20261114_B'; Parameters = @{ Context = 131072; InputKey = 'MHH_20261114_B' } }
            )
            Variants = @(
                @{ Name = 'iq3-mmap-lazy'; Environment = @{ EVOX2_ABBA_RUN = 'A' } }
            )
        }
    )
}
