# small animation toolkit: C2 splines, easing, looks that blend, spherical camera, shot writer with real shutter motion
import math
from cam import look,sun,fmt,n as unit
def clamp(x,a=0.,b=1.): return a if x<a else b if x>b else x
def ss(a,b,x): t=clamp((x-a)/(b-a));return t*t*(3-2*t)
def sss(a,b,x): t=clamp((x-a)/(b-a));return t*t*t*(t*(6*t-15)+10)
def mix(a,b,k): return [mix(x,y,k) for x,y in zip(a,b)] if isinstance(a,(list,tuple)) else a+(b-a)*k
def cross(a,b): return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
class Spl:   # cubic spline through keys, C2 inside; rests at the ends unless told otherwise
    def __init__(s,keys,v0=0,v1=0):
        s.t=[k[0] for k in keys];Y=[k[1] for k in keys];s.vec=isinstance(Y[0],(list,tuple));Y=Y if s.vec else [[y] for y in Y];s.y=Y;n=len(Y);D=len(Y[0]);s.m=[[0]*D for _ in Y]
        h=[s.t[i+1]-s.t[i] for i in range(n-1)]
        for d in range(D):
            a=[0]*n;b=[1.]*n;c=[0]*n;r=[0]*n
            r[0]=(v0[d] if isinstance(v0,(list,tuple)) else v0) if v0 is not None else 0;r[-1]=(v1[d] if isinstance(v1,(list,tuple)) else v1) if v1 is not None else 0
            if v0 is None: b[0]=2.;c[0]=1.;r[0]=3*(Y[1][d]-Y[0][d])/h[0]
            if v1 is None: b[-1]=2.;a[-1]=1.;r[-1]=3*(Y[-1][d]-Y[-2][d])/h[-1]
            for i in range(1,n-1): a[i]=h[i];b[i]=2*(h[i-1]+h[i]);c[i]=h[i-1];r[i]=3*(h[i]*(Y[i][d]-Y[i-1][d])/h[i-1]+h[i-1]*(Y[i+1][d]-Y[i][d])/h[i])
            for i in range(1,n): w=a[i]/b[i-1];b[i]-=w*c[i-1];r[i]-=w*r[i-1]
            x=r[-1]/b[-1];s.m[-1][d]=x
            for i in range(n-2,-1,-1): x=(r[i]-c[i]*x)/b[i];s.m[i][d]=x
    def __call__(s,t):
        T=s.t;i=0
        if t<=T[0]: v=s.y[0];return list(v) if s.vec else v[0]
        if t>=T[-1]: v=s.y[-1];return list(v) if s.vec else v[0]
        while t>T[i+1]: i+=1
        h=T[i+1]-T[i];u=(t-T[i])/h;a=(1+2*u)*(1-u)**2;b=u*(1-u)**2;c=u*u*(3-2*u);d=u*u*(u-1)
        v=[a*p+b*h*m+c*q+d*h*w for p,m,q,w in zip(s.y[i],s.m[i],s.y[i+1],s.m[i+1])];return v if s.vec else v[0]
class ESpl(Spl):   # same, in log space
    def __init__(s,keys,**k): super().__init__([(t,math.log(v)) for t,v in keys],**k)
    def __call__(s,t): return math.exp(super().__call__(t))
GEO={'hotPow','hotLen','litK','fogD','fogH','fogC','expo','sunCol','skyTop','skyMid','skyHor','fogS','actLen','skyGlow'}
def blend(A,B,k):
    if k<=0:return dict(A)
    if k>=1:return dict(B)
    o={}
    for q in {**A,**B}:
        a,b=A.get(q,B.get(q)),B.get(q,A.get(q))
        if isinstance(a,str): o[q]=a
        elif q=='sunDir': o[q]=unit(mix(a,b,k))
        elif q in GEO:
            g=lambda x,y:math.exp(mix(math.log(max(x,1e-7)),math.log(max(y,1e-7)),k));o[q]=[g(x,y) for x,y in zip(a,b)] if isinstance(a,(list,tuple)) else g(a,b)
        elif q=='maxB': o[q]=max(a,b)
        else: o[q]=mix(a,b,k)
    return o
def orbit(tg,az,el,d):   # camera on a sphere round a target; straight down is fine too
    a,e=math.radians(az),math.radians(el);r=[math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)]
    return dict(co=[tg[i]+d*r[i] for i in range(3)],cf=[-x for x in r],cu=[-math.sin(e)*math.cos(a),-math.sin(e)*math.sin(a),math.cos(e)])
def aim(o,t,roll=0,up=None):
    f=look(o,t);r=unit(cross(f,up or [0,0,1]));u=cross(r,f);q=math.radians(roll);return dict(co=o,cf=f,cu=[u[i]*math.cos(q)+r[i]*math.sin(q) for i in range(3)])
class Clock:   # turns as a function of time from a rate curve; slow turns land like steps, fast ones flow
    def __init__(s,keys,T0,step=.32,dt=1/480,t1=None):
        s.r=ESpl(keys,v0=None,v1=None);s.t0=keys[0][0];s.T0=T0;s.dt=dt;s.p=[0.];n=int(((t1 or keys[-1][0])-s.t0)/dt)+2
        for i in range(n): s.p.append(s.p[-1]+s.r(s.t0+(i+.5)*dt)*dt)
        s.step=step
    def phase(s,t): x=max(0,(t-s.t0)/s.dt);i=min(int(x),len(s.p)-2);return s.p[i]+(s.p[i+1]-s.p[i])*min(1,x-i)
    def smooth(s,t): return s.T0+s.phase(t)
    def __call__(s,t):
        if t<=s.t0:return s.T0
        q=s.phase(t);i=math.floor(q);f=q-i;w=s.step*s.r(t);
        if w>=1: k=clamp((w-1)/3);e=mix(f*f*(3-2*f),f,k)
        else: e=ss(1-w,1,f)   # a slow turn waits, then lands exactly on its tick
        return s.T0+i+e
import os
OV={a.split('=')[0]:(lambda v:v[0] if len(v)==1 else v)([float(x) for x in a.split('=')[1].split(',')]) for a in os.environ.get('OV','').split()}   # quick experiments: OV='hotLen=90 expo=1.5'
def write(path,f,t0,N,fps,base,first=0,shutter=.5):   # N frames; frame i is open around t0+(i+.5)/fps; a turn that has landed is not blurred on into the next one
    out=[];last={};h=shutter/fps/2
    for i in range(N):
        t=t0+(i+.5)/fps;u,k=f(t);k={**base,**k};a,b=f(t-h)[1],f(t+h)[1]
        for q,d in(('co','dco'),('cf','dcf'),('cu','dcu'),('cnO','dcnO')):
            if q in a:k[d]=[y-x for x,y in zip(a[q],b[q])]
        k['dT']=k.pop('dT_',0 if b['T']==k['T'] else b['T']-a['T']);k.update(OV);k['crT']=t;k['crD']=2*h;out.append(f'frame {first+i}');
        if last.get('use')!=u: out.append('use '+u);last['use']=u
        for q,v in k.items():
            if q=='W' or last.get(q)!=v: out.append(f'{q} {fmt(v)}');last[q]=v
    open(path,'w').write('\n'.join(out)+'\n');return N
