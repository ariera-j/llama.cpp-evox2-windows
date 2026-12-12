#include "fast_mmq_proto.h"
#if PP_A0_FAST_MMQ_PROTO
#include <hip/hip_runtime.h>
#include <cstdio>
#include <stdexcept>
#if __HIP_DEVICE_COMPILE__ && !defined(__gfx1151__)
#error requires gfx1151
#endif

namespace pp {
static void check(hipError_t err, const char * op) {
    if (err != hipSuccess) throw std::runtime_error(std::string(op)+" HIP "+std::to_string(int(err)));
}
#define HIP_CHECK(expr) check((expr), #expr)

__device__ inline int expert(const int * ids, int n, int pitch) {
    return ids[(n/10)*pitch+n%10];
}

__global__ void fast_mmq_group_ids(buffers b, const int * ids, int pitch, int limit) {
    __shared__ int count[512], cursor[512];
    const int t = threadIdx.x;
    for (int e=t;e<b.e;e+=256) count[e]=0;
    __syncthreads();
    for (int n=t;n<b.r;n+=256) {
        const int e=expert(ids,n,pitch);
        if (e>=0 && e<b.e) atomicAdd(count+e,1);
        else if (e!=-1) atomicOr(b.flag,1);
    }
    __syncthreads();
    if (!t) {
        int total=0;
        for (int e=0;e<b.e;++e) {
            if (count[e]>limit) atomicOr(b.flag,2);
            b.bounds[e]=cursor[e]=total;
            total+=count[e];
        }
        b.bounds[b.e]=total;
    }
    __syncthreads();
    for (int n=t;n<b.r;n+=256) {
        const int e=expert(ids,n,pitch);
        if (e>=0 && e<b.e) {
            const int pos=atomicAdd(cursor+e,1);
            b.src[pos]=b.dst[pos]=n;
        }
    }
}

__global__ void fast_mmq_zero_sentinels(const int * ids,int pitch,float * y) {
    const int n=blockIdx.x;
    if (expert(ids,n,pitch)!=-1) return;
    for (int i=threadIdx.x;i<2560;i+=256) y[n*2560+i]=0.f;
}

__global__ void fast_mmq_quantize_q8_1(buffers b,const float * x) {
    const int col=blockIdx.x;
    if (col>=b.bounds[b.e]) return;
    const int i=512*blockIdx.y+4*threadIdx.x;
    float v[4]={}, a=0;
    #pragma unroll
    for (int j=0;j<4;++j) {
        if (i<640) v[j]=x[640*b.src[col]+i+j];
        a=fmaxf(a,fabsf(v[j]));
    }
    #pragma unroll
    for (int off=4;off;off>>=1) a=fmaxf(a,__shfl_xor(a,off,32));
    const float inv=a>0 ? __fdiv_rn(127.f,a) : 0.f;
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
    const int e=blockIdx.z, first=b.bounds[e]+32*blockIdx.y, end=b.bounds[e+1];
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

static hipStream_t stream(fast_mmq_workspace & ws) { return static_cast<hipStream_t>(ws.stream); }

void fast_mmq_init(fast_mmq_workspace & ws,int e,int t,int s,int width,int height,int r,size_t budget) {
    require(supported(e,t,s,width,height,r) && pool_size(r,e)<=budget && !ws.pool && !ws.stream,"MMQ shape/budget");
    int device=-1;
    HIP_CHECK(hipGetDevice(&device));
    require(device==0,"expected ROCm0");
    hipDeviceProp_t prop{};
    HIP_CHECK(hipGetDeviceProperties(&prop,device));
    require(prop.warpSize==32 && std::string(prop.gcnArchName).substr(0,7)=="gfx1151","expected gfx1151 wave32");
    hipStream_t st{};
    HIP_CHECK(hipStreamCreateWithFlags(&st,hipStreamNonBlocking));
    ws.stream=st;
    HIP_CHECK(hipMalloc(&ws.pool,pool_size(r,e)));
    require(uintptr_t(ws.pool)%128==0,"pool alignment");
    auto * p=static_cast<uint8_t *>(ws.pool);
    auto take=[&](size_t n) { auto * at=p; p+=aligned128(n); return at; };
    auto & b=ws.b;
    b.e=e; b.r=r;
    b.q=reinterpret_cast<d4 *>(take((8*r+32)*sizeof(d4)));
    b.src=reinterpret_cast<int *>(take(r*4));
    b.dst=reinterpret_cast<int *>(take((r+31)*4));
    b.bounds=reinterpret_cast<int *>(take((e+1)*4));
    b.flag=reinterpret_cast<int *>(take(4));
    HIP_CHECK(hipMemsetAsync(ws.pool,0,pool_size(r,e),st));
    HIP_CHECK(hipStreamSynchronize(st));
}

void fast_mmq_run(fast_mmq_workspace & ws,const void * weights,const void * input,const void * view,
                  void * output,int pitch,unsigned maximum,bool sentinels) {
    auto b=ws.b;
    auto st=stream(ws);
    const auto * ids=static_cast<const int *>(view);
    auto * y=static_cast<float *>(output);
    require((pitch==10 || pitch==512) && maximum<=unsigned(b.r),"MMQ route");
    const unsigned nx=tiles(maximum);
    fast_mmq_group_ids<<<1,256,0,st>>>(b,ids,pitch,32*nx);
    HIP_CHECK(hipGetLastError());
    if (sentinels) {
        fast_mmq_zero_sentinels<<<b.r,256,0,st>>>(ids,pitch,y);
        HIP_CHECK(hipGetLastError());
    }
    fast_mmq_quantize_q8_1<<<dim3(b.r,2),128,0,st>>>(b,static_cast<const float *>(input));
    HIP_CHECK(hipGetLastError());
    fast_mmq_gemm_wmma<<<dim3(40,nx,b.e),dim3(32,4),0,st>>>(b,static_cast<const uint8_t *>(weights),y);
    HIP_CHECK(hipGetLastError());
    HIP_CHECK(hipStreamSynchronize(st));
}

void fast_mmq_check_invalid(fast_mmq_workspace & ws,const schedule & route,const float * input) {
    const auto b=ws.b;
    int flag;
    HIP_CHECK(hipMemcpy(&flag,b.flag,4,hipMemcpyDeviceToHost));
    if (flag) throw std::runtime_error("sticky MMQ flag "+std::to_string(flag));
#if PP_A0_MMQ_DIAG
    std::vector<int> src(b.r), dst(b.r), bounds(b.e+1), seen(b.r);
    std::vector<d4> data(8*b.r);
    HIP_CHECK(hipMemcpy(src.data(),b.src,4*b.r,hipMemcpyDeviceToHost));
    HIP_CHECK(hipMemcpy(dst.data(),b.dst,4*b.r,hipMemcpyDeviceToHost));
    HIP_CHECK(hipMemcpy(bounds.data(),b.bounds,4*(b.e+1),hipMemcpyDeviceToHost));
    HIP_CHECK(hipMemcpy(data.data(),b.q,data.size()*sizeof(d4),hipMemcpyDeviceToHost));
    require(bounds.front()==0 && bounds.back()==int(route.valid),"diagnostic bounds");
    for (int e=0;e<b.e;++e) {
        require(bounds[e+1]==bounds[e]+int(route.counts[e]),"diagnostic count");
        for (int j=bounds[e];j<bounds[e+1];++j) {
            int n=src[j];
            require(n>=0 && n<b.r && n==dst[j] && route.ordered[n]==e && !seen[n]++,"diagnostic map");
            for (int k0=0;k0<32;++k0) {
                auto v=k0<20 ? quant32(input+n*640+k0*32) : qblock{};
                auto & got=data[(k0/4)*b.r+j];
                for (int i=-1;i<32;++i) {
                    const int expected=i<0 ? int(float_bits(v.d)) : v.q[i];
                    const int actual=i<0 ? int(float_bits(got.d[k0%4])) : got.q[32*(k0%4)+i];
                    if (actual!=expected) {
                        std::fprintf(stderr,"Q8 mismatch n=%d block=%d i=%d cpu=%d gpu=%d\n",n,k0,i,expected,actual);
                        require(false,"Q8 diagnostic");
                    }
                }
            }
        }
    }
#endif
}

void fast_mmq_free(fast_mmq_workspace & ws) {
    const auto sync=ws.stream ? hipStreamSynchronize(stream(ws)) : hipSuccess;
    const auto mem=ws.pool ? hipFree(ws.pool) : hipSuccess;
    const auto done=ws.stream ? hipStreamDestroy(stream(ws)) : hipSuccess;
    ws.pool=ws.stream=nullptr;
    if (sync!=hipSuccess || mem!=hipSuccess || done!=hipSuccess) {
        std::fprintf(stderr,"MMQ cleanup sync/free/destroy %d %d %d\n",int(sync),int(mem),int(done));
        require(false,"MMQ cleanup");
    }
}
fast_mmq_workspace::~fast_mmq_workspace() {
    try { fast_mmq_free(*this); } catch (...) { /* logged during failed setup/run */ }
}
}
#endif
