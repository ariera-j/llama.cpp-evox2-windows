#if defined(GGML_USE_HIP) && defined(_WIN32)
#include "common.cuh"
#include "rocmfp4-fast-mmq.cuh"
#include <cmath>
#include <cstring>

#if defined(__FAST_MATH__)
#error FAST PP MMQ requires precise division
#endif

namespace fast_pp {
struct d4 { float d[4]; int8_t q[128]; };
struct tile { int expert, first; };
struct metadata { int count, sentinel, error, reserved; };
static_assert(sizeof(d4)==144 && sizeof(tile)==8 && sizeof(metadata)==16, "FAST MMQ ABI");
struct buffers {
    int r, capacity;
    d4 * q;
    int * src;
    int * dst;
    int * bounds;
    tile * tiles;
    metadata * meta;
};

struct layout {
    size_t q, src, dst, bounds, tiles, meta, bytes;
    int r, capacity;

    bool append(size_t & offset, size_t n, size_t unit) {
        if (!unit || n > (SIZE_MAX-127)/unit) return false;
        const size_t padded = (n*unit + 127) & ~size_t(127);
        if (bytes > SIZE_MAX-padded) return false;
        offset = bytes;
        bytes += padded;
        return true;
    }

    bool init(int64_t tokens) {
        if (tokens < 16 || tokens > 2048) return false;
        r = int(tokens)*10;
        const int limit = 512+(r+31)/32;
        capacity = r < limit ? r : limit;
        bytes = 0;
        return append(q,8*r+32,sizeof(d4)) && append(src,r,4) && append(dst,r+31,4) &&
               append(bounds,513,4) && append(tiles,capacity,sizeof(tile)) && append(meta,1,sizeof(metadata));
    }

