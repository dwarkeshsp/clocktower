# numerals and a few letters as coverage maps, sharp enough for a close-up in 4K
from PIL import Image,ImageDraw,ImageFont
import array,json
D=384;ss=3;f=ImageFont.truetype('ebg.ttf',int(D*ss*.80));out=array.array('f')
for n in range(9):
    im=Image.new('L',(D*ss,D*ss),0);d=ImageDraw.Draw(im);t=str(n);bb=d.textbbox((0,0),t,font=f,features=['lnum']);d.text(((D*ss-(bb[2]-bb[0]))/2-bb[0],(D*ss-(bb[3]-bb[1]))/2-bb[1]),t,font=f,fill=255,features=['lnum']);im=im.resize((D,D),Image.BOX);out.extend(v/255 for v in im.tobytes())
out.tofile(open('digits.f32','wb'))
W,H=384,640;ss=2;f=ImageFont.truetype('ebg.ttf',int(H*ss*1.33))
try:f.set_variation_by_axes([500])
except Exception as e:print(e)
z=ImageDraw.Draw(Image.new('L',(8,8))).textbbox((0,0),'0',font=f,features=['lnum']);top=(H*ss-(z[3]-z[1]))/2-z[1];base=top+z[3]   # every glyph shares the zero's baseline
out=array.array('f');adv={}
for t in '0123456789,turns':
    im=Image.new('L',(W*ss,H*ss),0);d=ImageDraw.Draw(im);b=d.textbbox((0,0),t,font=f,features=['lnum']);d.text(((W*ss-(b[2]-b[0]))/2-b[0],top),t,font=f,fill=255,features=['lnum']);im=im.resize((W,H),Image.BOX);out.extend(v/255 for v in im.tobytes());adv[t]=[round(f.getlength(t,features=['lnum'])/ss/H,4),round((b[2]-b[0])/ss/H,4),round(b[0]/ss/H,4)]
out.tofile(open('signs.f32','wb'));json.dump(dict(adv=adv,base=round(1-base/ss/H,4),zero=round((z[3]-z[1])/ss/H,4)),open('glyphs.json','w'));print(open('glyphs.json').read())
