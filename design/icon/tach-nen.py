import sys, numpy as np
from PIL import Image
from scipy import ndimage as ndi
S=sys.argv[1]
im=np.asarray(Image.open(f"{S}/src.png").convert('RGB')).astype(np.float64)
H,W,_=im.shape
bgdark=np.array([33,39,46.])
# ---- 1) rounded-rect alpha (bỏ nền tối ngoài) ----
m=(im[:,:,2]-im[:,:,0])/255.
a=np.clip((m-0.08)/(0.60-0.08),0,1)
inner=ndi.binary_fill_holes(a>0.5)
inner=ndi.binary_erosion(inner,iterations=3)
alpha=np.maximum(a,inner.astype(float))
lab,n=ndi.label(alpha>0.5); sizes=ndi.sum(np.ones_like(alpha),lab,range(1,n+1)); keep=1+int(np.argmax(sizes))
comp=ndi.binary_dilation(lab==keep,iterations=3)
alpha=alpha*comp
ys,xs=np.where(alpha>0.5); x0,x1,y0,y1=xs.min(),xs.max(),ys.min(),ys.max()
print('rect',x0,x1,y0,y1)
safe=np.maximum(alpha,1e-6)[...,None]
fg=np.clip((im-(1-alpha[...,None])*bgdark)/safe,0,255)
rgba=np.dstack([fg,alpha*255]).astype(np.uint8)
crop=Image.fromarray(rgba).crop((x0-2,y0-2,x1+3,y1+3))
side=max(crop.size); sq=Image.new('RGBA',(side,side),(0,0,0,0)); sq.paste(crop,((side-crop.size[0])//2,(side-crop.size[1])//2))
sq.resize((1024,1024),Image.LANCZOS).save(f"{S}/logo-transparent-1024.png")
# ---- 2) gradient model on blue background pixels ----
yy,xx=np.mgrid[0:H,0:W]; X=(xx-1024)/1024.; Y=(yy-1024)/1024.
def basis(X,Y): return np.stack([np.ones_like(X),X,Y,X*X,X*Y,Y*Y],-1)
inside=ndi.binary_erosion(alpha>0.99,iterations=12)
cand=inside&(im[:,:,0]<40)&(im[:,:,2]>140)
idx=np.where(cand.ravel())[0][::7]
A=basis(X.ravel()[idx],Y.ravel()[idx]); Pix=im.reshape(-1,3)[idx]
for it in range(4):
    coef,*_=np.linalg.lstsq(A,Pix,rcond=None)
    res=np.abs(A@coef-Pix).sum(1); ok=res<18
    A,Pix=A[ok],Pix[ok]
print('fit pts',len(Pix),'mean res',np.abs(A@coef-Pix).mean())
model=np.clip(basis(X,Y)@coef,0,255)
# ---- 3) foreground: shadow = model darkened → black w/ alpha, else object ----
k=(im*model).sum(2)/(model*model).sum(2)
r=np.abs(im-k[...,None]*model).sum(2)
isbg=(r<22)&inside
fa=np.ones((H,W)); fa[isbg]=np.clip(1-k[isbg],0,1)
fa[fa<0.06]=0
fcol=im.copy(); fcol[isbg]=0
# feather object edges a bit
obj=(~isbg)&inside
fa=np.where(isbg,fa,1.0)*inside
# lỗ kín bên trong vật (mặt đồng hồ tối) → giữ đặc; khe nền xanh giữa thước dây và cân → để trong
holes=ndi.binary_fill_holes(obj)&~obj
hl,hn=ndi.label(holes)
sizes=ndi.sum(holes,hl,range(1,hn+1)); dial=1+int(np.argmax(sizes))   # lỗ to nhất = mặt đồng hồ
dys,dxs=np.where(hl==dial); D=(dxs.min()-4,dxs.max()+4,dys.min()-4,dys.max()+4)
for i in range(1,hn+1):
    ys_,xs_=np.where(hl==i)
    if xs_.min()>=D[0] and xs_.max()<=D[1] and ys_.min()>=D[2] and ys_.max()<=D[3]:
        sel=hl==i; fa[sel]=1; fcol[sel]=im[sel]
# các vạch/kim trong mặt đồng hồ cũng đặc (dù màu gần nền)
dm=np.zeros_like(holes); dm[D[2]:D[3],D[0]:D[1]]=True
dm&=ndi.binary_fill_holes(obj|holes)
fa[dm]=1; fcol[dm]=im[dm]
# nét biểu đồ + chấm màu xanh ngọc nằm trên mặt trắng (màu gần nền) → đặc
white=(im[:,:,0]>170).astype(float)
frac=ndi.uniform_filter(white,61)
teal=isbg&(frac>0.55)
fa[teal]=1; fcol[teal]=im[teal]
solid=fa>0.99
filled=ndi.binary_fill_holes(solid)&~solid   # lỗ nhỏ còn sót (chấm tròn…) → đặc theo màu gốc
fa[filled]=1; fcol[filled]=im[filled]
fgimg=np.dstack([fcol,fa*255]).astype(np.uint8)
# square region centred on rect
cx=(x0+x1)/2; cy=(y0+y1)/2; side=int(max(x1-x0,y1-y0))+2
bx0=int(cx-side/2); by0=int(cy-side/2)
Image.fromarray(fgimg).crop((bx0,by0,bx0+side,by0+side)).resize((1024,1024),Image.LANCZOS).save(f"{S}/fg-1024.png")
# background: model on square extended
yy2,xx2=np.mgrid[by0:by0+side,bx0:bx0+side]
bgm=np.clip(basis((xx2-1024)/1024.,(yy2-1024)/1024.)@coef,0,255).astype(np.uint8)
Image.fromarray(bgm).resize((1024,1024),Image.LANCZOS).save(f"{S}/bg-1024.png")
print('square',bx0,by0,side, 'bg corners', bgm[0,0],bgm[-1,-1],bgm[0,-1],bgm[-1,0])
