#include <hip/hip_runtime.h>
#include <immintrin.h>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <vector>
#include <cstdlib>
// Q4_K integer sub-products. Each 64 consecutive weights are paired
// into 32 bytes (lo/hi). Keep both sums independent until scaling.
using byte=unsigned char;
struct Pair {int lo,hi;};
__global__ void wave(const byte* __restrict__ w,const int8_t* __restrict__ x,Pair* out,int tiles){
    int t=(blockIdx.x*blockDim.x+threadIdx.x)/32;
    if(t>=tiles)return;
    int lane=threadIdx.x&31;
    int q=w[(t/4)*144+16+(t%4)*32+lane];
    int a=(q&15)*x[t*64+lane], b=(q>>4)*x[t*64+lane+32];
    #pragma unroll
    for(int s=16;s;s>>=1){
        a+=__shfl_down(a,s,32);
        b+=__shfl_down(b,s,32);
    }
    if(!lane)out[t]={a,b};
}
#ifndef __HIP_DEVICE_COMPILE__
static int reduce(__m256i v){
    __m256i a=_mm256_madd_epi16(v,_mm256_set1_epi16(1));
    auto b=_mm_add_epi32(_mm256_extracti128_si256(a,1),_mm256_castsi256_si128(a));
    b=_mm_hadd_epi32(b,b);
    return _mm_cvtsi128_si32(_mm_hadd_epi32(b,b));
}
static Pair haswell(const byte* w,const int8_t* x){
    auto v=_mm256_loadu_si256((const __m256i*)w);
    auto mask=_mm256_set1_epi8(15);
    // Maximum pair magnitude 3840, below maddubs signed saturation.
    return {reduce(_mm256_maddubs_epi16(_mm256_and_si256(v,mask),_mm256_loadu_si256((const __m256i*)x))),
            reduce(_mm256_maddubs_epi16(_mm256_and_si256(_mm256_srli_epi16(v,4),mask),_mm256_loadu_si256((const __m256i*)(x+32))))};
}
#define OK(expr) do { auto rc=(expr); if(rc!=hipSuccess){std::fprintf(stderr,"%s: %s\n",#expr,hipGetErrorString(rc));return 2;} }while(0)
int main(int argc,char** argv){
    if(argc!=3)return 1;
    hipDeviceProp_t gpu{}; OK(hipGetDeviceProperties(&gpu,0));
    if(std::strncmp(gpu.gcnArchName,"gfx1010",7)||gpu.warpSize!=32)return 3;
    constexpr int tiles=16384;
    std::vector<byte> w(tiles*36);
    std::vector<int8_t> x(tiles*64);
    std::vector<Pair> y(tiles);
    auto f=std::fopen(argv[1],"rb");
    if(!f||_fseeki64(f,std::atoll(argv[2]),SEEK_SET)||std::fread(w.data(),1,w.size(),f)!=w.size())return 4;
    std::fclose(f);
    byte* dw;int8_t* dx;Pair* dy;
    OK(hipMalloc(&dw,w.size())); OK(hipMalloc(&dx,x.size()));OK(hipMalloc(&dy,sizeof(Pair)*tiles));
    OK(hipMemcpy(dw,w.data(),w.size(),hipMemcpyHostToDevice));
    for(int test=0;test<3;++test){
        uint32_t rng=57;
        for(auto& z:x){rng=1664525u*rng+1013904223u; z=test==0?-128:test==1?127:int(rng>>24)-128;}
        OK(hipMemcpy(dx,x.data(),x.size(),hipMemcpyHostToDevice));
        wave<<<tiles/4,128>>>(dw,dx,dy,tiles);
        OK(hipGetLastError());
        OK(hipMemcpy(y.data(),dy,sizeof(Pair)*tiles,hipMemcpyDeviceToHost));
        for(int t=0;t<tiles;++t){
            auto q=w.data()+(t/4)*144+16+(t%4)*32;
            auto a=x.data()+64*t;
            int lo=0,hi=0;
            for(int j=0;j<32;++j){lo+=(q[j]&15)*a[j];hi+=(q[j]>>4)*a[j+32];}
            Pair h=haswell(q,a);
            if(lo!=h.lo||lo!=y[t].lo||hi!=h.hi||hi!=y[t].hi){std::fprintf(stderr,"mismatch %d/%d\n",test,t);return 5;}
        }
        std::printf("%s wave%d input=%d integer sums=%d scalar=AVX2=HIP\n",gpu.gcnArchName,gpu.warpSize,test,tiles*2);
    }
    OK(hipFree(dw));OK(hipFree(dx));OK(hipFree(dy));
}
#endif
