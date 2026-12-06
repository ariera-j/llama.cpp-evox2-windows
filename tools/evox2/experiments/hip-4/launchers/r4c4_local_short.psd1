@{
    SchemaVersion = 1
    UmaLabel = 'UMA96GB'
    LogRoot = 'C:\llama-build\_logs\codex\hip4c4-short'
    Builds = @{
        R4C4DirectDotROCm = @{
            BinDir = 'C:\llama-build\automation\r4c4\run'
            ExpectedBackend = 'ROCm'
        }
    }
    Models = @{
        AgentionRocmFp4FastPle16 = @{
            Path = 'C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf'
            Alias = 'agention-rocmfp4-fast-v2-ple16'
        }
    }
    Inputs = @{
        'short' = 'C:\llama-build\_logs\codex\hip4c4-stage\b12ec_prompt.txt'
    }
}
