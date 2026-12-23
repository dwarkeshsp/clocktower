# little helpers for writing frames.txt
import math
def n(v):
    l=math.sqrt(sum(a*a for a in v));return [a/l for a in v]
def look(o,t): return n([t[i]-o[i] for i in range(3)])
def sun(az,el): a,e=math.radians(az),math.radians(el);return [math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)]
def fmt(v): return ' '.join('%.6g'%x for x in v) if isinstance(v,(list,tuple)) else (v if isinstance(v,str) else '%.8g'%v)
class Film:
    def __init__(s): s.out=[];s.last={}
    def frame(s,uni=None,**k):
        s.out.append('frame');
        if uni: s.out.append('use '+uni)
        for a,b in k.items():
            if s.last.get(a)!=b: s.out.append(f'{a} {fmt(b)}');s.last[a]=b
    def save(s,p): open(p,'w').write('\n'.join(s.out)+'\n')
