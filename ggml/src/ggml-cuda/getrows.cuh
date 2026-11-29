#include "common.cuh"

#define CUDA_GET_ROWS_BLOCK_SIZE 256
#define CUDA_GET_ROWS_BACK_BLOCK_SIZE 256

#if defined(GGML_USE_HIP) && defined(_WIN32)
inline bool ggml_hip_fp3_get_rows_width(int64_t width) {
    // The generic kernel's second pass starts at column 256 and can overlap its first pass.
    return width == 32 || width == 160;
}

bool ggml_hip_fp3_get_rows_supported(const ggml_tensor * dst, int device, bool executing);

#ifdef GGML_HIP_ROCMFP4_TEST
extern thread_local int fp3_test_get_rows_calls;
extern thread_local int fp3_test_get_rows_launches;
#endif
#endif

void get_rows_cuda(
        const void * src0_d, ggml_type src0_type, const int32_t * src1_d, void * dst_d, ggml_type dst_type,
        int64_t ne00, size_t nb01, size_t nb02, size_t nb03,
        int64_t ne10, int64_t ne11, int64_t ne12, size_t nb10, size_t nb11, size_t nb12,
        size_t nb1, size_t nb2, size_t nb3,
        cudaStream_t stream);

void ggml_cuda_op_get_rows(ggml_backend_cuda_context & ctx, ggml_tensor * dst);

void ggml_cuda_op_get_rows_back(ggml_backend_cuda_context & ctx, ggml_tensor * dst);
