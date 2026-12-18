@{
    SchemaVersion = 1
    UmaLabel = 'UMA96GB'
    LogRoot = 'C:\llama-build\_logs\codex\d5c3b-20261218'
    Builds = @{
        W72 = @{
            BinDir = 'C:\llama-build\automation\w72\build-r-d5b2\bin\Release'
            ExpectedBackend = 'ROCm'
        }
    }
    Models = @{
        FastPle16 = @{
            Path = 'C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf'
            Alias = 'qwen38-fast-v2-ple16'
        }
        FastDraft = @{
            Path = 'C:\llama-build\automation\d5c3b-derived-mtp-20261218\Qwen3.8-Flash-Next-MTP-ROCmFP4-FAST-upstream-qsa4.gguf'
            Alias = 'qwen38-fast-external-mtp'
        }
    }
    Inputs = @{
        '64k' = 'C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d7-b1.txt'
        'short' = 'C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-b1only.txt'
    }
}
