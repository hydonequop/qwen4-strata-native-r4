"""Portable Windows/gfx1010 launcher. Never writes into the model directory."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, socket, msvcrt

APP = Path(__file__).resolve().parent
ROOT = APP.parent
MODELS = ROOT / 'models'
CACHE = ROOT / 'cache'
BIN = APP / 'rocm' / 'bin'
SERVER = APP / 'terminal' / 'serve' / 'server.py'
PY = [sys.executable,'-B','-X','utf8','-u']
def read(p): return json.loads(p.read_text(encoding='utf8'))
def write(p, obj):
    temp=p.with_suffix('.new')
    temp.write_text(json.dumps(obj,indent=2),encoding='utf8')
    temp.replace(p)
def check_models():
    info=read(APP/'models.json')
    paths=[MODELS/n for n in info if not n.startswith('mmproj') or (MODELS/n).is_file()]
    missing=[p.name for p in paths if not p.is_file()]
    if missing: raise ValueError('缺少模型 / Missing files. See models\\Download.txt\n'+'\n'.join(missing))
    state=CACHE/'verified.json'
    known=read(state) if state.exists() else {}
    for p in paths:
        ref=info[p.name]
        st=p.stat()
        if st.st_size!=ref['size']:raise ValueError('Incomplete / 大小不匹配 '+p.name)
        sig=[st.st_size,st.st_mtime_ns,st.st_ino,ref['sha256']]
        if known.get(p.name)==sig:continue
        print('校验 / SHA-256',p.name,flush=True)
        h=hashlib.sha256()
        with p.open('rb') as src:
            for i,chunk in enumerate(iter(lambda:src.read(4*1024**2),b'')):
                h.update(chunk)
                if i%256==255:print('  %d%%'%(src.tell()*100//st.st_size),flush=True)
        if h.hexdigest()!=ref['sha256']:raise ValueError('Wrong SHA-256 / 请重新下载 '+p.name)
        known[p.name]=sig
        write(state,known)
    return (next(p for p in paths if x in p.name) for x in ('00001-of','00002-of','mtp-'))
def prepare():
    first,ple,mtp=check_models()
    head=CACHE/'trunk.gguf'
    pack=CACHE/'pack'
    draft=CACHE/'mtp'
    def convert(script,src,dst,expected,gb,*options):
        mark=CACHE/(script+'.json')
        if mark.exists() and all(p.is_file() and p.stat().st_size==n for p,n in
                                 [(CACHE/k,v) for k,v in read(mark).items()]) and all(x.is_file() for x in expected):
            return
        if shutil.disk_usage(CACHE).free < gb*2**30:raise ValueError(f'Not enough free space / 需要 {gb} GiB 可用空间')
        print('准备模型 / Preparing',script,flush=True)
        partial=CACHE/('new-'+dst.name)
        if partial.exists():partial.rename(CACHE/('incomplete-'+str(os.urandom(6).hex())))
        cmd=[*PY,APP/'terminal/tools'/(script+'.py'),'--gguf',src,'--out',partial,*options]
        with subprocess.Popen(cmd) as proc:
            while True:
                try:
                    code=proc.wait(timeout=10)
                    break
                except subprocess.TimeoutExpired:
                    if partial.is_file():
                        print(f'  已写入 / Written {partial.stat().st_size/1e9:.2f} GB',flush=True)
            if code:raise RuntimeError(f'{script} failed (exit {code}). See the error above.')
        if dst == head and partial.stat().st_size != 21377588288:
            raise ValueError('Unexpected trunk size. Verify the model files.')
        if dst.exists():dst.rename(CACHE/('previous-'+os.urandom(6).hex()))
        partial.rename(dst)
        write(mark,{str(p.relative_to(CACHE)):p.stat().st_size for p in expected})
    convert('qwen4_split_gguf',first,head,[head],25,'--all-shards')
    convert('iq_pack',head,pack,[pack/f for f in ['dense.bin','index.txt','native_experts.txt','tokenizer/tokenizer.json','tokenizer/merges.txt','tokenizer/vocab.json','tokenizer/chat_template.jinja']],3,'--compat-bf16')
    convert('qwen4_mtp_rt',mtp,draft,[draft/f for f in ['dense.bin','dense.txt','experts.bin','experts.txt']],2,'--experts','native')
    return head,pack,ple,draft
def launch(port,ctx):
    head,pack,ple,draft=prepare()
    cfg=read(APP/'defaults.json')
    args=cfg['args']
    experts=CACHE/'experts.bin'
    shutil.copyfile(APP/'experts.bin',experts)
    for k,v in {'pack':pack,'native':head,'native-dense-gguf':head,'ple-gguf':ple,
                'expert-profile':experts,'mtp':draft,'max-context':ctx,
                'pool-workers':min(9,max(1,(os.cpu_count() or 4)//2-1))}.items():
        args[args.index('--'+k)+1]=str(v)
    cfg.update(exe=str(BIN/'strata.exe'),tokenizer=str(pack/'tokenizer'),model_name='r4-stock',
               display_name='Qwen4 - STRATA Native R4',host='127.0.0.1',port=port,parallel=1,
               open_browser=True,log=str(CACHE/'engine.log'),lib_dirs=[str(BIN)])
    mm=MODELS/'mmproj-Qwen4-35B-A3B-Q8_0.gguf'
    if mm.is_file():
        cfg['vision']=dict(exe=str(BIN/'strata-vision-qwen4.exe'),model=str(head),mmproj=str(mm),
                           elastic=True,gpu=False,threads=8,max_tokens=300)
    conf=CACHE/'runtime.json'
    write(conf,cfg)
    print(f'引擎加载中 / Loading Qwen4 | {ctx} tokens | http://127.0.0.1:{port}/ | Ctrl+C to stop',flush=True)
    cmd=[*PY,SERVER,'--engine','strata','--config',conf,'--host','127.0.0.1','--port',str(port)]
    if not os.getenv('R4_NO_BROWSER'):cmd.append('--open')
    return subprocess.call(cmd,cwd=SERVER.parents[1])
def main():
    print('Qwen4 · STRATA Native R4  |  Windows x64 · gfx1010 · AVX2',flush=True)
    CACHE.mkdir(exist_ok=True)
    port=int(os.getenv('R4_PORT','8095'))
    if not 1<=port<=65535:raise ValueError('Bad R4_PORT')
    ctx=int(os.getenv('R4_CONTEXT','131072'))
    if ctx not in (32768,65536,131072,262144):raise ValueError('Invalid R4_CONTEXT')
    os.environ['PATH']=str(BIN)+os.pathsep+os.environ['PATH']
    os.environ['OPENBLAS_NUM_THREADS']='2'
    os.environ.pop('POLYSTRATA_MANAGER_TOKEN',None)
    os.environ['PYTHONUTF8']='1'
    for k in ['HIP_PATH','ROCM_PATH','ROCBLAS_TENSILE_LIBPATH','HIPBLASLT_TENSILE_LIBPATH']:
        os.environ.pop(k,None)
    with (CACHE/'run.lock').open('a+b') as lock:
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise ValueError('R4 已运行 / Already running')
        with socket.socket() as sock:
            try:sock.bind(('127.0.0.1',port))
            except OSError:raise ValueError(f'端口被占用 / Port {port} in use. Set R4_PORT.')
        return launch(port,ctx)
if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:sys.exit(0)
    except Exception as e:
        print('启动失败 / Failed:',e,flush=True)
        sys.exit(1)

