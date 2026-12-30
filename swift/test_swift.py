"""Independent code unpacking and integer-dot checks for the Swift CPU bridge."""
import unittest
import ctypes as C
import numpy as np
from pathlib import Path
from swift import fp8
from swift_text import Text,Swift

class Projection(unittest.TestCase):
    def test_embedded_vocabulary(self):
        b=Text(Swift())
        self.assertEqual(b.encode('The capital of France is'),[760,6511,314,9338,369])
        self.assertEqual(b.decode([11751,13]),' Paris.')
        for msg in ['本地推理\n测试 2026。','def f(x):\n    return x+1\n','A🦊e\u0301\r\nB','', '  1234!?']:
            self.assertEqual(b.decode(b.encode(msg)),msg)

    def test_fp8(self):
        self.assertEqual(fp8[126],448)
        self.assertEqual(fp8[56],1)
        self.assertEqual(fp8[1],2**-9)
        self.assertEqual(fp8[184],-1)
        self.assertTrue(np.isnan(fp8[255]))

    def test_dots(self):
        lib=C.CDLL(str(Path('lab/swift.dll').resolve()))
        lib.project.argtypes=[C.c_int]*5+[C.c_void_p]*6
        lib.project.restype=None
        rng=np.random.default_rng(783421)
        for bits,run,rot in [(4,128,1),(4,256,1),(5,256,1),(8,0,1),(8,0,0)]:
            with self.subTest(bits=bits,run=run,rot=rot):
                n,k=512,256
                # +/-127 impulses rotate to an exact pattern, scale = 1.
                x=np.zeros(k,'f4')
                x[[1,132]]=[127,-127]
                a=x.astype('i4')
                if rot:
                    a[:128]=np.where(np.arange(128)&1,-127,127)
                    a[128:]=np.where(np.arange(128)&4,127,-127)
                table=rng.integers(-126,127,65536,dtype='i1')
                col=np.array([1,2],dtype='f4')
                if bits==8:
                    packed=rng.integers(-128,128,(n,k),dtype='i1')
                    w=packed.astype('i4')
                    scale=np.full((n,2),0x3f80,'u2')
                else:
                    code=rng.integers(0,2**bits,(n,k),dtype='u1')
                    planes=np.unpackbits(code[:,:,None],axis=-1,bitorder='little')[:,:,:bits]
                    packed=np.packbits(planes.reshape(n,-1),axis=1,bitorder='little')
                    state=np.zeros((n//run,run,k),dtype='i4')
                    for lag in range(4):
                        state|=np.roll(code.reshape(state.shape).astype('i4'),lag,axis=1)<<(lag*bits)
                    w=table[state.reshape(n,k)&65535].astype('i4')
                    w[:,128:]*=2
                    scale=np.ones(n,'f4')
                y=np.empty(n,'f4')
                lib.project(n,k,bits,run,rot,*[v.ctypes.data for v in (packed,scale,table,col,x,y)])
                np.testing.assert_array_equal(y,w@a)

if __name__=='__main__':unittest.main()
