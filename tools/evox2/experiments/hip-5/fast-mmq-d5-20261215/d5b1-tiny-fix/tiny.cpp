#include "fixture.h"
#include <algorithm>
#include <bit>
#include <cassert>
#include <cfenv>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <limits>
static_assert(std::numeric_limits<float>::is_iec559 && sizeof(float)==4);
struct d4 { float d[4]; int8_t q[128]; };
struct metadata { int error; };
struct buffers { metadata *meta; int *bounds,*src,r; d4 *q; };
struct idx { int x,y; } blockIdx{},threadIdx{};
float maximum;
bool rejected;
#define __global__
#define __trap() (rejected=true)
float __fdiv_rn(float a,float b){ return a/b; }
// Single 32-value group. Supply the independently reduced maximum to each lane.
float __shfl_xor(float,int,int){ return maximum; }
namespace old_impl {
#include "before.inc"
}
namespace new_impl {
#include "after.inc"
}
using bits=uint32_t;
bits raw(float x){ return std::bit_cast<bits>(x); }
float fp(bits i){ return std::bit_cast<float>(i); }
int same,tiny;
double worst;
void check(const float *x,bool invalid=false,bool f1=false){
    maximum=0;
    for(int j=0;j<32;j++) maximum=fmaxf(maximum,fabsf(x[j]));
    auto run=[&](auto fn,d4 &z){
        memset(&z,0xad,sizeof z);
        int bounds[513]{},src=0;
        bounds[512]=1;
        metadata m{};
        rejected=false;
        for(int i=0;i<8;i++){
            threadIdx.x=i;
            fn({&m,bounds,&src,1,&z},x);
        }
        return rejected;
    };
    d4 a,b;
    bool before=run(old_impl::fast_mmq_quantize_q8_1,a);
    bool after=run(new_impl::fast_mmq_quantize_q8_1,b);
    if(invalid){assert(before && after);return;}
    // The product has at most 49 significant bits, exact in binary64.
    bool overflow=maximum>0 && double(maximum)*(0x1p128-0x1p103)<=127;
    assert(before==overflow && !after && std::isfinite(b.d[0]));
    if(!overflow){
        assert(raw(a.d[0])==raw(b.d[0]) && !memcmp(a.q,b.q,32));
        ++same;
    }else ++tiny;
    if(f1){
        auto ref=pp::quant32(x);
        assert(!overflow && raw(ref.d)==raw(b.d[0]) && !memcmp(ref.q,b.q,32));
    }
    if(overflow || maximum==0) assert(raw(b.d[0])==0);
    else assert(b.d[0]>0);
    for(int j=0;j<32;j++){
        assert(b.q[j]>=-127 && b.q[j]<=127);
        if(overflow || maximum==0) assert(b.q[j]==0);
        if(overflow) worst=std::max(worst,std::abs(double(x[j])));
        else if(maximum>0) {
            double ideal=double(x[j])/maximum*127;
            assert(std::abs(ideal-b.q[j])<=0.50003);
            assert(std::abs(double(b.d[0])*127/maximum-1)<4e-7);
        }
    }
}
int main(){
    assert(fegetround()==FE_TONEAREST && fp(1)>0);
    float x[32]{};
    check(x);
    for(bits i:{0,1,0x007fffff,0x00800000,0x00800001,0x02fdffff,0x02fe0000,
                0x02fe0001,0x03000000,0x0d800000,0x3f800000,0x7f7fffff}){
        for(int j=0;j<32;j++) x[j]=(j%2?-1:1)*fp(i);
        check(x);
        for(int j=0;j<31;j+=3) x[j]=0;
        check(x);
        printf("%08x a=%.10e inv=%.10e same=%d tiny=%d\n",i,fp(i),i?127.f/fp(i):0,same,tiny);
    }
    assert(worst==fp(0x02fe0000));
    for(float v:{NAN,INFINITY,-INFINITY}){x[17]=v;check(x,true);}
    printf("CPU rejected 3/3, max discarded %.12e\n",worst);
    std::mt19937 gen(51);
    std::normal_distribution<float> normal;
    std::student_t_distribution<float> heavy(3);
    for(int mode=0;mode<4;mode++){
        int start=same;
        for(int n=0;n<10000;n++){
            for(float &v:x) v=mode==1?heavy(gen):normal(gen);
            if(mode==2) x[n%32]*=100;
            if(mode==3){
                bits u=1+gen()%0x7f7fffff;
                for(float &v:x) v=fp(gen()%(u+1))*(gen()%2?1:-1);
                x[n%32]=fp(u);
            }
            check(x);
        }
        printf("%s bit_equal=%d fallback=%d\n",((const char*[]){"normal","t3","outlier100","bit_sweep"})[mode],same-start,10000-same+start);
    }
    pp::config cfg;
    cfg.tokens=1024;
    auto inputs=pp::make_activation(cfg);
    assert(inputs.size()==1024*10*640);
    for(size_t i=0;i<inputs.size();i+=32) check(inputs.data()+i,false,true);
    printf("F1 204800 blocks match old and quant32. Total same=%d tiny=%d PASS\n",same,tiny);
}
