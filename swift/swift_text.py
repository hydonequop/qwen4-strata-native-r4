"""Plain UTF-8 continuation only. Use the BPE recipe embedded in Swift's RAD1."""
import argparse,contextlib,struct,sys
import regex
from swift import Swift

class Text:
    def __init__(self,s):
        h=struct.unpack_from('<4sI22Q',s.m)
        pool=s.m[h[8]:h[8]+h[9]].tobytes()
        v=struct.unpack_from('<4I5Q6iIIQQ',s.m,h[18])
        if v[0]!=1 or v[3]!=3 or v[-1] not in (0,1):raise ValueError('unsupported BPE')
        self.direct=s.ids if v[-1] else {}
        steps=[struct.unpack_from('<IIQQq',s.m,v[8]+i*32) for i in range(3)]
        if [(r[0],r[1]) for r in steps]!=[(33,0),(32,0),(64,0)]:raise ValueError('unsupported normalizer')
        at=steps[0][2]
        self.pattern=regex.compile(pool[at:pool.index(b'\0',at)].decode())
        # The first 256 symbols are byte-level BPE's byte alphabet.
        alphabet=[*range(33,127),*range(161,173),*range(174,256)]
        tail=[b for b in range(256) if b not in alphabet]
        self.rev=bytes(alphabet+tail)
        self.fwd=bytes(self.rev.index(i) for i in range(256))
        if s.words[:256]!=[chr(v) for v in alphabet+list(range(256,256+len(tail)))]:raise ValueError('byte alphabet')
        self.dec={c:self.rev[i] for i,c in enumerate(s.words[:256])}
        self.words=s.words
        self.rank={}
        pairs=memoryview(s.m)[v[7]:v[7]+8*v[2]]
        for priority,(a,b) in enumerate(struct.iter_unpack('<II',pairs)):
            self.rank[(a,b)]=(priority,s.ids[self.words[a]+self.words[b]])
        self.end={248044,248046}

    def encode(self,text):
        out=[]
        pos=0
        for match in self.pattern.finditer(text):
            if match.start()!=pos:raise ValueError('unmatched text')
            pos=match.end()
            ids=list(match[0].encode().translate(self.fwd))
            exact=self.direct.get(''.join(self.words[i] for i in ids))
            if exact is not None:
                out.append(exact)
                continue
            while len(ids)>1:
                best=min(((self.rank[pair][0],i,self.rank[pair][1]) for i,pair in
                        enumerate(zip(ids,ids[1:])) if pair in self.rank),default=None)
                if not best:break
                _,i,y=best
                ids[i:i+2]=[y]
            out.extend(ids)
        if pos!=len(text):raise ValueError('incomplete split')
        return out

    def decode(self,tokens):
        return bytes(self.dec[ch] for i in tokens for ch in self.words[i]).decode(errors='replace')

def complete(s,bpe,prompt,n):
    ids=bpe.encode(prompt)
    if not ids or n<1 or len(ids)+n>2048:raise ValueError('Expected a non-empty short prompt and up to 2048 total tokens')
    if s.history:raise ValueError('Use a new Swift instance for a new sequence')
    for token in ids:pred=s.step(token)
    out=[]
    for step in range(n):
        if pred in bpe.end:break
        out.append(pred)
        if step+1<n:pred=s.step(pred)
    return bpe.decode(out)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('prompt')
    parser.add_argument('-n',type=int,default=2)
    parser.add_argument('--tokens',action='store_true')
    args=parser.parse_args()
    s=Swift()
    bpe=Text(s)
    if args.tokens:print(bpe.encode(args.prompt))
    else:
        with contextlib.redirect_stdout(sys.stderr):
            result=complete(s,bpe,args.prompt,args.n)
        print(result)