    buffers bind(uint8_t * p) const {
        return {r,capacity,reinterpret_cast<d4 *>(p+q),reinterpret_cast<int *>(p+src),
                reinterpret_cast<int *>(p+dst),reinterpret_cast<int *>(p+bounds),
                reinterpret_cast<tile *>(p+tiles),reinterpret_cast<metadata *>(p+meta)};
    }
};

static bool one(const char * value) {
    return value && value[0]=='1' && value[1]=='\0';
}

static const char * reject(const ggml_tensor * y, ggml_backend_buffer_type_t device, layout & plan) {
    const auto * w=y->src[0], * x=y->src[1], * ids=y->src[2];
    if (y->op!=GGML_OP_MUL_MAT_ID || !w || !x || !ids || w->type!=GGML_TYPE_Q4_0_ROCMFP4_FAST ||
        x->type!=GGML_TYPE_F32 || y->type!=GGML_TYPE_F32 || ids->type!=GGML_TYPE_I32) return "op/type";
    const int64_t t=y->ne[2];
    if (!plan.init(t)) return "tokens";
    if (w->ne[0]!=640 || w->ne[1]!=2560 || w->ne[2]!=512 || x->ne[0]!=640 || x->ne[1]!=10 ||
        x->ne[2]!=t || y->ne[0]!=2560 || y->ne[1]!=10 || ids->ne[0]!=10 || ids->ne[1]!=t ||
        ids->ne[2]!=1) return "shape";
    if (ids->nb[0]!=4 || (ids->nb[1]!=2048 && ids->nb[1]!=40)) return "id-pitch";
    const size_t stride[3][4]={{17,340,870400,445644800},{4,2560,25600,25600*size_t(t)},
                               {4,10240,102400,102400*size_t(t)}};
    const ggml_tensor * all[]={w,x,y,ids};
    uintptr_t begin[4],end[4];
    for (int i=0;i<4;++i) {
        const auto * a=all[i];
        if (a->ne[3]!=1) return "batch";
        if (!device || !a->data || !a->buffer || ggml_backend_buffer_get_type(a->buffer)!=device) return "buffer";
        if (i<3) for (int j=0;j<4;++j) if (a->nb[j]!=stride[i][j]) return "stride";
        const size_t span=i<3 ? stride[i][3] : (size_t(t)-1)*ids->nb[1]+40;
        begin[i]=uintptr_t(a->data);
        if ((i && begin[i]%4) || begin[i]>UINTPTR_MAX-span) return "address";
        end[i]=begin[i]+span;
        for (int j=0;j<i;++j) if (begin[i]<end[j] && begin[j]<end[i]) return "alias";
    }
    return nullptr;
}

__device__ inline int expert(const int * ids,int n,int pitch) {
    return ids[(n/10)*pitch+n%10];
}

__global__ void fast_mmq_group_ids_tiled(buffers b,const int * ids,int pitch) {
    __shared__ int count[512], cursor[512];
    const int t=threadIdx.x;
    count[t]=count[t+256]=0;
    if (!t) *b.meta=metadata{};
    __syncthreads();
    for (int n=t;n<b.r;n+=256) {
        const int e=expert(ids,n,pitch);
        if (e>=0 && e<512) atomicAdd(count+e,1);
        else if (e==-1) atomicOr(&b.meta->sentinel,1);
        else atomicOr(&b.meta->error,1);
    }
    __syncthreads();
    if (!t) {
        int total=0, used=0;
        for (int e=0;e<512;++e) {
            b.bounds[e]=cursor[e]=total;
            for (int j=0;j<count[e];j+=32) {
                if (used>=b.capacity) {
                    b.meta->error|=2;
                    break;
                }
                b.tiles[used++]={e,total+j};
            }
            total+=count[e];
        }
        b.bounds[512]=total;
        b.meta->count=used;
    }
    __syncthreads();
    if (b.meta->error) return;
    for (int n=t;n<b.r;n+=256) {
        const int e=expert(ids,n,pitch);
        if (e>=0 && e<512) {
            const int pos=atomicAdd(cursor+e,1);
            b.src[pos]=b.dst[pos]=n;
        }
    }
}

// Poison all rows on invalid routing, then abort in the next ordered kernel.
// A failed operation must never expose previous pool/output contents as a result.
__global__ void fast_mmq_zero_sentinels(buffers b,const int * ids,int pitch,float * y) {
    const int n=blockIdx.x;
    if (!b.meta->error && (!b.meta->sentinel || expert(ids,n,pitch)!=-1)) return;
    const float value=b.meta->error ? __int_as_float(0x7fc00000) : 0.f;
    for (int i=threadIdx.x;i<2560;i+=256) y[n*2560+i]=value;
}

#if !__HIP_DEVICE_COMPILE__ || defined(__gfx1151__)
__global__ void fast_mmq_quantize_q8_1(buffers b,const float * x) {
    if (b.meta->error) {
        if (!blockIdx.x && !blockIdx.y && !threadIdx.x) {
            printf("FAST PP MMQ routing error %d\n",b.meta->error);
            __trap();
        }
        return;
    }
    const int col=blockIdx.x;
    if (col>=b.bounds[512]) return;
    const int i=512*blockIdx.y+4*threadIdx.x;
    float v[4]={}, a=0;
    #pragma unroll
    for (int j=0;j<4;++j) {
        if (i<640) v[j]=x[640*b.src[col]+i+j];
        // Do not convert NaN/Inf to int8 or silently quantize invalid input to zero.
        if (!__builtin_isfinite(v[j])) { __trap(); return; }
        a=fmaxf(a,fabsf(v[j]));
    }
    #pragma unroll
    for (int off=4;off;off>>=1) a=fmaxf(a,__shfl_xor(a,off,32));
    const float inv=a>0 ? __fdiv_rn(127.f,a) : 0.f;
    // A finite tiny block can overflow 127/a. Use the zero block path.
    if (!__builtin_isfinite(inv)) { a=0.f; }
    d4 & out=b.q[(i/128)*b.r+col];
    if (!(i%32)) out.d[(i%128)/32]=a>0 ? __fdiv_rn(1.f,inv) : 0.f;
    #pragma unroll
    for (int j=0;j<4;++j) out.q[i%128+j]=a>0 ? int8_t(roundf(v[j]*inv)) : 0;
}

alignas(4) __device__ __constant__ int8_t lut[16]={0,1,2,3,4,6,8,10,0,-1,-2,-3,-4,-6,-8,-10};
// s<8: s*2^-10, otherwise (8+s%8)*2^(s/8-11).
__device__ __constant__ float ue4m3_half[127]={
    0.0f, 0.0009765625f, 0.001953125f, 0.0029296875f, 0.00390625f, 0.0048828125f, 0.005859375f, 0.0068359375f,
    0.0078125f, 0.0087890625f, 0.009765625f, 0.0107421875f, 0.01171875f, 0.0126953125f, 0.013671875f, 0.0146484375f,
    0.015625f, 0.017578125f, 0.01953125f, 0.021484375f, 0.0234375f, 0.025390625f, 0.02734375f, 0.029296875f,
    0.03125f, 0.03515625f, 0.0390625f, 0.04296875f, 0.046875f, 0.05078125f, 0.0546875f, 0.05859375f,
    0.0625f, 0.0703125f, 0.078125f, 0.0859375f, 0.09375f, 0.1015625f, 0.109375f, 0.1171875f,
    0.125f, 0.140625f, 0.15625f, 0.171875f, 0.1875f, 0.203125f, 0.21875f, 0.234375f,
    0.25f, 0.28125f, 0.3125f, 0.34375f, 0.375f, 0.40625f, 0.4375f, 0.46875f,
    0.5f, 0.5625f, 0.625f, 0.6875f, 0.75f, 0.8125f, 0.875f, 0.9375f,
    1.0f, 1.125f, 1.25f, 1.375f, 1.5f, 1.625f, 1.75f, 1.875f,
    2.0f, 2.25f, 2.5f, 2.75f, 3.0f, 3.25f, 3.5f, 3.75f,
    4.0f, 4.5f, 5.0f, 5.5f, 6.0f, 6.5f, 7.0f, 7.5f,
    8.0f, 9.0f, 10.0f, 11.0f, 12.0f, 13.0f, 14.0f, 15.0f,
    16.0f, 18.0f, 20.0f, 22.0f, 24.0f, 26.0f, 28.0f, 30.0f,
    32.0f, 36.0f, 40.0f, 44.0f, 48.0f, 52.0f, 56.0f, 60.0f,
    64.0f, 72.0f, 80.0f, 88.0f, 96.0f, 104.0f, 112.0f, 120.0f,
    128.0f, 144.0f, 160.0f, 176.0f, 192.0f, 208.0f, 224.0f,
};
struct weight_tile { int8_t q[256]; float d[8]; int pad[4]; };
static_assert(sizeof(weight_tile)==76*4);

// vecdotq.cuh get_int_from_table_16, one nibble plane at a time.
__device__ inline uint32_t lookup4(uint32_t codes) {
    uint32_t table[4];
    __builtin_memcpy(table,lut,sizeof(table));
    const uint32_t sel=codes&0x07070707u;
    const auto lo=__builtin_amdgcn_perm(table[1],table[0],sel);
    const auto hi=__builtin_amdgcn_perm(table[3],table[2],sel);
    return __builtin_amdgcn_perm(hi,lo,0x03020100u|((codes&0x08080808u)>>1));
}

__device__ inline void load_tiles_rocmfp4_fast(weight_tile * tile,const uint8_t * w,int base,int t) {
    // One thread expands four consecutive bytes into two groups of four.
    for (int u=t;u<64*8*4;u+=128) {
        const int r=u/32, b=u/4%8, j=4*(u%4);
        uint32_t packed=0;
        if (base+b<20) __builtin_memcpy(&packed,w+r*340+(base+b)*17+j,4);
        const uint32_t low=lookup4(packed), high=lookup4(packed>>4);
        __builtin_memcpy(tile[r].q+32*b+j,&low,4);
        __builtin_memcpy(tile[r].q+32*b+j+16,&high,4);
    }
    for (int u=t;u<64*8;u+=128) {
        const int r=u/8, b=u%8;
        const int s=base+b<20 ? w[r*340+(base+b)*17+16] : 0;
        tile[r].d[b]=s>126 ? 0.f : ue4m3_half[s];
    }
}

using i4 = int __attribute__((vector_size(16)));
using i8 = int __attribute__((vector_size(32)));
__device__ inline i4 fragment(const int8_t * ptr) {
    i4 v;
    __builtin_memcpy(&v,ptr,16);
    return v;
}

// RDNA3 mirrored inputs, J-major accumulator (mma.cuh, mmq-vec-dot.cuh).
__global__ __launch_bounds__(128,2) void fast_mmq_gemm_wmma(buffers b,const uint8_t * w,float * y) {
    if (b.meta->error || int(blockIdx.y)>=b.meta->count) return;
    const tile job=b.tiles[blockIdx.y];
    const int e=job.expert, first=job.first, end=b.bounds[e+1];
    if (first>=end) return;
    __shared__ weight_tile a[64];
    __shared__ d4 x[32];
    __shared__ int dst[32];
    const int lane=threadIdx.x, t=32*threadIdx.y+lane;
    const int row0=64*blockIdx.x, wave=threadIdx.y, col=lane%16;
    if (t<32) dst[t]=first+t<end ? b.dst[first+t] : 0;
    float sum[2][8]={};
    for (int base=0;base<20;base+=8) {
        load_tiles_rocmfp4_fast(a,w+(e*2560+row0)*340,base,t);
        for (int half_tile=0;half_tile<2;++half_tile) {
            const int j=t/4, part=t%4;
            const d4 & src=b.q[((base/4)+half_tile)*b.r+(first+j<end ? first+j : first)];
            x[j].d[part]=src.d[part];
            __builtin_memcpy(x[j].q+32*part,src.q+32*part,32);
            __syncthreads();
            #pragma unroll
            for (int k0=0;k0<4;++k0) {
                const int kb=half_tile*4+k0;
                const auto * left=a[wave*16+col].q+kb*32;
                #pragma unroll
                for (int h=0;h<2;++h) {
                    const auto & right=x[h*16+col];
                    const auto * q=right.q+32*k0;
                    i8 c={};
                    c=__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32(true,fragment(left),true,fragment(q),c,true);
                    c=__builtin_amdgcn_wmma_i32_16x16x16_iu8_w32(true,fragment(left+16),true,fragment(q+16),c,true);
                    #pragma unroll
                    for (int l=0;l<8;++l)
                        sum[h][l]+=c[l]*a[wave*16+2*l+lane/16].d[kb]*right.d[k0];
                }
            }
            __syncthreads();
        }
    }
    for (int h=0;h<2;++h) {
        const int j=h*16+col;
        if (first+j<end)
            for (int l=0;l<8;++l) y[dst[j]*2560+row0+wave*16+2*l+lane/16]=sum[h][l];
    }
}

#else
__global__ void fast_mmq_quantize_q8_1(buffers,const float *) { __trap(); }
__global__ void fast_mmq_gemm_wmma(buffers,const uint8_t *,float *) { __trap(); }
#endif
} // namespace fast_pp

