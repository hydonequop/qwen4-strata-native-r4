// Single-vector RAD1 CPU probes. Caller checks plane ranges and geometry.
#include <algorithm>
#include <cmath>
#include <cstring>
#include <cstdint>
#include <immintrin.h>
#include <vector>
using B=uint8_t;
using I=int8_t;
static float bf(uint16_t b) {
    unsigned bits=unsigned(b)<<16;
    float out;
    std::memcpy(&out,&bits,4);
    return out;
}
static int dot(const I* w,const I* x){
    auto acc=_mm256_setzero_si256();
    for(int j=0;j<128;j+=16){
        auto a=_mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i*)(w+j)));
        auto b=_mm256_cvtepi8_epi16(_mm_loadu_si128((const __m128i*)(x+j)));
        acc=_mm256_add_epi32(acc,_mm256_madd_epi16(a,b));
    }
    auto s=_mm_add_epi32(_mm256_castsi256_si128(acc),_mm256_extracti128_si256(acc,1));
    s=_mm_add_epi32(s,_mm_srli_si128(s,8));
    return _mm_cvtsi128_si32(_mm_add_epi32(s,_mm_srli_si128(s,4)));
}
extern "C" __declspec(dllexport) void project(int n,int k,int bits,int run,int rotate,
    const B* codes,const void* scale,const I* lut,const float* col,const float* input,float* out){
    int groups=k/128;
    std::vector<I> x(k);
    std::vector<float> gains(groups);
    for(int g=0;g<groups;g++){
        float v[128];
        std::memcpy(v,input+128*g,sizeof v);
        if(rotate)for(int h=1;h<128;h*=2)for(int p=0;p<128;p+=h*2)
            for(int i=p;i<p+h;i++){
                float a=v[i],b=v[i+h];
                v[i]=a+b;v[i+h]=a-b;
            }
        float peak=0;
        for(float a:v)peak=std::max(peak,std::abs(a));
        gains[g]=peak==0?1:peak*(1.f/127);
        float inv=1.f/gains[g];
        for(int i=0;i<128;i++)x[g*128+i]=I(std::nearbyint(std::clamp(v[i]*inv,-127.f,127.f)));
    }
    if(bits==8){
        #pragma omp parallel for num_threads(8) schedule(static)
        for(int r=0;r<n;r++){
            float y=0;
            for(int g=0;g<groups;g++)
                y+=float(dot((const I*)codes+r*k+g*128,x.data()+g*128))*gains[g]*bf(((const uint16_t*)scale)[r*groups+g]);
            out[r]=y;
        }
        return;
    }
    // Reconstruct successive 16-bit states in a strip; three preceding symbols
    // at the end of each circular run supply the high bits of the first row.
    #pragma omp parallel for num_threads(8) schedule(static)
    for(int r0=0;r0<n;r0+=run){
        std::fill(out+r0,out+r0+run,0.f);
        for(int g=0;g<groups;g++){
            uint16_t state[128]={};
            I w[128];
            for(int d=-3;d<run;d++){
                int r=r0+(d<0?run+d:d);
                auto src=codes+(r*groups+g)*16*bits;
                for(int i=0;i<128;i+=8){
                    uint64_t u=0;
                    std::memcpy(&u,src+(i/8)*bits,bits);
                    for(int j=i;j<i+8;j++,u>>=bits){
                        state[j]=uint16_t((state[j]<<bits)|(u&((1<<bits)-1)));
                        w[j]=lut[state[j]];
                    }
                }
                if(d>=0)out[r]+=float(dot(w,x.data()+g*128))*gains[g]*(((const float*)scale)[r]*col[g]);
            }
        }
    }
}
