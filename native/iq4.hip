// R4 experimental IQ4R-V4 single-vector projection. No inference dispatch.
// Compare directly with the local Apache-2.0 Radiance libref, linked separately.
#include <hip/hip_runtime.h>
#include <cstdint>
using U=uint32_t;
using B=uint8_t;
// Four adjacent output rows share three of the four codes per input column.
// Wave32 processes one 128-column group, four columns per lane.
__device__ static int symbol(U state,U a,U b){
    U z=(state*a+b)&0x3f3f3f3fu;
    U pairs=(z&0xff00ffu)+((z>>8)&0xff00ffu);
    return int((pairs&65535)+(pairs>>16))-126;
}
__global__ void projection(const B* w,const int8_t* x,int* dots,int k,int run,U a,U b){
    int idx=(blockIdx.x*blockDim.x+threadIdx.x)/32, lane=threadIdx.x%32;
    int groups=k/128, g=idx%groups, r=4*(idx/groups);
    int base=r-r%run, j=g*128+4*lane;
    U state[4]={};
    #pragma unroll
    for(int d=-3;d<=3;d++){
        int row=base+((r+d+run)&(run-1));
        auto pack=reinterpret_cast<const uint16_t*>(w)[(row*k+j)/4];
        int dot=0;
        #pragma unroll
        for(int c=0;c<4;c++){
            state[c]=((state[c]<<4)|((pack>>(c*4))&15))&65535;
            if(d>=0)dot+=symbol(state[c],a,b)*int(x[j+c]);
        }
        if(d>=0){
            #pragma unroll
            for(int step=16;step;step/=2)dot+=__shfl_down(dot,step,32);
            if(!lane)dots[(r+d)*groups+g]=dot;
        }
    }
}
#ifndef __HIP_DEVICE_COMPILE__
#include <immintrin.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <algorithm>
#include <vector>
#include "rad_host_trellis.h"
#include "ref_ops.h"
template<class T> using Vec=std::vector<T>;
#define CHECK(e) do{ if(!(e)){std::fprintf(stderr,"failed line %d %s\n",__LINE__,#e);std::exit(2);} }while(0)
#define GPU(e) CHECK((e)==hipSuccess)
// Eight signed integer weights in 32-bit lanes. Sum four masked bytes
// within each dword via two PMADDs.
static __m256i decode(__m256i state,U a,U b){
    auto z=_mm256_add_epi32(_mm256_mullo_epi32(state,_mm256_set1_epi32(a)),_mm256_set1_epi32(b));
    auto pairs=_mm256_maddubs_epi16(_mm256_and_si256(z,_mm256_set1_epi8(63)),_mm256_set1_epi8(1));
    return _mm256_sub_epi32(_mm256_madd_epi16(pairs,_mm256_set1_epi16(1)),_mm256_set1_epi32(126));
}
static void avx(const B* w,const int8_t* x,int* dots,int n,int k,int run,U a,U b){
    for(int start=0;start<n;start+=run)for(int col=0;col<k;col+=128){
        __m256i state[16]={};
        for(int row=-3;row<run;row++){
            auto p=w+(start+(row<0?row+run:row))*(k/2)+col/2;
            auto acc=_mm256_setzero_si256();
            for(int i=0;i<16;i++){
                int packed;
                std::memcpy(&packed,p+4*i,4);
                auto q=_mm256_srlv_epi32(_mm256_set1_epi32(packed),_mm256_setr_epi32(0,4,8,12,16,20,24,28));
                state[i]=_mm256_or_si256(_mm256_and_si256(q,_mm256_set1_epi32(15)),
                    _mm256_and_si256(_mm256_slli_epi32(state[i],4),_mm256_set1_epi32(65535)));
                if(row>=0){
                    auto act=_mm256_cvtepi8_epi32(_mm_loadl_epi64((const __m128i*)(x+col+i*8)));
                    acc=_mm256_add_epi32(acc,_mm256_mullo_epi32(act,decode(state[i],a,b)));
                }
            }
            if(row>=0){
                auto z=_mm_add_epi32(_mm256_castsi256_si128(acc),_mm256_extracti128_si256(acc,1));
                z=_mm_hadd_epi32(z,z);
                dots[(start+row)*(k/128)+col/128]=_mm_cvtsi128_si32(_mm_hadd_epi32(z,z));
            }
        }
    }
}
static void rotate(const float* x,int8_t* q,float* scales,int k){
    for(int g=0;g<k/128;g++){
        float f[128];
        std::memcpy(f,x+g*128,sizeof f);
        for(int h=1;h<128;h*=2)for(int j=0;j<64;j++){
            int i=j+(j/h)*h;
            float hi=f[i+h];
            f[i+h]=f[i]-hi;
            f[i]+=hi;
        }
        float peak=0;
        for(float v:f)peak=std::max(peak,std::fabs(v));
        scales[g]=peak==0?1.0f:peak*(1.f/127);
        float inv=1.f/scales[g];
        for(int i=0;i<128;i++)q[g*128+i]=int8_t(std::nearbyint(std::clamp(f[i]*inv,-127.f,127.f)));
    }
}
static RadTensor tensor(void* p,U dt,int n,int k){
    RadTensor t{p,dt,2,{n,k},{k,1}};
    return t;
}
static Vec<B> join(bool weights,RadEncoding& enc,RadTensor* t){
    int sel[]={0,2,3}, count=weights?3:2;
    if(!weights){sel[0]=1;sel[1]=4;}
    RadPlanesEntry entries[3];
    auto bytes=rad_planes_plan(&enc,sel,t,count,entries);
    CHECK(bytes>0);
    Vec<B> data(bytes);
    if(weights)CHECK(rad_host_trellis::relayout(&enc,sel,t,count,data.data(),bytes)==RAD_OK);
    else CHECK(rad_planes_relayout(&enc,sel,t,count,data.data(),bytes)==RAD_OK);
    return data;
}
int main(int argc,char** argv){
    CHECK(argc==2);
    FILE* file=std::fopen(argv[1],"rb");
    CHECK(file);
    hipDeviceProp_t prop{};
    GPU(hipGetDeviceProperties(&prop,0));
    CHECK(prop.warpSize==32&&!std::strncmp(prop.gcnArchName,"gfx1010",7));
    int n,k,run,count=0;
    long long at[5];
    while(std::scanf("%d%d%d%lld%lld%lld%lld%lld",&n,&k,&run,at,at+1,at+2,at+3,at+4)==8){
        CHECK((n==1024&&k==2048&&run==128)||(n==2048&&k==512&&run==256));
        int groups=k/128;
        Vec<B> codes(n*k/2);
        Vec<int8_t> lut(65536);
        Vec<float> row(n),col(groups);
        U mad[2];
        auto read=[&](int i,void* dst,size_t bytes){
            CHECK(!_fseeki64(file,at[i],SEEK_SET)&&std::fread(dst,1,bytes,file)==bytes);
        };
        read(0,codes.data(),codes.size());read(1,row.data(),n*4);
        read(2,lut.data(),65536);read(3,mad,8);read(4,col.data(),groups*4);
        RadEncoding enc{"trellis","fwht128",5,0,{
            {"codes",19,0,{1,1}},{"scale",RAD_F32,0,{1,0}},
            {"trellis",RAD_I8,1,{run,1},{65536,1}},
            {"trellis.mad",RAD_U32,1,{0,0},{2,1}},
            {"scale.col",RAD_F32,0,{0,128}}}};
        RadTensor wt[]={tensor(codes.data(),19,n,k),tensor(lut.data(),RAD_I8,65536,1),tensor(mad,RAD_U32,2,1)};
        RadTensor st[]={tensor(row.data(),RAD_F32,n,1),tensor(col.data(),RAD_F32,1,groups)};
        auto weights=join(true,enc,wt),scales=join(false,enc,st);
        Vec<float> input(k),ref_scale(groups),scale(groups),gold(n);
        Vec<int8_t> x(k),ref_x(k);
        Vec<int> cpu(n*groups),gpu(n*groups);
        RadParam p[]={RAD_INT("group",128),RAD_INT("n",k),RAD_INT("K",k),RAD_INT("N",n),RAD_STR("dtype","i8a8h")};
        RadTensor qt[]={tensor(input.data(),RAD_F32,1,k),tensor(ref_x.data(),RAD_I8,1,k),tensor(ref_scale.data(),RAD_F32,1,groups)};
        RadTensor mt[]={qt[1],qt[2],tensor(weights.data(),rad_host_trellis::kCodes,n,k),
            tensor(scales.data(),RAD_F32,n,k),tensor(gold.data(),RAD_F32,1,n)};
        RadArgs qa{qt,3,p,5},ma{mt,5,p,5};
        B* dw;int8_t* dx;int* dy;
        GPU(hipMalloc(&dw,codes.size()));GPU(hipMalloc(&dx,k));GPU(hipMalloc(&dy,cpu.size()*4));
        GPU(hipMemcpy(dw,codes.data(),codes.size(),hipMemcpyHostToDevice));
        for(int test=0;test<3;test++){
            U seed=872u+count;
            for(int i=0;i<k;i++){
                seed=seed*1664525u+1013904223u;
                input[i]=test==0?0.f:test==1?float((i%128==0)?(i?1:-1):0):float(int(seed>>12)-524288)/31713.f;
            }
            CHECK(ref_had_quant_act_i8g(&qa,{})==RAD_OK);
            rotate(input.data(),x.data(),scale.data(),k);
            CHECK(x==ref_x&&scale==ref_scale);
            CHECK(ref_gemm_nt_q(&ma,{})==RAD_OK);
            U a=mad[0]&0xffffffu,b=mad[1];
            avx(codes.data(),x.data(),cpu.data(),n,k,run,a,b);
            GPU(hipMemcpy(dx,x.data(),k,hipMemcpyHostToDevice));
            projection<<<n*groups/16,128>>>(dw,dx,dy,k,run,a,b);
            GPU(hipGetLastError());
            GPU(hipMemcpy(gpu.data(),dy,cpu.size()*4,hipMemcpyDeviceToHost));
            CHECK(cpu==gpu);
            int nonzero=0;
            for(int r=0;r<n;r++){
                float y=0;
                for(int g=0;g<groups;g++)y+=float(gpu[r*groups+g])*scale[g]*(row[r]*col[g]);
                CHECK(std::isfinite(y)&&std::memcmp(&y,&gold[r],4)==0);
                nonzero+=y!=0.f;
            }
            CHECK(test==0?nonzero==0:nonzero>0);
        }
        GPU(hipFree(dw));GPU(hipFree(dx));GPU(hipFree(dy));
        std::printf("%s matrix=%d n=%d k=%d run=%d AVX2=HIP dots=%d host_scaled=libref fp32=%d\n",
            prop.gcnArchName,count,n,k,run,3*n*groups,3*n);
        ++count;
    }
    std::fclose(file);
    CHECK(count>0);
}
#endif
