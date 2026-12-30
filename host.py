"""Launch the measured configuration of this local machine from its own folder."""
import argparse,getpass,hashlib,json,os,socket,subprocess as sp,sys,time
from pathlib import Path
import psutil

root=Path(__file__).resolve().parent
def read(f):return json.loads((root/f).read_text(encoding='utf8'))
def digest(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    opts=parser.parse_args()
    release=read('manifest.json')
    for path,checksum in release['files'].items():
        if digest(root/path)!=checksum:raise SystemExit('Bundle file has changed: '+path)
    cfg=read('profile.json')
    if cfg['host']!='127.0.0.1' or cfg['port']!=18098:raise SystemExit('Expected local port 18098')
    args=cfg['args']
    def arg(k):return args[args.index('--'+k)+1]
    server=Path(release['server'])
    if digest(server)!=release['server_sha256']:raise SystemExit('The installed API server changed. Recheck compatibility before using the snapshot.')
    paths=[arg(k) for k in ['native','native-dense-gguf','ple-gguf','pack','mtp']]
    if 'vision' in cfg:paths.extend(cfg['vision'][k] for k in ('exe','model','mmproj'))
    for path in paths+[cfg['tokenizer'],*cfg['lib_dirs']]:
        if not Path(path).exists():raise SystemExit('Missing '+str(path))
    cfg['exe']=str(root/'strata.exe')
    print(release['sample'],cfg['model_name'],'http://127.0.0.1:18098/v1',flush=True)
    if opts.check:return 0
    if any((p.info['name'] or '').lower() in ('strata.exe','radiance-qwen4.exe','strata-poly.exe') for p in psutil.process_iter(['name'])):
        raise SystemExit('Another local inference engine is running.')
    with socket.socket() as s:
        s.bind(('127.0.0.1',18098))
    key=os.getenv('STRATA_API_KEY') or getpass.getpass('Set a local API key (not saved): ')
    if not key or not key.isascii() or not key.isprintable() or key.strip()!=key:
        raise SystemExit('Use a non-empty ASCII key without leading or trailing spaces.')
    d=root/'runs'/str(time.time_ns())
    d.mkdir(parents=True)
    cfg['log']=str(d/'engine.log')
    (d/'experts.bin').write_bytes((root/'experts.bin').read_bytes())
    args[args.index('--expert-profile')+1]=str(d/'experts.bin')
    path=d/'config.json'
    path.write_text(json.dumps(cfg,indent=2,ensure_ascii=False),encoding='utf8')
    env=dict(os.environ,STRATA_API_KEY=key,PYTHONIOENCODING='utf8',PYTHONDONTWRITEBYTECODE='1')
    env['PATH']=os.pathsep.join(cfg['lib_dirs']+[env['PATH']])
    cmd=[sys.executable,'-B',str(server),'--engine','strata','--config',str(path),'--host','127.0.0.1','--port','18098']
    proc=sp.Popen(cmd,cwd=server.parents[1],env=env)
    try:return proc.wait()
    except KeyboardInterrupt:return proc.wait(timeout=60)
if __name__=='__main__':sys.exit(main())
