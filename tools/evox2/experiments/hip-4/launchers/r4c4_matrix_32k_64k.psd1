@{
    SchemaVersion = 1
    Name = 'qwen38-rocmfp4-fast-ple16-32k-64k-direct-dot'

    Settings = @{
        CooldownSeconds = 10
        ContinueOnError = $false
        SafetyGate = @{
            MinimumAvailableGiB = 16
            PMode               = 'Performance'
            MaxCommitGrowthGiB  = 4
            MaxGpuGrowthGiB     = 4
        }
    }

    Defaults = @{
        CliParameters = @{
            KvType                  = 'f16'
            UBatch                  = 1024
            Batch                   = 2048
            Threads                 = 4
            GpuLayers               = 999
            CpuMoe                  = 0
            FlashAttn               = 'auto'
            Verbosity               = 4
            GenerationTokens        = 1024
            PromptCacheMiB          = 0
            Temperature             = 0.2
            TopP                    = 0.8
            Reasoning               = 'off'
            Fit                     = 'off'
            ResourceMonitor         = $true
            ResourceIntervalSeconds = 2
            AdlxMonitorExe          = 'C:\llama-build\automation\hip-i3c3-b3\standard\evox2-adlx-gpu-monitor.exe'
            AdlxIntervalMs          = 2000
            AdlxGpuIndex            = 0
            RamDetail               = $true
            RamDetailIntervalMs     = 250
            RamDetailPreSeconds     = 3
            RamDetailPostSeconds    = 6
            RamDetailTimeoutSeconds = 3600
            CapturePhaseMarkers     = $true

            ExtraArgs = @(
                '-tb'
                '4'
                '--ctx-checkpoints'
                '0'
                '--load-mode'
                'none'
                '--no-host'
                '-s'
                '42'
                '-dev'
                'ROCm0'
            )
        }
    }

    Jobs = @(
        @{
            Name = 'rocmfp4-fast-ple16-32k-64k-direct-dot'
            Tool = 'cli'

            BuildKeys = @(
                'R4C4DirectDotROCm'
            )

            ModelKeys = @(
                'AgentionRocmFp4FastPle16'
            )

            Cases = @(
                @{
                    Name = '32k-off'
                    Parameters = @{
                        Context  = 32768
                        InputKey = '32k'
                    }
                }
                @{
                    Name = '32k-on'
                    Environment = @{
                        GGML_HIP_FAST_TG_DIRECT_DOT = '1'
                    }
                    Parameters = @{
                        Context  = 32768
                        InputKey = '32k'
                    }
                }
                @{
                    Name = '64k-on'
                    Environment = @{
                        GGML_HIP_FAST_TG_DIRECT_DOT = '1'
                    }
                    Parameters = @{
                        Context  = 65536
                        InputKey = '64k'
                    }
                }
                @{
                    Name = '64k-off'
                    Parameters = @{
                        Context  = 65536
                        InputKey = '64k'
                    }
                }
            )

            Variants = @(
                @{
                    Name = 'fast-ple16-direct-dot'
                    Parameters = @{}
                }
            )
        }
    )
}