bool ggml_hip_rocmfp4_fast_pp_try_mmq(ggml_backend_cuda_context & ctx, ggml_tensor * dst,
                                      bool (*supported)(const ggml_tensor *, int, bool), bool (*unified)()) {
    using namespace fast_pp;
    static const bool enabled=one(std::getenv("GGML_HIP_FAST_PP_MMQ"));
    static const bool log=one(std::getenv("GGML_HIP_FAST_PP_MMQ_LOG"));
    if (!enabled && !log) return false;
    const auto & info=ggml_cuda_info();
    layout plan{};
    const char * reason=nullptr;
    if (!enabled) reason="disabled";
#if defined(GGML_CUDA_FORCE_CUBLAS)
    else reason="forced-blas";
#else
    else if (unified()) reason="unified-memory";
    else if (!ggml_hip_rocmfp4_fast_device(ctx.device) || info.physical_device_count!=1 ||
             info.devices[ctx.device].warp_size!=32) reason="device";
    else reason=reject(dst,ggml_backend_cuda_buffer_type(ctx.device),plan);
    if (!reason && !supported(dst,ctx.device,true)) reason="storage/precision";
    if (!reason) {
        static const bool gfx1151=[] {
            hipDeviceProp_t prop{};
            CUDA_CHECK(hipGetDeviceProperties(&prop,0));
            return std::strncmp(prop.gcnArchName,"gfx1151",7)==0 &&
                   (prop.gcnArchName[7]==0 || prop.gcnArchName[7]==':');
        }();
        if (!gfx1151) reason="arch";
    }
#endif
    if (log) {
        GGML_LOG_INFO("FAST_PP_MMQ weight=%s node=%s T=%lld stream=%d action=%s reason=%s\n",
                      dst->src[0]->name,dst->name,(long long)dst->ne[2],ctx.curr_stream_no,
                      reason ? "fallback" : "dispatch",reason ? reason : "eligible");
    }
    if (reason) return false;

    const auto stream=ctx.stream();
    ggml_cuda_pool_alloc<uint8_t> scratch(ctx.pool(),plan.bytes);
    GGML_ASSERT(scratch.get() && uintptr_t(scratch.get())%128==0);
    auto b=plan.bind(scratch.get());
    const auto * w=static_cast<const uint8_t *>(dst->src[0]->data);
    const auto * x=static_cast<const float *>(dst->src[1]->data);
    const auto * ids=static_cast<const int *>(dst->src[2]->data);
    const int pitch=int(dst->src[2]->nb[1]/4);
    auto * y=static_cast<float *>(dst->data);
    fast_mmq_group_ids_tiled<<<1,256,0,stream>>>(b,ids,pitch);
    CUDA_CHECK(cudaGetLastError());
    fast_mmq_zero_sentinels<<<b.r,256,0,stream>>>(b,ids,pitch,y);
    CUDA_CHECK(cudaGetLastError());
    fast_mmq_quantize_q8_1<<<dim3(b.r,2),128,0,stream>>>(b,x);
    CUDA_CHECK(cudaGetLastError());
    fast_mmq_gemm_wmma<<<dim3(40,b.capacity,1),dim3(32,4),0,stream>>>(b,w,y);
    CUDA_CHECK(cudaGetLastError());
    return true;
}
#endif
