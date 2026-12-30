"""Re-link only the experimental native head. Original R3 and Agent files stay in place."""
from pathlib import Path
import hashlib,json,subprocess as sp,shutil
import os
poly=Path(os.environ['POLYSTRATA_ROOT']).resolve()
Path('evidence').mkdir(exist_ok=True)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

root=Path.cwd()
out=root/'lab/hosthead'
out.mkdir(exist_ok=True)
base=json.loads(Path('evidence/build-agent.json').read_text())
for path,h in base['inputs'].items():
    if digest(Path(path))!=h:raise RuntimeError(path)
r3=poly/'diagnostics/native-r3'
original=r3/'engine/src/core/native_head.cpp'
src=original.read_text(encoding='utf8')
def insert(a,b):
    global src
    if src.count(a)!=1:raise ValueError(a)
    src=src.replace(a,b)
insert('namespace strata::core {','#include "head_cache.hpp"\nnamespace strata::core {')
insert('if (initial) {\n        if (cudaFree(weights_)','if (initial) {\n        r4_host.reset();\n        if (cudaFree(weights_)')
insert('auto* dest = (uint8_t*)arena;', '''auto* dest = (uint8_t*)arena;
        const uint8_t* source=r4_host.source(this,shards,p,bytes_);''')
insert('strata::platform::advise_willneed(p+offset,len);','if(source==p) strata::platform::advise_willneed(p+offset,len);')
insert('cudaMemcpy(dest+offset,p+offset,len','cudaMemcpy(dest+offset,source+offset,len')
insert('weights_=arena; arena=nullptr;',r'''if(source!=p && r4_host.hits==1 && std::getenv("R4_CHECK_CACHE")){
            std::vector<uint8_t> part(4u<<20);
            for(size_t i=0;i<bytes_;i+=part.size()){
                const size_t n=std::min<size_t>(part.size(),bytes_-i);
                if(cudaMemcpy(part.data(),dest+i,n,cudaMemcpyDeviceToHost)!=cudaSuccess ||
                   std::memcmp(part.data(),p+i,n)){err="R4 restored head differs from GGUF";return false;}
            }
            std::fprintf(stderr,"r4 host head: device and GGUF match %zu bytes\n",size_t(bytes_));
        }
        weights_=arena; arena=nullptr;''')
(out/'head.cpp').write_text(src,encoding='utf8')
shutil.copyfile('head_cache.hpp',out/'head_cache.hpp')
shutil.copyfile('lab/agent/driver.obj',out/'driver.obj')
b=poly/'build/native-agent-20261214'
cmds=sp.check_output([poly/'src/.venv/Scripts/ninja.exe','-C',b,'-t','commands','strata'],text=True)
line,=[c for c in cmds.splitlines() if c.endswith('/src/core/native_head.cpp')]
compile_cmd=line.split(' -MD ')[0].replace('vendor/native-agent-20261214/engine','diagnostics/native-r3/engine')+' -c head.cpp -o head.obj'
obj,=(r3/'bin/CMakeFiles').rglob('native_head.cpp.obj')
assert base['link'].count(obj.as_posix())==1
link=base['link'].replace(obj.as_posix(),'head.obj')
for cmd in [compile_cmd,link]:sp.run(cmd,cwd=out,check=True)
files=[original,Path('evidence/build-agent.json'),*(out/f for f in ['driver.obj','head.cpp','head_cache.hpp','head.obj','strata.exe'])]
Path('evidence/build-hosthead.json').write_text(json.dumps(dict(compile=compile_cmd,link=link,inputs={str(x):digest(x) for x in files}),indent=2))
