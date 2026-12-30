#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <vector>

// Request-local. Entries point only into committed history. All proposed rows
// pass through the original target verifier and its normal commit/rollback.
class R4Copy {
#ifdef R4_ANCHOR
    // Use a prompt-only index for unmodified spans. A six-token match can be
    // identical across many functions whose names or literals differ.
    static constexpr int key=12, ways=8;
#else
    static constexpr int key=6, ways=4;
#endif
    struct Bucket { int pos[ways]{}; };
    std::vector<Bucket> index;
    int boundary=0;
    int indexed=key, cursor=0, next=0, length=0, match=0;
    int32_t copy[7]{};
    double survival=.85, mtp_ms=30, wide_ms=95;
    int taken=0, proposed=0, accepted=0, misses=0, probes=0;
    double verify_ms=0,commit_ms=0,draft_ms=0;
    int windows=0;
    static unsigned hash(const std::vector<int32_t>& h,int end) {
        unsigned x=2166136261u;
        for(int i=end-key;i<end;++i) x=(x^unsigned(h[i]))*16777619u;
        return x^(x>>16);
    }
public:
    void set_prompt_size(int n){boundary=n;}
    void prepare(const std::vector<int32_t>& h,int capacity) {
        length=match=next=0;
        int n=int(h.size());
        if(n<key+7 || capacity<4) return;
#ifdef R4_ANCHOR
        if(!boundary)boundary=n-1; // exclude the first generated token
#endif
        if(index.empty())index.resize(n>=65536 ? 65536:4096);
        auto bucket=[&](int i)->Bucket&{return index[hash(h,i)&(index.size()-1)];};
        const int end=boundary ? boundary : n;
        while(indexed<=end-3) {
            auto& b=bucket(indexed);
            for(int j=ways-1;j>0;--j)b.pos[j]=b.pos[j-1];
            b.pos[0]=indexed++;
        }
        auto consider=[&](int p){
            if(p<key || p>end-3)return;
            int l=0;
            while(l<std::min(48,p) && h[p-1-l]==h[n-1-l])++l;
            if(l>=key && l>match){match=l;next=p;}
        };
        consider(cursor);
        for(int p:bucket(n).pos) consider(p);
        if(!next)return;
        int limit=std::min({capacity-1,7,end-next});
        // Discount ambiguous boilerplate. Probe periodically after poor copies.
        if(match<10 && next!=cursor) limit=std::min(limit,4);
        if((1+limit*survival)*mtp_ms < wide_ms*(.5+limit/14.) && (++probes%8)!=0)return;
        length=limit;
        std::copy_n(h.data()+next,length,copy);
    }
    bool agreed(int32_t first)const{return length>=3 && copy[0]==first;}
    int choose(int rows,int cap,int32_t first,int32_t* out,int& m,bool& use){
        if(!agreed(first)||length+1>cap)return rows;
        std::copy_n(copy,length,out);
        m=match;use=true;
        return length+1;
    }
    void observe(int rows,int ok,bool used,double v,double c,double d) {
        verify_ms+=v;commit_ms+=c;draft_ms+=d; ++windows;
        double cost=v+c+d;
        cursor=0;
        if(used && rows>1){
            ++taken; proposed+=rows-1; accepted+=ok;
            misses+=ok<rows-1;
            survival=.8*survival+.2*ok/(rows-1);
            if(rows==8)wide_ms=.85*wide_ms+.15*cost;
            if(ok==rows-1)cursor=next+rows;
        } else mtp_ms=.9*mtp_ms+.1*cost/(ok+1);
    }
    ~R4Copy(){
        if(windows)std::fprintf(stderr,"r4: windows=%d copy=%d accepted=%d/%d partial=%d run=%.2f commit=%.2f draft=%.2f ms\n",
          windows,taken,accepted,proposed,misses,verify_ms,commit_ms,draft_ms);
    }
};
