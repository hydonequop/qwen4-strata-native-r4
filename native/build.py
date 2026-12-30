from pathlib import Path
import sys
import subprocess as sp,re,hashlib,json,shutil
import os
poly=Path(os.environ['POLYSTRATA_ROOT']).resolve()
Path('evidence').mkdir(exist_ok=True)
root=Path(__file__).resolve().parent
arena='--arena' in sys.argv
chunk='--chunk' in sys.argv or arena
agent='--agent' in sys.argv or chunk
guard='--guard' in sys.argv or agent
anchor='--anchor' in sys.argv or guard
out=root/('lab/chunk' if chunk else 'lab/agent' if agent else 'lab/guard' if guard else 'lab/anchor' if anchor else 'lab/bin')
if arena:out=root/'lab/arena'
out.mkdir(exist_ok=True,parents=True)
r3=poly/'diagnostics/native-r3'
b=poly/'build/native-agent-20261214'
cmds=sp.check_output([poly/'src/.venv/Scripts/ninja.exe','-C',b,'-t','commands','strata'],text=True).replace('vendor/native-agent-20261214/engine','diagnostics/native-r3/engine').splitlines()
driver=r3/'engine/src/program/generate.cpp'
src='#include "r4.hpp"\n'+driver.read_text(encoding='utf8')
def patch(marker,replacement):
    global src
    if src.count(marker)!=1:raise RuntimeError(marker)
    src=src.replace(marker,replacement)
patch('S_mtp_wide==3 && S==5 && o.lookup_max_t==0','S_mtp_wide==3 && (S==5 || S==8) && o.lookup_max_t==0')
a='            int64_t produced_n = 0, sfx_windows = 0, sfx_drafts = 0, sfx_ok = 0;'
patch(a,a+'''
            R4Copy r4;
            const bool r4_on = req_temperature<=0 && use_mtp && !req_df2 && !mtp.prob() && !gated_proposal && !pipe &&
                !o.lookup_chain && !o.lookup_max_t && o.suffix_draft > 0 && S_mtp==3 && S_look==8 &&
                S==8 && !spec_cost && req_spec_min_p>0 && !std::getenv("R4_DISABLE");
''')
if anchor:
    patch('            R4Copy r4;', '''            R4Copy r4;
            r4.set_prompt_size((int)ids.size());''')
a='''                    if (o.suffix_draft > 0 && !first_window) {
                        const int k = sfx.propose(S_look - 1, sbuf.data());'''
patch(a,'''                    if (r4_on && !first_window && draft_on && !merged) {
                        T=r4.choose(T,S_look,drafts[0],sbuf.data(),sfx_match,from_sfx);
                    } else '''+a.lstrip())
a='                const GatedDraftLimit draft_limit(mtp, gated_proposal, S_mtp, p + a + 1, o.max_context);'
patch(a,'''                if(r4_on && !eos && draft_on) {
                    r4.prepare(sfx.history(),S_look);
                    mtp.set_chain_rule([&](int i,float prob){
                        return prob>=req_spec_min_p && (i!=0 || !r4.agreed(drafts[0]));
                    });
                }
'''+a)
a='                    const Clock::time_point tw3 = Clock::now();'
patch(a,'''                    if(r4_on)mtp.set_chain_rule({});
'''+a)
a='                    dt_run += msd(tw0, tw1); dt_commit += msd(tw1, tw2); dt_draft += msd(tw2, tw3);'
patch(a,a+'''
                    if(r4_on && timed_round && !merged && !eos)
                        r4.observe(T,a,from_sfx,msd(tw0,tw1),msd(tw1,tw2),msd(tw2,tw3));''')
