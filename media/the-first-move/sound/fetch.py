# fetch.py: the instruments (VSCO 2 Community Edition, CC0; Salamander Grand Piano, CC BY 3.0) and two church impulse responses by Lars Palo. Needs bsdtar.
import json,os,urllib.parse,urllib.request,subprocess
from concurrent.futures import ThreadPoolExecutor as P
os.makedirs('/work/smp',exist_ok=True);os.chdir('/work/smp');tree=lambda repo,ref:json.load(urllib.request.urlopen(f'https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1',timeout=60))['tree']
W=['Keys/Organ/Loud/','Keys/Organ/Quiet/','Keys/Organ/Rode_Blower','Strings/Violin Section/susVib/','Strings/Viola Section/susvib/','Strings/Cello Section/susvib/','Strings/Solo Contrabass/SusVib/','Strings/Violin Section/Trem/','Strings/Viola Section/trem/','Strings/Cello Section/trem/','Strings/Cello Section/spic/','Strings/Viola Section/spic/','Strings/Violin Section/Spic/','Strings/Solo Contrabass/Spic/','Strings/Harp/','Percussion/Glock/','Percussion/Marimba/','Percussion/Timpani/','VSCO 1 Percussion/varMetal/Gong/','VSCO 1 Percussion/drums/bass/','VSCO 1 Percussion/varMetal/Cymbals/susp/','Brass/F Horn/sus/','Brass/Tenor Trombone/sus/','Brass/Tuba/sus/','Brass/Trumpet/sus/','LICENSE']
J=[('vsco',x['path'],'https://raw.githubusercontent.com/sgossner/VSCO-2-CE/SFZ/') for x in tree('sgossner/VSCO-2-CE','SFZ') if x['type']=='blob' and any(x['path'].startswith(w) for w in W) and not x['path'].endswith('.rar')]
S=[x['path'] for x in tree('sfzinstruments/SalamanderGrandPiano','master') if x['type']=='blob']
J+=[('sal',p,'https://raw.githubusercontent.com/sfzinstruments/SalamanderGrandPiano/master/') for p in S if '/' not in p or any(p.lower().endswith(f'v{v}.{e}') for v in (2,4,6,9,12) for e in ('wav','flac','ogg'))]
def go(j):
    k,p,b=j;o=f'{k}/{p}';os.makedirs(os.path.dirname(o),exist_ok=True)
    if os.path.exists(o) and os.path.getsize(o)>0:return 1
    for i in range(4):
        try:
            d=urllib.request.urlopen(b+urllib.parse.quote(p),timeout=60).read();open(o,'wb').write(d);return 1
        except Exception as e:r=e
    print('FAIL',p,r);return 0
with P(32) as p:r=list(p.map(go,J))
print(sum(r),'of',len(r))
os.makedirs('ir',exist_ok=True)
for n in('BureaChurchIR','KalvtraskChurchIR'):
    d=urllib.request.urlopen(urllib.request.Request(f'https://familjenpalo.se/sites/default/files/reverbs/{n}.rar',headers={'User-Agent':'Mozilla/5.0'}),timeout=90).read();open(f'ir/{n}.rar','wb').write(d);subprocess.check_call(['bsdtar','-xf',f'{n}.rar'],cwd='ir')
