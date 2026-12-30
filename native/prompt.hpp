#pragma once
#include <cstdint>

// Windows gfx1010 / Haswell only. Keep the head for a text increment when
// verifying it costs less than reloading the output weights plus batched PP.
// Fixed estimates keep request order and noisy clocks out of path selection.
constexpr bool r4_keep_text(int64_t reused,int64_t fresh,bool q8,bool ready,int rows){
    if(!ready || reused<0 || reused>8192 || fresh<=0 || fresh>320 ||
       reused+fresh>8192 || rows!=8) return false;
    const int us_per_row = reused<2048 ? 18500 : 22000;
    const int swap_and_stream = q8 ? 5350000 : 4620000;
    const int per_token = 3200;
    return fresh*us_per_row < swap_and_stream+per_token*fresh;
}
static_assert(r4_keep_text(0,265,true,true,8));
static_assert(r4_keep_text(0,274,false,true,8));
static_assert(!r4_keep_text(0,321,true,true,8));
static_assert(!r4_keep_text(0,200,true,false,8));
static_assert(!r4_keep_text(8100,105,true,true,8));
static_assert(!r4_keep_text(0,190,true,true,3));
