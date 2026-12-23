# patterns.py: fetch the pattern collection that comes with Golly (from Debian's package), unpack it into ../pat, and cut out
# the three boards the film builds from it: sieve.pts (the primes), off.pts and on.pts (the two faces of a metapixel).
# Needs gcc, numpy, and lupa (pip install lupa), which runs Golly's own metapixel script.
import ctypes,glob,gzip,hashlib,io,os,shutil,subprocess,tarfile,urllib.request
import numpy as np,lupa
URL='http://deb.debian.org/debian/pool/main/g/golly/golly_3.3-1_amd64.deb';SUM='df87a5f295022ba90e5be333035c70b02129a92c8632ff32e4ae8f1739838e56'
HERE=os.path.dirname(os.path.abspath(__file__));os.chdir(HERE);PAT='../pat';LUA='../pat/lua'

def fetch():                                                    # a .deb is an ar archive with a tar inside
    b=urllib.request.urlopen(URL).read();assert hashlib.sha256(b).hexdigest()==SUM,'not the package this was written for'
    i=8;files={}
    while i<len(b):n=b[i:i+16].decode().strip().rstrip('/');z=int(b[i+48:i+58]);files[n]=b[i+60:i+60+z];i+=60+z+z%2
    t=tarfile.open(fileobj=io.BytesIO(next(v for k,v in files.items() if k.startswith('data.tar'))))
    for m in t:
        for a,o in (('/share/golly/Patterns/',PAT),('/share/golly/Scripts/Lua/',LUA)):
            if m.isfile() and a in m.name and '..' not in m.name:
                f=os.path.join(o,m.name.split(a)[1]);d=t.extractfile(m).read()
                f,d=f.removesuffix('.gz'),gzip.decompress(d) if d[:2]==b'\x1f\x8b' else d
                os.makedirs(os.path.dirname(f),exist_ok=True);open(f,'wb').write(d)

def cells_of(s):                                                # run-length text to a list of squares
    X=Y=n=0;o=[]
    for c in s:
        if c.isdigit():n=n*10+int(c)
        elif c in 'b.':X+=n or 1;n=0
        elif c in 'oA':o+=[(X+k,Y) for k in range(n or 1)];X+=n or 1;n=0
        elif c=='$':Y+=n or 1;X=0;n=0
        elif c=='!':break
    return np.array(o,dtype=np.int64).reshape(-1,2)
subprocess.check_call(['gcc','-O3','-march=native','-fopenmp','-shared','-fPIC','-o','evolve.so','evolve.c']);LIB=ctypes.CDLL('./evolve.so')
def play(b,n):                                                  # n turns of a bitmap
    h,w=b.shape;q=np.packbits(b,axis=1,bitorder='little').copy();LIB.evolve(q.ctypes.data_as(ctypes.c_void_p),w//64,h,n);return np.unpackbits(q,axis=1,bitorder='little')

def sieve():                                                    # keep only the first of the four prime makers, and check what it makes
    t=open(PAT+'/Life/Miscellaneous/four-primers.rle').read();c=cells_of(''.join(l for l in t.splitlines() if l[:1] not in('#','x')));X,Y=c[:,0]-637,c[:,1]-460;m=(Y<0)&(X<-80);X,Y=X[m],Y[m]
    np.stack([X,Y],1).astype(np.int32).tofile('sieve.pts');b=np.zeros((3072,6144),np.uint8);b[Y+2560,X+2800]=1;G=3660;d=play(b,G)[2560-73:2560-64,2800-190:];g=[]
    for x in np.nonzero(d.sum(0))[0]-190:
        if g and x-g[-1][-1]<=3:g[-1].append(x)
        else:g.append([x])
    a=[(q[0]+q[-1])/2 for q in g if 3<=q[-1]-q[0]<=6];x2=a[-1]-(G-120)/2;N=sorted(round((G-2*(x-x2))/60) for x in a);print('ships still flying after',G,'turns:',N)
    assert N==[n for n in range(2,max(N)+1) if all(n%k for k in range(2,int(n**.5)+1))]

def metapixel():                                                # run Golly's metafier.lua with a stand-in for Golly, and keep the two tiles it builds
    lua=lupa.LuaRuntime(unpack_returned_tuples=True);tab=lambda a:lua.table_from([int(v) for v in np.asarray(a).reshape(-1)])
    def cells(t):a=np.array(list(t.values()),dtype=np.int64);return a[:len(a)//2*2].reshape(-1,2)
    def turn(a,x,y,p=1,q=0,r=0,s=1):return np.stack([a[:,0]*p+a[:,1]*q+x,a[:,0]*r+a[:,1]*s+y],1)
    def evolve(t,n):
        a=cells(t);n=int(n)
        if not len(a) or not n:return tab(a)
        k=min(n,900)+4;x0,y0=a.min(0)-k;x1,y1=a.max(0)+k+1;b=np.zeros((y1-y0,(x1-x0+63)//64*64),np.uint8);b[a[:,1]-y0,a[:,0]-x0]=1;y,x=np.nonzero(play(b,n));return tab(np.stack([x+x0,y+y0],1))
    G=dict(os=lambda *a:'Linux',getselrect=lambda *a:lua.table_from([0,0,1,1]),numlayers=lambda *a:1,maxlayers=lambda *a:10,getname=lambda *a:'x',getrule=lambda *a:'B3/S23',getcells=lambda *a:lua.table_from([0,0]),
        parse=lambda s,x=0,y=0,*A:tab(turn(cells_of(s),x,y,*A)),transform=lambda t,*a:tab(turn(cells(t),*map(int,a))),evolve=evolve,join=lambda a,b:tab(np.concatenate([cells(a),cells(b)])),getdir=lambda *a:'/nonexistent/',addlayer=lambda *a:1,millisecs=lambda *a:0)
    g=lua.table()
    for k,v in G.items():g[k]=v
    for k in 'store show new setrule setalgo setlayer putcells fit update setoption setbase setstep step setcell exit note setcursor getcell setpos'.split():g[k]=lambda *a:None
    lua.globals().golly=lambda *a:g;lua.execute("package.preload['gplus']=assert(load([==["+open(LUA+'/gplus/init.lua').read()+"]==]))")
    m=open(LUA+'/metafier.lua').read().replace('\r','').replace('fON:close()','').replace('fOFF:close()','')
    for n in('OFF','ON'):m=m.replace(f'{n}cell = {n}cell + RuleBits',f'{n}cell = {n}cell + RuleBits\nKEEP("{n}",{n}cell)')
    def keep(n,p):a=np.unique(cells(p.array),axis=0);print('metapixel',n,len(a),'squares alight');a.astype(np.int32).tofile(n.lower()+'.pts')
    lua.globals().KEEP=keep;lua.globals().io.open=lambda *a:None;lua.execute(m)

if not os.path.exists(LUA):fetch()
sieve();metapixel()
