from pathlib import Path
import math,struct,json,collections,re
def scan(path,visit=None):
    with path.open('rb') as f:
        magic,v,size,arch,name,quant,recipe,created,so,sz,mo,nm,do,n,po,np,eo,ne,vo,vb,pro,npro,base,span=struct.unpack('<4sI22Q',f.read(184))
        if magic!=b'RAD1' or v!=2 or path.stat().st_size!=size or base+span!=size or so+sz>base or sz>256*2**20 or do+136*n>base: raise ValueError('RAD header')
        f.seek(so)
        strings=f.read(sz)
        def s(i):
            end=strings.find(b'\0',i)
            if end<0: raise ValueError('string')
            return strings[i:end].decode()
        # Local Radiance abi/rad_format.h, rad_encoding.h and rad_types.h.
        bits={1:32,2:16,3:16,4:8,5:8,8:8,9:8,10:16,11:32,12:64,13:32,14:8,
              16:4,17:2,18:4,19:4,20:2,21:8,22:1,23:3,24:3,25:5,26:5,27:6,28:6,
              29:7,30:7,31:9,32:10,33:11,34:12,35:6,36:6,37:16}
        if po+np*16>base or eo+568*ne>base or np>8*n or np>4000000 or ne>4096:
            raise ValueError('encoding tables')
        f.seek(po)
        table=f.read(16*np)
        f.seek(eo)
        encodings=[]
        def label(b):return b.split(b'\0',1)[0].decode('ascii')
        for _ in range(ne):
            scheme,transform,count,pad=struct.unpack('<24s24sii',f.read(56))
            if not 1<=count<=8:raise ValueError('plane count')
            parts=[]
            for j in range(8):
                role,dtype,kind,b0,b1,t0,t1=struct.unpack('<24sII4q',f.read(64))
                if j<count:
                    if kind not in [0,1] or dtype not in bits or min(b0,b1)<0:raise ValueError('plane kind')
                    parts.append([label(role),dtype,kind,b0,b1,t0,t1])
            encodings.append(dict(scheme=label(scheme),transform=label(transform),planes=parts,count=0,bytes=0))
        used=bytearray(np)
        ranges=[]
        f.seek(do)
        entries=[]
        for _ in range(n):
            key,q,opt,enc,rank,*tail=struct.unpack('<QQQII6qiiiI5Q',f.read(136))
            layer,expert,slot,planes,first,offset,length=tail[6:13]
            if not(0<rank<=6 and enc<ne and first+planes<=np and base<=offset<=size-length):raise ValueError((s(key),offset,length))
            fmt=encodings[enc]
            if len(fmt['planes'])!=planes or min(tail[:rank])<=0:raise ValueError(s(key))
            fmt['count']+=1
            fmt['bytes']+=length
            rows,cols=math.prod(tail[:rank-1]),tail[rank-1]
            end=offset
            layout={}
            for j,(_,dtype,kind,b0,b1,t0,t1) in enumerate(fmt['planes']):
                at,num=struct.unpack_from('<QQ',table,16*(first+j))
                pr,pc=(t0,t1) if kind else ((rows+b0-1)//b0 if b0 else 1,(cols+b1-1)//b1 if b1 else 1)
                expected=pr*((pc*bits[dtype]+7)//8)
                if used[first+j] or min(pr,pc)<1 or num!=expected or at%256 or at<end or at+num>offset+length:
                    raise ValueError((s(key),j,at,num,expected))
                used[first+j]=1
                end=at+num
                layout[fmt['planes'][j][0]]=(at,num)
            if visit is not None:
                visit(s(key),layer,expert,rows,cols,fmt,layout)
            ranges.append((offset,offset+length))
            entries.append((s(key),s(q),tail[:rank],length,expert))
        ranges.sort()
        if not all(used) or any(a[1]>b[0] for a,b in zip(ranges,ranges[1:])):raise ValueError('plane coverage/overlap')
        counts=collections.Counter(x[1] for x in entries)
        groups={}
        for pattern in ('mtp|nextn','draft|df2|dflash','vision|visual|^v[.]','ngram|per_layer_token|ple','qsa|indexer'):
            group=[x for x in entries if re.search(pattern,x[0],re.I)]
            groups[pattern]=dict(count=len(group),examples=group[:2])
        return dict(file=path.name,size=size,version=v,architecture=s(arch),name=s(name),created=s(created),entries=n,planes_checked=np,encodings=encodings,quantizers=counts,groups=groups,largest=sorted(entries,key=lambda x:-x[3])[:3],last=entries[-2:],experts_bytes=sum(x[3] for x in entries if x[4]>=0))
