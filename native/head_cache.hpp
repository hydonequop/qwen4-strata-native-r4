#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <vector>
#include <string>
#include <cstdint>

// Single server, one immutable stock Q8_0 head. Own the bytes; never retain
// a pointer into a temporary GGUF mapping or replace the model's file.
struct R4HostHead {
    std::vector<uint8_t> data;
    std::vector<std::string> id;
    const void* owner=nullptr;
    unsigned hits=0;
    void reset(){
        std::vector<uint8_t>().swap(data);
        owner=nullptr;
        hits=0;
    }
    const uint8_t* source(const void* head,const std::vector<std::string>& shards,
                          const uint8_t* src,size_t size){
        MEMORYSTATUSEX m{};
        m.dwLength=sizeof m;
        if(size!=540344320ull || std::getenv("R4_NO_HOST_HEAD") ||
           !GlobalMemoryStatusEx(&m) || m.ullAvailPhys<(2560ull<<20)){
            reset();
            return src;
        }
        if(owner==head && data.size()==size && id==shards){
            ++hits;
            std::fprintf(stderr,"r4 host head: hit %u, %zu bytes\n",hits,size);
            return data.data();
        }
        reset();
        if(m.ullAvailPhys<(3072ull<<20)+size || m.ullAvailPageFile<(2048ull<<20)+size)return src;
        try {
            data.assign(src,src+size);
            id=shards;
            owner=head;
        } catch(const std::bad_alloc&){reset();return src;}
        std::fprintf(stderr,"r4 host head: cached %zu bytes\n",size);
        return data.data();
    }
};
static R4HostHead r4_host;
