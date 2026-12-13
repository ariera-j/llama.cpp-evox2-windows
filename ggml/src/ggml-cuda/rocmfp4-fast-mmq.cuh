#pragma once
#if defined(GGML_USE_HIP) && defined(_WIN32)
struct ggml_backend_cuda_context;
struct ggml_tensor;
bool ggml_hip_rocmfp4_fast_pp_try_mmq(ggml_backend_cuda_context & ctx, ggml_tensor * dst,
                                      bool (*supported)(const ggml_tensor *, int, bool), bool (*unified)());
#endif
