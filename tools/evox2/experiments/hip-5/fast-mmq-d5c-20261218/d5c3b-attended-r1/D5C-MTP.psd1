@{
    SchemaVersion = 1
    Name = 'd5c1-w72-mtp'
    Settings = @{
        ContinueOnError = $false
        CooldownSeconds = 10
        SafetyGate = @{
            MinimumAvailableGiB = 16
            MaxGpuGrowthGiB = 4
            PMode = 'Performance'
        }
    }
    Defaults = @{
        CliParameters = @{
            Mtp = $true
            DraftModelKey = 'FastDraft'
            DraftMax = 2
            DraftPMin = 0.0
            Batch = 2048
            UBatch = 1024
            KvType = 'f16'
            Threads = 4
            GpuLayers = 999
            CpuMoe = 0
            FlashAttn = 'auto'
            Temperature = 0.0
            TopP = 0.8
            Reasoning = 'off'
            Fit = 'off'
            PromptCacheMiB = 0
            ResourceMonitor = $true
            ResourceIntervalSeconds = 2
            AdlxIntervalMs = 2000
            AdlxMonitorExe = 'C:\llama-build\automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe'
            RamDetail = $true
            CapturePhaseMarkers = $true
            ExtraArgs = @('-tb','4','--ctx-checkpoints','0','--load-mode','none','--no-host','-s','1234','-dev','ROCm0','-devd','ROCm0')
        }
        Environment = @{
            LLAMA_ARG_SPEC_TYPE = $null
            LLAMA_ARG_SPEC_DRAFT_MODEL = $null
            LLAMA_ARG_SPEC_DRAFT_HF_REPO = $null
            LLAMA_ARG_MODEL_DRAFT = $null
            GGML_CUDA_ENABLE_UNIFIED_MEMORY = $null
            LLAMA_MTP_DIAG = $null
            ROCBLAS_TENSILE_LIBPATH = 'C:\llama-build\automation\w72\build-r-d5b2\bin\Release\rocblas\library\gfx1151'
            HIPBLASLT_TENSILE_LIBPATH = 'C:\llama-build\automation\w72\build-r-d5b2\bin\Release\hipblaslt\library'
            GGML_HIP_FAST_PP_MMQ_LOG = '0'
        }
    }
    Jobs = @(
        @{
            Name = 'diagnostic'
            Tool = 'cli'
            BuildKeys = @('W72')
            ModelKeys = @('FastPle16')
            Parameters = @{
                Context = 8192
                InputKey = 'short'
                GenerationTokens = 96
            }
            Environment = @{ GGML_HIP_FAST_PP_MMQ_LOG = '1' }
            Variants = @(
                @{ Name = 'off'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '0' } }
                @{ Name = 'on';  Environment = @{ GGML_HIP_FAST_PP_MMQ = '1' } }
            )
        }
        @{
            Name = 'performance'
            Tool = 'cli'
            BuildKeys = @('W72')
            ModelKeys = @('FastPle16')
            Parameters = @{
                Context = 65536
                InputKey = '64k'
                GenerationTokens = 512
            }
            Variants = @(
                @{ Name = 'off'; Environment = @{ GGML_HIP_FAST_PP_MMQ = '0' } }
                @{ Name = 'on';  Environment = @{ GGML_HIP_FAST_PP_MMQ = '1' } }
            )
        }
    )
}
