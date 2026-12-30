#pragma once
#include <cstdint>
#include <algorithm>
// Single sequence, one aligned QSA page per 4 cells. At most 512 selected
// pages and one unfinished page per row. No assumption of overlap across rows.
constexpr int r4_window(int64_t end, int width, int64_t resident) {
    if(resident<=0 || end<=resident)return width;
    constexpr int bound=(2048/4+1)*4;
    return std::min(width,int(resident/bound));
}
static_assert(r4_window(8192,8,8192)==8);
static_assert(r4_window(8193,8,8192)==3);
static_assert(r4_window(258780,8,8192)==3);
static_assert(r4_window(258780,8,4096)==1);
static_assert(r4_window(258780,8,20480)==8);
static_assert(r4_window(258780,2,8192)==2);
