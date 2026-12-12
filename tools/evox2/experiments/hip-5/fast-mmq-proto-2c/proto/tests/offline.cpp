#include "report.h"
#include "fast_mmq_proto.h"
#include <algorithm>
#include <cassert>
#include <cmath>
#include <iostream>
#include <fstream>
#include <cstring>
using namespace pp;
namespace fs=std::filesystem;

// Separate implementation: binary64 division rounded to float, ties away via modf.
qblock oracle(const float * x) {
    qblock v{};
    double a=0;
    for (int i=0;i<32;i++) a=std::max(a,std::fabs(double(x[i])));
    if (!a) return v;
    float inv=float(127./a);
    v.d=float(1./double(inv));
    for (int i=0;i<32;i++) {
        double whole;
        double f=std::modf(std::fabs(float(double(x[i])*inv)),&whole);
        v.q[i]=(x[i]<0?-1:1)*(int(whole)+(f>=.5));
    }
    return v;
}
void compare_block(const float * x) {
    auto a=quant32(x), b=oracle(x);
    assert(float_bits(a.d)==float_bits(b.d) && !memcmp(a.q,b.q,32));
}
void trial(config c,fs::path root) {
    plan p(c);
    measurement run;
    for(unsigned i=0;i<c.ops();i++) run.routes.push_back(make_schedule(p,i));
    auto & r=run.routes.back();
    auto peak=*std::max_element(r.counts.begin(),r.counts.end());
    if (!c.small()) assert(peak==20 && tiles(peak)==1);
    size_t R=r.ordered.size();
    assert(pool_size(R,c.experts())<=p.scratch());
    auto x=make_activation(c);
    size_t ties=0;
    for(size_t i=0;i<x.size();i+=32) {
        compare_block(&x[i]);
        float a=0;
        for(int j=0;j<32;j++) a=std::max(a,std::abs(x[i+j]));
        for(int j=0;j<32;j++) if(a && std::abs(std::remainder(x[i+j]*(127.f/a),1.f))==.5f) ++ties;
    }
    for(auto f:x) run.activation.word(float_bits(f));
    std::vector<uint8_t> bytes(expert_bytes);
    for(unsigned e=0;e<c.experts();++e) {
        fill_expert(c,e,bytes);
        run.weights.bytes(bytes.data(),bytes.size());
    }
    std::vector<float> y(R*m);
    auto indices=comparison_indices(c,r);
    // Independent FP32 model only at sampled points. Others are synthetic zeros.
    for(auto i:indices) {
        int n=i/m,e=r.ordered[n];
        if(e<0) continue;
        packed_row w;
        pack_row(c,e,i%m,w.data());
        for(int b=0;b<20;b++) {
            auto v=oracle(&x[n*k+b*32]);
            int z=0;
            for(int j=0;j<16;++j) {
                auto byte=w[17*b+j];
                z+=int(decode_value(64,byte%16))*v.q[j]+int(decode_value(64,byte/16))*v.q[16+j];
            }
            y[i]+=z*decode_value(w[17*b+16],1)*v.d;
        }
    }
    run.check=compare_q8_1(c,r,x,y,run.stats);
    assert(run.check.passed() && run.check.compared==(c.small()?R*m:1546));
    std::cout<<c.distribution<<" ties="<<ties<<" peak="<<peak<<" scratch="<<pool_size(R,c.experts())
        <<"/"<<p.scratch()<<" reference_work="<<p.reference_work<<" device="<<p.device_required
        <<" host="<<p.host_required<<" weights="<<run.weights.hex()<<" activation="<<run.activation.hex()
        <<" compared="<<run.check.compared<<" bound="<<run.check.max_bound_fraction
        <<" stage2 rms="<<run.stats.rms<<" max="<<run.stats.absolute<<" p99="<<run.stats.p99<<std::endl;
    run.storage={128,size_t(p.arena),{0,aligned128(p.weight_alloc),aligned128(p.weight_alloc)+aligned128(p.x.span()),aligned128(p.weight_alloc)+aligned128(p.x.span())+aligned128(p.y.span())}};
    run.ops.resize(c.ops(),{1,2,1});
    auto id=c.distribution;
    auto dir=root/id/"worker"/id;
    fs::create_directories(dir);
    write_mmq_numeric_sidecar(p,run,dir,id,1,123,134412914210003903ull,std::string(64,'a'));
    write_report(p,run,dir,id,1,123,134412914210003903ull,pp::clock::now());
    if (c.small()) {
        for(auto i:indices) y[i]=float(dot(c,&x[i/m*k],r.ordered[i/m],i%m).value);
        assert(compare(c,r,x,y).passed());
        y[0]=c.distribution=="small-sentinel"?-0.f:1e20f;
        assert(!compare(c,r,x,y).passed() && !compare_q8_1(c,r,x,y,run.stats).passed());
    }
}
int main(int argc,char ** argv) {
    assert(argc==2);
    float x[32]={};
    compare_block(x);
    x[0]=127; x[1]=.5; x[2]=-.5; x[3]=std::nextafter(.5f,0.f); x[4]=std::nextafter(-.5f,-1.f);
    compare_block(x);
    auto q=quant32(x);
    assert(q.q[1]==1 && q.q[2]==-1 && !q.q[3] && q.q[4]==-1);
    assert(!supported(513,2,10,640,2560,20) && !supported(0,2,10,640,2560,20)
         && !supported(32,2,9,640,2560,20) && !supported(32,2,10,639,2560,20)
         && !supported(32,2,10,640,2559,20) && !supported(32,0,10,640,2560,0)
         && !supported(32,2,10,640,2560,0));
    for(auto name:{"small-valid","small-edges","small-sentinel"}) {
        config c;
        c.tokens=2;c.active=32;c.verify=true;c.warmup=c.samples=0;c.distribution=name;
        if(c.distribution=="small-edges") c.pitch=c.offset=40;
        trial(c,argv[1]);
    }
    trial(config{},argv[1]);
}
