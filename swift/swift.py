"""Swift RAD1 text-only, short-sequence reference path for this one checkpoint.

Read-only memory mapping. Only referenced PLE rows and top-8 expert pairs
are evaluated. No draft model, weight conversion, or external tokenizer.
"""
import os
os.environ['OPENBLAS_NUM_THREADS']='2'
import ctypes as C, json, struct, time, sys, hashlib, subprocess, csv
from pathlib import Path
from collections import deque
import numpy as np
from rad import scan

model=Path(os.environ.get('SWIFT_RAD','swift.rad'))
def sigmoid(x):return 1/(1+np.exp(-np.clip(x,-70,70)))
def silu(x):return x*sigmoid(x)
def norm(x,w,offset=1):
    return x*(1/np.sqrt(np.mean(x*x,axis=-1,keepdims=True)+1e-6))*(offset+w.reshape(x.shape[-1] if w.size==x.shape[-1] else x.shape))
def bf(a):return (a.astype('u4')<<16).view('f4')
def fp8_table():
    i=np.arange(256)
    e=(i>>3)&15
    table=np.where(i&128,-1,1).astype('f4')*np.ldexp(((i&7)+8*(e!=0)).astype('f4'),np.maximum(1,e)-10)
    table[[127,255]]=np.nan
    return table
fp8=fp8_table()

