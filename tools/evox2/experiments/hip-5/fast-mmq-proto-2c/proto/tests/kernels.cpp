// Host model only. The RDNA3 ISA mapping is an assumption under test on Windows.
#include "fast_mmq_proto.h"
#include <atomic>
#include <barrier>
#include <cassert>
#include <cmath>
#include <cstring>
#include <iostream>
#include <thread>
#include <algorithm>
namespace pp {
#define __device__
#define __global__
#define __constant__
#define __shared__ static
#define __launch_bounds__(x,y)
struct idx { int x,y,z; };
thread_local idx threadIdx;
idx blockIdx;
std::barrier group(256), tile_sync(128);
bool grouping;
void __syncthreads(){ (grouping?group:tile_sync).arrive_and_wait(); }
int atomicAdd(int * p,int v){ return std::atomic_ref<int>(*p).fetch_add(v); }
void atomicOr(int * p,int v){ std::atomic_ref<int>(*p).fetch_or(v); }
float __fdiv_rn(float a,float b){ return a/b; }
float __shfl_xor(float a,int offset,int width) {
    static float values[128];
    assert(width==32);
    values[threadIdx.x]=a;
    __syncthreads();
    float b=values[threadIdx.x^offset];
    __syncthreads();
    return b;
}
using V=int __attribute__((vector_size(16)));
using C=int __attribute__((vector_size(32)));
C model(bool sa,V a,bool sb,V b,C c,bool clamp) {
    static int8_t rows[4][32][16];
    int w=threadIdx.y,lane=threadIdx.x;
    assert(sa && sb && clamp);
    memcpy(rows[w][lane],&a,16);
    __syncthreads();
    for(int i=0;i<8;i++) for(int k=0;k<16;k++)
        c[i]+=rows[w][2*i+lane/16][k]*reinterpret_cast<signed char*>(&b)[k];
    __syncthreads();
    return c;
}
#define __builtin_amdgcn_wmma_i32_16x16x16_iu8_w32 model
uint32_t __builtin_amdgcn_perm(uint32_t hi,uint32_t lo,uint32_t mask) {
    uint64_t data=(uint64_t(hi)<<32)|lo;
    uint32_t v=0;
    for(int i=0;i<32;i+=8) v|=uint32_t((data>>(8*((mask>>i)&7)))&255)<<i;
    return v;
}
#include "extracted.inc"

template<class F> void launch(int n,F f,bool wave=false){
    grouping=n==256;
    std::vector<std::thread> threads;
    for(int i=0;i<n;++i) threads.emplace_back([=]{
        threadIdx=wave?idx{i%32,i/32,0}:idx{i,0,0};
        f();
    });
    for(auto & t:threads)t.join();
}
void test() {
    int flag=0;
    constexpr int R=10240;
    std::vector<int> ids(R),src(R),dst(R),bounds(513);
    buffers b{512,R,nullptr,src.data(),dst.data(),bounds.data(),&flag};
    auto group_ids=[&](int limit){launch(256,[&]{fast_mmq_group_ids(b,ids.data(),10,limit);});};
    ids[0]=-2;ids[1]=512;ids[2]=-1;
    group_ids(R);
    assert(flag==1 && bounds.back()==R-3);
    ids[0]=ids[1]=ids[2]=0;
    group_ids(32);
    assert(flag==3 && bounds[1]==R);
    group_ids(R);
    assert(flag==3 && src==dst && tiles(R)==320);
    std::sort(src.begin(),src.end());
    for(int i=0;i<R;++i) assert(src[i]==i);
    config cfg;
    cfg.tokens=2;cfg.active=32;cfg.distribution="small-edges";
    auto input=make_activation(cfg);
    std::vector<float> y(20*m,-1);
    std::vector<d4> data(8*20);
    flag=0;
    b={1,20,data.data(),src.data(),dst.data(),bounds.data(),&flag};
    ids.assign(1025,-1);
    ids[1]=ids[3]=ids[513]=0;
    launch(256,[&]{fast_mmq_group_ids(b,ids.data()+1,512,32);});
    assert(!flag && bounds[1]==3);
    blockIdx={1,0,0};
    launch(256,[&]{fast_mmq_zero_sentinels(ids.data()+1,512,y.data());});
    for(int i=m;i<2*m;++i) assert(float_bits(y[i])==0);
    for(int j=0;j<3;++j) {
        for(int h=0;h<2;h++) {
            blockIdx={j,h,0};
            launch(128,[&]{fast_mmq_quantize_q8_1(b,input.data());});
        }
        for(int i=0;i<32;++i) {
            auto ref=i<20?quant32(&input[src[j]*640+32*i]):qblock{};
            auto & got=data[i/4*20+j];
            assert(float_bits(got.d[i%4])==float_bits(ref.d) && !memcmp(got.q+32*(i%4),ref.q,32));
        }
    }
    std::vector<uint8_t> w(expert_bytes);
    fill_expert(cfg,0,w);
    for(int i=0;i<127;i++) assert(ue4m3_half[i]==decode_value(i,1));
    for(int i=0;i<16;i++) assert(lut[i]==decode_value(64,i));
    blockIdx={39,0,0};
    launch(128,[&]{fast_mmq_gemm_wmma(b,w.data(),y.data());},true);
    for(int n:{0,2,10}) for(int i=m-64;i<m;++i){
        auto ref=dot_q8_1_ref(cfg,&input[n*k],0,i);
        assert(std::abs(y[n*m+i]-ref.value)<=ref.bound);
    }
    // Full tile plus one column in the next tile. Reuse the three quantized vectors.
    std::vector<d4> expanded(8*33);
    for(int j=0;j<33;j++) {
        dst[j]=32-j;
        for(int h=0;h<8;h++) expanded[h*33+j]=data[h*20+j%3];
    }
    b.q=expanded.data(); b.r=33; bounds[1]=33;
    std::vector<float> output(33*m);
    for(int h=0;h<2;h++){
        blockIdx={0,h,0};
        launch(128,[&]{fast_mmq_gemm_wmma(b,w.data(),output.data());},true);
    }
    for(int j=0;j<33;j++) for(int i=0;i<64;i++){
        auto ref=dot_q8_1_ref(cfg,&input[src[j%3]*640],0,i);
        assert(std::abs(output[(32-j)*m+i]-ref.value)<=ref.bound);
    }
    std::cout<<"full and partial tile PASS 2112 points\n";
    std::cout<<"CPU kernel model PASS sticky=3 max=10240 offset=4 K tail last tile 192 points\n";
}
}
int main(){pp::test();}
