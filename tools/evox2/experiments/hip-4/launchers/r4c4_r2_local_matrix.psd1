@{
    SchemaVersion = 1
    UmaLabel = 'UMA96GB'
    LogRoot = 'C:\llama-build\_logs\codex\hip4c4-r2-64k-off'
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
        '32k' = 'C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d3-b1.txt'
        '64k' = 'C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d7-b1.txt'
    }
}
