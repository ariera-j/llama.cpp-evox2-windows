#pragma once
#include "fixture.h"
#if PP_A0_FAST_MMQ_PROTO
namespace pp {
struct d4 { float d[4]; int8_t q[128]; };
static_assert(sizeof(d4)==144);
constexpr size_t aligned128(size_t n) { return (n+127)&~size_t(127); }
constexpr size_t pool_size(size_t r, size_t e) {
    return aligned128((8*r+32)*sizeof(d4))+aligned128(4*r)+aligned128(4*(r+31))+aligned128(4*(e+1))+128;
}
constexpr bool supported(int e,int t,int s,int width,int height,int r) {
    return e>0 && e<=512 && t>0 && t<=2048 && s==10 && width==640 && height==2560 && r>0 && r==t*10;
}
constexpr unsigned tiles(unsigned count) { return count ? (count+31)/32 : 1; }
struct buffers {
    int e,r;
    d4 * q;
    int * src, * dst, * bounds, * flag;
};
struct fast_mmq_workspace {
    void * pool = nullptr, * stream = nullptr;
    buffers b{};
    fast_mmq_workspace() = default;
    fast_mmq_workspace(const fast_mmq_workspace &) = delete;
    fast_mmq_workspace & operator=(const fast_mmq_workspace &) = delete;
    ~fast_mmq_workspace();
};
void fast_mmq_init(fast_mmq_workspace &, int,int,int,int,int,int,size_t);
void fast_mmq_run(fast_mmq_workspace &, const void *,const void *,const void *,void *,int,unsigned,bool);
void fast_mmq_check_invalid(fast_mmq_workspace &,const schedule &,const float *);
void fast_mmq_free(fast_mmq_workspace &);
}
#endif
