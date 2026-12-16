@{
    SchemaVersion = 1
    Name = 'qwen4-speculative-smoke-20261216'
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
            AllocationOnly = $true
            Context = 8192
            KvType = 'f16'
            Batch = 1024
            UBatch = 1024
            Threads = 4
            GpuLayers = 999
            CpuMoe = 0
            FlashAttn = '1'
            Fit = 'off'
            Reasoning = 'off'
            UmaLabel = '96GB'
            ResourceMonitor = $true
            RamDetail = $true
            RamDetailIntervalMs = 250
            DraftMax = 2
            DraftPMin = 0.0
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
            Name = 'embedded'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 2 }
        }
        @{
            Name = 'external-bf16'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 2; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-BF16.gguf' }
        }
        @{
            Name = 'external-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-mtp'; DraftMax = 2; DraftModel = 'C:\llama\models\qwen4\MTP\mtp-Qwen4-35B-A3B-Q8_0.gguf' }
        }
        @{
            Name = 'dflash2-q8'
            Tool = 'cli'
            BuildKeys = @('TempB13171Vulkan')
            ModelKeys = @('TempQwen4_UD_Q4_K_XL')
            Parameters = @{ SpecType = 'draft-dflash2'; DraftMax = 4; DraftModel = 'C:\llama\models\qwen4\MTP\dflash-Qwen4-35B-A3B-Q8_0.gguf' }
        }
    )
}
