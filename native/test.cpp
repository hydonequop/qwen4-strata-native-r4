#include "r4.hpp"
#include <cassert>
#include <numeric>
#include <random>
#define CHECK(cond) do{ if(!(cond)){std::fprintf(stderr,"failed line %d: %s\n",__LINE__,#cond);return 1;} }while(0)
int main(){
    std::mt19937 rng(20261229);
    int cases=0;
    for(int n:{24,257,8192,131072,262144,524288,1048576}){
        R4Copy s;
        std::vector<int32_t> history(n);
        for(auto& t:history)t=int(rng()%248320);
        auto original=history;
#ifdef R4_ANCHOR
        s.set_prompt_size(n);
        constexpr int span=12;
#else
        constexpr int span=10;
#endif
        for(int turn=0;turn<80;turn++){
            int start=rng()%(n-(span+7));
            history.insert(history.end(),original.begin()+start,original.begin()+start+span);
            s.prepare(history,8);
            int m=0;
            bool used=false;
            int32_t buf[9]={-1,0,0,0,0,0,0,0,-1};
            int first=original[start+span];
            CHECK(s.choose(3,8,first+1,buf+1,m,used)==3 && !used);
            CHECK(s.choose(3,3,first,buf+1,m,used)==3 && !used);
            int rows=s.choose(3,8,first,buf+1,m,used);
            CHECK(buf[0]==-1 && buf[8]==-1);
            if(turn==0){
                CHECK(used && m>=10 && rows==8);
                for(int j=1;j<rows;++j)CHECK(buf[j]==original[start+span-1+j]);
            }
            // A prior committed edit can be a more recent match than the initial prompt.
            if(!used){CHECK(rows==3); continue;}
            CHECK(m>=6 && rows<=8 && rows>=4 && buf[1]==first);
            std::vector<int32_t> witness(history.end()-m,history.end());
            witness.insert(witness.end(),buf+1,buf+rows);
            CHECK(std::search(history.begin(),history.end(),witness.begin(),witness.end())!=history.end());
            int accepted=turn%rows;
            s.observe(rows,accepted,used,30,5,7);
            history.insert(history.end(),buf+1,buf+1+accepted);
            history.push_back(248320+turn);
            s.prepare(history,8);
            used=false;
            CHECK(s.choose(3,8,first,buf+1,m,used)==3 && !used);
            ++cases;
        }
    }
    std::printf("%d exact-match, bounds and rollback cases passed; history up to 1048576+ tokens\n",cases);
}
