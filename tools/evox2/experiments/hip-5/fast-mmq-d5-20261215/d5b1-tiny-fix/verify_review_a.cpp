#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>
#include <algorithm>

static const int8_t lut[16] = {0,1,2,3,4,6,8,10, 0,-1,-2,-3,-4,-6,-8,-10};
static const float ue4m3_half[127] = {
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

static uint32_t v_perm_b32(uint32_t src0, uint32_t src1, uint32_t sel) {
    uint8_t b[8];
    std::memcpy(b, &src1, 4);
    std::memcpy(b + 4, &src0, 4);
    uint8_t out[4];
    for (int i = 0; i < 4; ++i) {
        uint8_t s = (sel >> (8 * i)) & 0xffu;
        out[i] = s < 8 ? b[s] : (s >= 12 ? 0xffu : 0x00u);
    }
    uint32_t r;
    std::memcpy(&r, out, 4);
    return r;
}

static uint32_t lookup4(uint32_t codes) {
    uint32_t table[4];
    std::memcpy(table, lut, sizeof(table));
    uint32_t sel = codes & 0x07070707u;
    uint32_t lo = v_perm_b32(table[1], table[0], sel);
    uint32_t hi = v_perm_b32(table[3], table[2], sel);
    return v_perm_b32(hi, lo, 0x03020100u | ((codes & 0x08080808u) >> 1));
}

static float u2f(uint32_t u) { float f; std::memcpy(&f, &u, 4); return f; }
static uint32_t f2u(float f) { uint32_t u; std::memcpy(&u, &f, 4); return u; }

int main() {
    // 1. Scale table vs dequantize.cuh formula
    int scale_mis = 0;
    for (int b = 0; b < 256; ++b) {
        int m = b & 7;
        float ref = b > 126 ? 0.0f : b < 8 ? m * 0x1p-10f : std::ldexp(float(8 + m), (b >> 3) - 11);
        float fast = b > 126 ? 0.0f : ue4m3_half[b];
        if (f2u(ref) != f2u(fast)) ++scale_mis;
    }
    std::printf("[1] UE4M3 scale bit-mismatches (0..255): %d\n", scale_mis);

    // 2. lookup4 v_perm_b32 verification
    int perm_mis = 0;
    for (int c0 = 0; c0 < 16; ++c0) {
        for (int c1 = 0; c1 < 16; ++c1) {
            uint32_t packed = uint32_t(c0 | (c1 << 4)) * 0x01010101u;
            uint32_t lo = lookup4(packed);
            uint32_t hi = lookup4(packed >> 4);
            for (int lane = 0; lane < 4; ++lane) {
                int8_t v_lo = int8_t((lo >> (8 * lane)) & 0xffu);
                int8_t v_hi = int8_t((hi >> (8 * lane)) & 0xffu);
                if (v_lo != lut[c0] || v_hi != lut[c1]) ++perm_mis;
            }
        }
    }
    std::printf("[2] lookup4 v_perm_b32 mismatches (256x4): %d\n", perm_mis);

    // 3. Exhaustive check over all 2^23 mantissas: roundf(a * (127.0f / a)) and double-div d vs a/127
    float min_p = 1e9f, max_p = 0.0f;
    int over127 = 0, under127 = 0, max_ulp = 0, diff_cnt = 0;
    for (uint32_t m = 0; m < (1u << 23); ++m) {
        float a = u2f((127u << 23) | m);
        volatile float inv = 127.0f / a;
        volatile float p = a * inv;
        float pf = p;
        if (pf < min_p) min_p = pf;
        if (pf > max_p) max_p = pf;
        float r = std::roundf(pf);
        if (r > 127.0f) ++over127;
        if (r < 127.0f) ++under127;
        volatile float d2 = 1.0f / inv;
        volatile float d1 = a / 127.0f;
        int32_t ud = std::abs(int32_t(f2u(d2)) - int32_t(f2u(d1)));
        if (ud > max_ulp) max_ulp = ud;
        if (ud > 0) ++diff_cnt;
    }
    std::printf("[3] All 2^23 mantissas: a*RN(127/a) in [%.9f, %.9f], roundf>127: %d, roundf<127: %d\n",
                min_p, max_p, over127, under127);
    std::printf("[4] d=1/(127/a) vs a/127: max_ulp=%d, diff_frac=%.4f\n",
                max_ulp, double(diff_cnt) / double(1u << 23));

    // 4. __trap() overflow boundary for inv = 127.0f / a
    uint32_t lo = 1, hi = 0x7f7fffffu;
    while (lo < hi) {
        uint32_t mid = lo + (hi - lo + 1) / 2;
        volatile float inv = 127.0f / u2f(mid);
        if (!std::isfinite(inv)) lo = mid;
        else hi = mid - 1;
    }
    float max_trap = u2f(lo), min_safe = u2f(lo + 1);
    float flt_min = u2f(0x00800000u);
    std::printf("[5] __trap() boundary for inv=127/a:\n");
    std::printf("    FLT_MIN         = %.9e (0x%08x)\n", flt_min, f2u(flt_min));
    std::printf("    max trapping a  = %.9e (0x%08x, is_normal=%d)\n", max_trap, lo, max_trap >= flt_min ? 1 : 0);
    std::printf("    min safe a      = %.9e (0x%08x)\n", min_safe, lo + 1);
    std::printf("    max_trap/FLT_MIN= %.4f\n", max_trap / flt_min);

    // 5. Error decomposition across distributions (N=4000, K=640)
    const int N = 4000, K = 640, NB = 20;
    std::mt19937 rng(42);
    std::vector<int8_t> w_lut(N * K);
    std::vector<float> w_scale(N * NB);
    std::vector<float> w_f32(N * K);
    for (int n = 0; n < N; ++n) {
        for (int b = 0; b < NB; ++b) {
            int s_idx = 48 + int(rng() % 24);
            float sc = ue4m3_half[s_idx];
            w_scale[n * NB + b] = sc;
            for (int j = 0; j < 32; ++j) {
                int8_t lv = lut[rng() & 15];
                w_lut[n * K + b * 32 + j] = lv;
                w_f32[n * K + b * 32 + j] = float(lv) * sc;
            }
        }
    }

    auto eval = [&](const char * name, const std::vector<float> & x) {
        double sum_ref2 = 0, sum_off_e2 = 0, sum_q8_e2 = 0, sum_2div_e2 = 0, sum_acc_e2 = 0, sum_fast_e2 = 0;
        double dot_fast_ref = 0, sum_fast2 = 0;
        for (int n = 0; n < N; ++n) {
            double y_ref = 0.0, y_q8_ex = 0.0, y_s1 = 0.0;
            float y_off = 0.0f, y_fast = 0.0f;
            for (int b = 0; b < NB; ++b) {
                float a = 0.0f;
                for (int j = 0; j < 32; ++j) {
                    float xv = x[n * K + b * 32 + j];
                    float wv = w_f32[n * K + b * 32 + j];
                    y_ref += double(wv) * double(xv);
                    y_off = y_off + wv * xv;
                    a = std::fmax(a, std::fabs(xv));
                }
                float inv = a > 0.0f ? 127.0f / a : 0.0f;
                float d = a > 0.0f ? 1.0f / inv : 0.0f;
                int32_t z = 0;
                for (int j = 0; j < 32; ++j) {
                    float xv = x[n * K + b * 32 + j];
                    int8_t q = a > 0.0f ? int8_t(std::roundf(xv * inv)) : 0;
                    z += int32_t(w_lut[n * K + b * 32 + j]) * int32_t(q);
                }
                float ws = w_scale[n * NB + b];
                y_q8_ex += double(z) * double(ws) * (double(a) / 127.0);
                y_s1 += double(z) * double(ws) * double(d);
                volatile float prod1 = float(z) * ws;
                volatile float prod2 = prod1 * d;
                y_fast = y_fast + prod2;
            }
            double yf = double(y_fast);
            sum_ref2 += y_ref * y_ref;
            sum_off_e2 += (double(y_off) - y_ref) * (double(y_off) - y_ref);
            sum_q8_e2 += (y_q8_ex - y_ref) * (y_q8_ex - y_ref);
            sum_2div_e2 += (y_s1 - y_q8_ex) * (y_s1 - y_q8_ex);
            sum_acc_e2 += (yf - y_s1) * (yf - y_s1);
            sum_fast_e2 += (yf - y_ref) * (yf - y_ref);
            dot_fast_ref += yf * y_ref;
            sum_fast2 += yf * yf;
        }
        double r_ref = std::sqrt(sum_ref2 / N);
        double cos_f = dot_fast_ref / (std::sqrt(sum_fast2) * std::sqrt(sum_ref2));
        std::printf("[6] %-28s | OFF=%.2e | Q8=%.4e | 2div=%.2e | acc=%.2e | FAST=%.4e (cos=%.8f)\n",
            name,
            std::sqrt(sum_off_e2 / N) / r_ref,
            std::sqrt(sum_q8_e2 / N) / r_ref,
            std::sqrt(sum_2div_e2 / N) / r_ref,
            std::sqrt(sum_acc_e2 / N) / r_ref,
            std::sqrt(sum_fast_e2 / N) / r_ref,
            cos_f);
    };

    std::uniform_real_distribution<float> uni(-1.0f, 1.0f);
    std::normal_distribution<float> norm(0.0f, 1.0f);
    std::vector<float> x(N * K);

    for (auto & v : x) v = uni(rng);
    eval("Uniform[-1,1] (F1-like)", x);

    for (auto & v : x) v = norm(rng);
    eval("Normal(0,1)", x);

    // Heavy-tail (normal / sqrt(chi2(3)/3))
    std::gamma_distribution<float> gam(1.5f, 2.0f);
    for (auto & v : x) v = norm(rng) / std::sqrt(gam(rng) / 3.0f);
    eval("Student-t(df=3)", x);

    for (auto & v : x) v = norm(rng);
    for (int n = 0; n < N; ++n) for (int b = 0; b < NB; ++b) x[n * K + b * 32] *= 20.0f;
    eval("Normal + 1x 20x-outlier/32", x);

    for (auto & v : x) v = norm(rng);
    for (int n = 0; n < N; ++n) for (int b = 0; b < NB; ++b) x[n * K + b * 32] *= 100.0f;
    eval("Normal + 1x 100x-outlier/32", x);

    return 0;
}