if guard:
    shutil.copyfile(root/'window.hpp',out/'window.hpp')
    src='#include "window.hpp"\n'+src
    # This build is deliberately restricted to the tested serial geometry.
    a='            const int64_t n = (int64_t) ids.size();'
    patch(a,a+'''
            if(o.kv_resident!=8192 || S!=8 || S_mtp_wide!=3 || o.lookup_max_t || o.lookup_chain ||
               pipe || use_df2 || !use_mtp || o.batch>0) {
                std::printf("ERR R4 guarded profile mismatch\\n");return 1;
            }
            const int r4_prompt_rows=r4_window(n,S,o.kv_resident);
            std::fprintf(stderr,"r4 guarded: prompt=%lld prompt_window=%d resident=%lld\\n",
                (long long)n,r4_prompt_rows,(long long)o.kv_resident);''')
    patch('                    int T = (int) std::min<int64_t>(S, b - q);',
          '                    int T = (int) std::min<int64_t>(r4_prompt_rows, b - q);')
    patch('                if (mt < 2) return -1;',
          '                mt=std::min(mt,r4_prompt_rows);\n                if (mt < 2) return -1;')
    patch('r4.prepare(sfx.history(),S_look);',
          'r4.prepare(sfx.history(),r4_window(p+a+1+S_look,S_look,o.kv_resident));')
    a='                int T_mtp = T;\n                T += chain_n;\n                const bool timed_round = !first_window;'
    patch(a,'''                const int kv_limit=r4_window(p+T,T,o.kv_resident);
                if(T>kv_limit){
                    if(!from_sfx || sfx_pad || merged || chain_n){
                        std::printf("ERR R4 unsafe verify geometry\\n");return 1;
                    }
                    T=kv_limit;
                }
'''+a)
if agent:
    shutil.copyfile(root/'prompt.hpp',out/'prompt.hpp')
    src='#include "prompt.hpp"\n'+src
    a='            const int prompt_limit=via_window ? (int)delta : alias_limit;'
    patch(a,'''            const bool r4_keep = defer_workspace && reread_to<=0 && !sp.embd_rows &&
                mtp_room_slots==0 && !std::getenv("STRATA_LOGPOS") && !std::getenv("R4_DISABLE_PROMPT") &&
                r4_keep_text(read_from,delta,fixed_head,native_head.loaded(),r4_prompt_rows);
            if(r4_keep && !via_window && delta>alias_limit)
                std::fprintf(stderr,"r4 agent: keep head for %lld new after %lld reused\\n",
                    (long long)delta,(long long)read_from);
            const int prompt_limit=(via_window || r4_keep) ? (int)delta : alias_limit;''')
if chunk:
    patch('static constexpr int64_t candidates[] = {2048, 1536, 1024, 512};',
          '''// Fold the long system prefix into a single expert pass when WDDM permits.
            // Retain the existing reserve, fallback geometry and all cache boundaries.
            static constexpr int64_t candidates[] = {3584, 3072, 2560, 2048, 1536, 1024, 512};''')
if arena:
    patch('static constexpr int64_t candidates[] = {3584, 3072, 2560, 2048, 1536, 1024, 512};',
          '''// A live arena pointer would be excluded from free_b. The R3
            // bootstrap frees its initial head, so the pointer test below
            // gives zero credit on this machine. Diagnostic variant only.
            const size_t r4_credit=fixed_head && head_arena.ptr && head_arena.head>=(512ull<<20)
                    && !std::getenv("R4_NO_CREDIT") ? (384ull<<20) : 0;
            std::fprintf(stderr,"r4 arena: free=%zu loan=%zu head=%zu credit=%zu MiB\\n",
                free_b>>20, size_t(borrow_bytes>>20),size_t(head_arena.head>>20),r4_credit>>20);
            static constexpr int64_t candidates[] = {3584, 3328, 3072, 2560, 2048, 1536, 1024, 512};''')
    patch('free_b + borrow_bytes) {\n                    o.prefill_chunk = candidate;',
          'free_b + borrow_bytes + r4_credit) {\n                    o.prefill_chunk = candidate;')
(out/'driver.cpp').write_text(src,encoding='utf8')
shutil.copyfile(root/'r4.hpp',out/'r4.hpp')
line,=[c for c in cmds if c.endswith('/src/program/generate.cpp')]
compile_cmd=line.split(' -MD ')[0]+(' -DR4_ANCHOR' if anchor else '')+' -Wno-deprecated-declarations -c driver.cpp -o driver.obj'
objects=[]
for unit in ('native_head.cpp','prefill.cpp','navi10_unpack.cu','dot_avx2.cpp','native_expert.cpp','ngram.cpp','qsa_select.cu'):
    obj,=(r3/'bin/CMakeFiles').rglob(unit+'.obj')
    objects.append(obj)
link=cmds[-1].split('cd . && ')[1].split(' && cd .')[0].replace('CMakeFiles/strata.dir/src/program/generate.cpp.obj','driver.obj '+' '.join(x.as_posix() for x in objects))
link=re.sub(r'(?<!\S)strata_\w+\.lib\b',lambda m:(r3/'bin'/m.group()).as_posix(),link)
for cmd in (compile_cmd,link):sp.run(cmd,cwd=out,check=True)
files=[driver,*objects,*(r3/'bin').glob('*.lib'),out/'driver.cpp',out/'r4.hpp',out/'strata.exe']
if guard:files.append(out/'window.hpp')
if agent:files.append(out/'prompt.hpp')
manifest='build-chunk' if chunk else 'build-agent' if agent else 'build-guard' if guard else 'build-anchor' if anchor else 'build'
if arena:manifest='build-arena'
(root/'evidence'/(manifest+'.json')).write_text(json.dumps(dict(compile=compile_cmd,link=link,inputs={str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in files}),indent=2))
