# sheet.py DIR x0 y0 x1 y1 cols scale : crops of all stills in a folder side by side
from PIL import Image
import glob,sys
d=sys.argv[1];x0,y0,x1,y1=map(float,sys.argv[2:6]);c=int(sys.argv[6]);s=float(sys.argv[7])
a=[Image.open(x).convert('RGB') for x in sorted(glob.glob(d+'/*.png'))];w,h=a[0].size;a=[x.crop((int(x0*w),int(y0*h),int(x1*w),int(y1*h))) for x in a];w,h=int(a[0].size[0]*s),int(a[0].size[1]*s);r=-(-len(a)//c)
o=Image.new('RGB',(w*c+4*(c-1),h*r+4*(r-1)))
for i,x in enumerate(a):o.paste(x.resize((w,h),Image.LANCZOS) if s!=1 else x,((i%c)*(w+4),(i//c)*(h+4)))
o.save(d+'/sheet.jpg',quality=93);print(o.size)