class Swift:
    def __init__(self):
        self.weights={}
        def visit(key,l,e,n,k,f,planes):
            assert key not in self.weights
            self.weights[key]=(n,k,f,planes)
        desc=scan(model,visit)
        assert desc['architecture']=='qwen4exp' and desc['size']==42790420480 and desc['entries']==21685
        self.m=np.memmap(model,mode='r',dtype='u1')
        self.used=set()
        self.lib=C.CDLL(str(Path('lab/swift.dll').resolve()))
        self.lib.project.argtypes=[C.c_int]*5+[C.c_void_p]*6
        self.lib.project.restype=None
        self.conv={}
        self.gdn={}
        self.kv={}
        self.history=[]
        self.ple=deque(maxlen=10)
        h=struct.unpack_from('<4sI22Q',self.m)
        v=struct.unpack_from('<4I5Q6iIIQ',self.m,h[18])
        assert v[0]==1 and v[1]==248077
        pool=self.m[h[8]:h[8]+h[9]].tobytes()
        def word(i):return pool[i:pool.index(b'\0',i)].decode()
        self.words=[word(int(i)) for i in np.frombuffer(self.m,'<u8',v[1],v[4])]
        self.ids={s:i for i,s in enumerate(self.words)}
        self.stats=[]
        self.paged=0
        self.prefetch=C.windll.kernel32.PrefetchVirtualMemory
        self.prefetch.argtypes=[C.c_void_p,C.c_size_t,C.c_void_p,C.c_ulong]
    def warm(self,keys):
        # Pre-touch only the current layer's projected matrices. Do not issue
        # whole-file prefetches for embeddings or the 20 GB n-gram plane.
        spans=[]
        for key in keys:
            _,_,_,planes=self.weights[key+'.weight']
            for off,length in planes.values():
                assert length<520*1024**2
                spans.extend((self.m.ctypes.data+off,length))
        ranges=(C.c_size_t*len(spans))(*spans)
        if self.prefetch(-1,len(spans)//2,ranges,0):self.paged+=1
    def get(self,key):
        if key not in self.weights:key+='.weight'
        self.used.add(key)
        return self.weights[key]
    def view(self,d,role,dtype):
        off,size=d[role]
        return np.frombuffer(self.m,dtype,size//np.dtype(dtype).itemsize,off)
    def plain(self,key):
        n,k,f,d=self.get(key)
        assert f['scheme']=='plain'
        if f['planes'][0][1]==12:return self.view(d,'codes','<i8')
        assert f['planes'][0][1]==3
        return bf(self.view(d,'codes','<u2'))
    def linear(self,key,x):
        n,k,f,d=self.get(key)
        x=np.ascontiguousarray(x,dtype='f4').reshape(-1)
        assert k==len(x) and np.isfinite(x).all(),key
        dtype=f['planes'][0][1]
        if dtype==3:return self.plain(key).reshape(n,k)@x
        if dtype==4:
            block=f['planes'][1][4]
            a=fp8[self.view(d,'codes','u1')].reshape(n,k//block,block)
            scales=self.view(d,'scale','<f4').reshape(n,k//block)
            return (np.einsum('rgi,gi->rg',a,x.reshape(-1,block))*scales).sum(axis=1)
        bits={8:8,19:4,26:5}[dtype]
        run=0 if bits==8 else f['planes'][2][3]
        assert k%128==0 and n*k<2**31 and d['codes'][1]==n*k*bits//8
        if bits==8:
            assert f['planes'][1][1]==3 and d['scale'][1]==n*k//64
        else:
            assert run in (128,256) and n%run==0 and d['trellis'][1]==65536 and d['scale'][1]==n*4 and d['scale.col'][1]==k//32
        def ptr(t):return self.m.ctypes.data+d[t][0] if t in d else None
        y=np.empty(n,'f4')
        self.lib.project(n,k,bits,run,int(f['transform']=='fwht128'),ptr('codes'),ptr('scale'),
                         ptr('trellis'),ptr('scale.col'),x.ctypes.data,y.ctypes.data)
        return y
    def mix(self,h,p):
        a=norm(h,self.plain(p+'norm'))
        gate=sigmoid(self.linear(p+'up',silu(self.linear(p+'down',a)/4)))
        x=(a*gate.reshape(4,-1)).mean(axis=0)
        inj=None if p=='output_hc_' else 2*sigmoid(self.linear(p+'inject',a)/4)[:,None]
        return x,inj
    def embed_ple(self,h):
        p='blk.1.ple_'
        mult=self.plain(p+'mult')
        vocab=self.plain(p+'vocab_sizes')
        offsets=self.plain(p+'offsets')
        ids=[]
        mixed=0
        pad=False
        for j,a in enumerate(mult):
            t=248044 if pad or len(self.history)<=j else self.history[-1-j]
            pad=t==248044
            mixed^=int(a)*t
            if j:
                for i in range(8*j-8,8*j):ids.append(int(offsets[i])+mixed%int(vocab[i]))
        n,k,f,d=self.get(p+'ngram')
        assert k==128 and len(ids)==16 and min(ids)>=0 and max(ids)<n and d['codes'][1]==n*k
        rows=self.view(d,'codes','u1').reshape(n,k)[ids]
        e=fp8[rows].reshape(-1)*bf(self.view(d,'scale','u2'))[0]
        key=self.linear(p+'key',e).reshape(4,-1)
        q=norm(h,self.plain(p+'norm_query'))
        score=(norm(key,self.plain(p+'norm_key'))*q).sum(1)/np.float32(2048**.5)
        g=sigmoid(np.sign(score)*np.sqrt(np.maximum(1e-6,abs(score))))
        v=g[:,None]*self.linear(p+'value',e)
        self.ple.append(norm(v,self.plain(p+'norm_conv')))
        w=self.plain(p+'conv').reshape(4,2048,4)
        return h+v+silu(sum(w[:,:,3-j]*self.ple[-1-j*3] for j in range(4) if j*3<len(self.ple)))
    def delta(self,p,x):
        a,b=np.split(self.linear(p+'ssm_ab',x),2)
        v=self.linear(p+'ssm_inz',x)
        queue=self.conv.setdefault(p,deque(maxlen=4))
        queue.append(v[:8192])
        w=self.plain(p+'ssm_conv1d').reshape(8192,4)
        conv=silu(sum(w[:,-1-j]*z for j,z in enumerate(reversed(queue))))
        q,k,val=np.split(conv,[2048,4096])
        def unit(t):
            t=t.reshape(16,128)
            return np.repeat(t/np.sqrt((t*t).sum(1,keepdims=True)+1e-6),2,axis=0)
        q,k=unit(q),unit(k)
        if p not in self.gdn:self.gdn[p]=np.zeros((32,128,128),'f4')
        s=self.gdn[p]
        decay=-np.exp(self.plain(p+'ssm_a_log'))*np.logaddexp(0,a+self.plain(p+'ssm_dt.bias'))
        s*=np.exp(decay)[:,None,None]
        u=sigmoid(b)[:,None]*(val.reshape(32,128)-np.einsum('hij,hj->hi',s,k))
        s+=u[:,:,None]*k[:,None,:]
        y=np.einsum('hij,hj->hi',s,q)*np.float32(128**-.5)
        z=norm(y,self.plain(p+'ssm_norm'),0)*sigmoid(v[8192:].reshape(32,128))
        return self.linear(p+'ssm_out',z)
    def attention(self,p,x):
        # Short probe below the 2048 budget. Every causal position is visible.
        assert len(self.history)<=2048
        q,g=np.split(self.linear(p+'attn_qg',x).reshape(16,512),2,axis=1)
        k=self.linear(p+'attn_k',x).reshape(2,256)
        v=self.linear(p+'attn_v',x).reshape(2,256)
        theta=(len(self.history)-1)*np.power(1e7,-np.arange(32,dtype='f4')/32)
        def rotate(a):
            u,t=a[:,:32].copy(),a[:,32:64].copy()
            a[:,:32]=u*np.cos(theta)-t*np.sin(theta)
            a[:,32:64]=t*np.cos(theta)+u*np.sin(theta)
            return a
        q=rotate(norm(q,self.plain(p+'attn_q_norm')))
        k=rotate(norm(k,self.plain(p+'attn_k_norm')))
        kv=self.kv.setdefault(p,[])
        kv.append((k,v))
        keys,values=map(np.stack,zip(*kv))
        score=np.einsum('hgd,thd->hgt',q.reshape(2,8,256),keys)/16
        a=np.exp(score-score.max(-1,keepdims=True))
        y=np.einsum('hgt,thd->hgd',a/a.sum(-1,keepdims=True),values)
        return self.linear(p+'attn_output',y.reshape(16,256)*sigmoid(g))
    def moe(self,p,x):
        logits=self.linear(p+'ffn_gate_inp',x)
        top=np.argsort(-logits,kind='stable')[:8]
        self.warm([p+'ffn_'+part+'_exps.'+str(i) for i in top for part in ('gate_up','down')])
        w=np.exp(logits[top]-logits[top[0]])
        def expert(tag):
            gate,value=np.split(self.linear(p+'ffn_gate_up_'+tag,x),2)
            return self.linear(p+'ffn_down_'+tag,silu(gate)*value)
        y=expert('shexp')*sigmoid(self.linear(p+'ffn_gate_shexp',x))
        for idx,a in zip(top,w/w.sum()):y+=a*expert('exps.'+str(idx))
        return y
    def step(self,t):
        start=time.monotonic()
        assert 0<=t<len(self.words)
        self.history.append(t)
        n,k,_,d=self.get('token_embd')
        h=np.tile(bf(self.view(d,'codes','u2').reshape(n,k)[t]),(4,1))
        for i in range(40):
            p=f'blk.{i}.'
            self.warm([p+part for part in ['attn_hc_down','attn_hc_up','ffn_hc_down','ffn_hc_up',
                'ffn_gate_up_shexp','ffn_down_shexp','ffn_gate_inp']+
                (['attn_qg','attn_k','attn_v','attn_output'] if i%4==3 else ['ssm_inz','ssm_out'])])
            if i==1:h=self.embed_ple(h)
            x,inj=self.mix(h,p+'attn_hc_')
            h+=inj*(self.attention(p,x) if i%4==3 else self.delta(p,x))
            x,inj=self.mix(h,p+'ffn_hc_')
            h+=inj*self.moe(p,x)
            if not np.isfinite(h).all():raise ArithmeticError(i)
            if i%10==9:print('layer',i+1,'rms',float(np.sqrt(np.mean(h*h))),flush=True)
        x,_=self.mix(h,'output_hc_')
        self.warm(['output'])
        scores=self.linear('output',x)
        assert np.isfinite(scores).all()
        top=np.argsort(-scores,kind='stable')[:5]
        assert top[0]<len(self.words)
        self.stats.append(dict(token=t,seconds=round(time.monotonic()-start,3),
            top=[(int(i),self.words[i] if i<len(self.words) else None,float(scores[i])) for i in top]))
        print(self.stats[-1],flush=True)
        return int(top[0])
