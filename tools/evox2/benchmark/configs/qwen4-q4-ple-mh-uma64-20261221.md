# Qwen4 PLE MH comparison — UMA64 (2026-12-21)

30 runs: ten historical MH inputs, each with Q4 body and IQ4_NL / Q8_0 / BF16 PLE. Vulkan b13171, historical MH sampling and batch settings, fit on. Rotate PLE order per input. No model modifications. RAM detail 250 ms. SafetyGate only between runs, not an in-run stop.

Use the existing local overlay containing all ten MH keys (20261214). PlanOnly first; select check-* for three attended full-context runs. Verify effective PLE, full offload, no truncation, RAM headroom and recovery before selecting run-* (27). Stop if RAM approaches 4 GiB. No concurrent heavy workloads. Score exact answers, main Q01–12 separately from local Q13–14; compare paired errors and historical UMA96 controls. Single run per cell, not a repeatability study. PowerShell execution not validated on authoring host.
