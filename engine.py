"""Kosai Bayer Master. Camera RAW input only."""
from pathlib import Path
import tempfile, shutil
import numpy as np
import cv2, rawpy, tifffile, exifread
from retinex import adjust, illumination, combine
cv2.setUseOptimized(True)
CPU=cv2.getCPUFeaturesLine()
SIMD=next((f for f in ('AVX512-SKX','AVX2','AVX','SSE4.1','SSE2','NEON') if f in CPU.replace('*','').split()),'Auto')
EXT='3fr ari arw bay bmq cap cine cr2 cr3 crw cs1 dc2 dcr dng drf dsc eip erf fff gpr ia iiq k25 kc2 kdc mdc mef mos mrw nef nrw obm orf ori pef ptx pxn raf raw rwl rw2 rwz sr2 srf srw sti x3f rdc qtk mfw mrv r3d'.split()
BAYER_ERROR="Bayer DNG requires a calibrated 2 × 2 RGB mosaic. Non-Bayer and demosaiced sources cannot be exported."
MP=[0,6,12,24,42]
XYZ_RGB=np.array([[3.240454,-1.537139,-.498531],[-.969266,1.876011,.041556],[.055643,-.204026,1.057225]])

def dimensions(w,h,mp):
    if not mp:return w,h
    scale=np.sqrt(mp*1e6/(w*h))
    return tuple(2*round(i*scale/2) for i in (w,h))

def openraw(p):
    with p.open('rb') as f:head=f.read(16)
    if p.suffix.lower()[1:] in 'jpg jpeg jpe png bmp gif tif tiff webp avif heic heif psd exr hdr jp2 jxl'.split() or head.startswith((b'\xff\xd8',b'\x89PNG',b'BM',b'GIF8',b'RIFF',b'8BPS')):
        raise ValueError('Choose a camera RAW file. Raster images are not supported.')
    try:
        r=rawpy.imread(str(p))
    except Exception as e:
        raise ValueError('Unsupported RAW, damaged file, or raster image.') from e
    try:
        if min(r.sizes.width,r.sizes.height)<128:raise ValueError('The sensor area is too small.')
        if head[:2] in (b'II',b'MM'):
            # Reject ordinary RGB/gray TIFF even if renamed.
            try:
                with tifffile.TiffFile(p) as t:
                    pg=t.pages[0]
                    if 50706 not in pg.tags and pg.photometric in (0,1,2,3,6) and not any(k in pg.tags for k in (330,33422,34665,50740)) and len(t.pages)==1:
                        raise ValueError('Rendered TIFF files are not supported.')
            except tifffile.TiffFileError:pass
        return r
    except Exception:
        r.close()
        raise

def describe(r,path=None):
    z=r.sizes
    w,h=z.width,z.height
    y=x=0
    if 128<=z.crop_width<=w and 128<=z.crop_height<=h and 0<=z.crop_left_margin<=w-z.crop_width and 0<=z.crop_top_margin<=h-z.crop_height:
        x,y,w,h=z.crop_left_margin,z.crop_top_margin,z.crop_width,z.crop_height
    wb=np.array(r.camera_whitebalance[:3],float)
    if not np.all(np.isfinite(wb)&(wb>0)):wb=np.array(r.daylight_whitebalance[:3],float)
    mat=np.array(r.rgb_xyz_matrix[:3,:3],float)
    if path and abs(np.linalg.det(mat))<1e-7 and Path(path).suffix.lower()=='.dng':
        with tifffile.TiffFile(path) as file:
            tags=file.pages[0].tags
            for light,code in [(50778,50721),(50779,50722)]:
                if light in tags and tags[light].value==21 and code in tags and tags[code].count==9:
                    nums=np.array(tags[code].value,float).reshape(9,2)
                    if np.all(nums[:,1]!=0):
                        mat=(nums[:,0]/nums[:,1]).reshape(3,3)
                        break
    calibrated=(r.color_desc[:3]==b'RGB' and np.all(np.isfinite(wb)&(wb>0)) and np.isfinite(mat).all() and abs(np.linalg.det(mat))>1e-7)
    bayer=False
    black=[0]*4;cfa=[0,1,1,2]
    if calibrated and r.raw_pattern is not None and r.raw_pattern.shape==(2,2) and r.raw_image_visible.ndim==2:
        ids=r.raw_colors_visible[y:y+2,x:x+2].flatten()
        cfa=['RGB'.find(chr(r.color_desc[i])) for i in ids]
        black=[int(r.black_level_per_channel[i]) for i in ids]
        bayer=sorted(cfa)==[0,1,1,2] and min(black)>=0 and max(black)<r.white_level<=65535
    if not calibrated:wb=np.ones(3);mat=XYZ_RGB.copy()
    return dict(x=x,y=y,w=w,h=h,wb=wb,mat=mat,black=black,cfa=cfa,bayer=bayer,cal=calibrated,
                white=int(r.white_level),orient={0:1,3:3,5:8,6:6}.get(z.flip,1))

def rgb(r,d):
    out=r.postprocess(output_color=rawpy.ColorSpace.sRGB,use_camera_wb=True,
        no_auto_bright=True,gamma=(1,1),output_bps=16,user_flip=0,adjust_maximum_thr=0)
    if out.ndim!=3 or out.shape[2]<3:raise ValueError('The decoder did not produce three color channels.')
    if out.shape[:2]==(r.sizes.height,r.sizes.width):
        y,x=d['y'],d['x']
        out=out[y:y+d['h'],x:x+d['w']]
    return np.ascontiguousarray(out[:,:,:3])

def shoulders(peak,white,black):
    # Shared, monotone roll-off and toe in normalized linear light.
    q=np.maximum(peak-.32,0)
    gain=1-(white/100)*(q-q/(1+4*q))/np.maximum(peak,1e-6)
    toe=(black/100)*.035*np.square(np.maximum(1-peak/.17,0))
    return gain,toe

def tone(a,d,W,B):
    if not (W or B):return a
    wb=d['wb']/d['wb'][1]
    peak=np.zeros((len(a)//2,a.shape[1]//2),'f')
    lowest=np.full_like(peak,np.inf)
    rawmax=np.zeros_like(peak)
    for n,c in enumerate(d['cfa']):
        b=d['black'][n]
        v=(a[n//2::2,n%2::2].astype('f')-b)/(d['white']-b)
        np.maximum(rawmax,v,out=rawmax)
        z=v*float(wb[c])
        np.maximum(peak,z,out=peak)
        np.minimum(lowest,z,out=lowest)
    # Avoid revealing sensor white-balance tint when pulling down clipped whites.
    from retinex import smooth
    neutral=smooth((rawmax-.97)/.03)*smooth((lowest-.90)/.10)*smooth(W/45)
    peak+=neutral*(lowest-peak)
    g,t=shoulders(peak,W,B)
    for n,c in enumerate(d['cfa']):
        b=d['black'][n]
        v=a[n//2::2,n%2::2]
        span=(d['white']-b)/float(wb[c])
        f=v.astype('f')-b
        f+=neutral*(lowest*span-f)
        z=f*g+t*span
        v[:]=np.rint(np.clip(z+b,b if B else 0,d['white']))
    return a

KERNELS={'Lanczos 4':cv2.INTER_LANCZOS4,'Bicubic':cv2.INTER_CUBIC,'Bilinear':cv2.INTER_LINEAR}
UP=tuple(KERNELS)
DOWN=UP+('Area',)

def area_axis(a,count,phase):
    # Integrate each output footprint in its own CFA plane. Phase compensates
    # for the staggered R, G1, G2 and B centers. Replicate border samples.
    length=a.shape[1]
    ratio=length/count
    edges=np.arange(count+1)*ratio+(phase-.5)*(ratio-1)*.5
    idx=np.clip(np.floor(edges).astype(int),0,length-1)
    frac=edges-idx
    out=np.empty((len(a),count),'f')
    for j in range(0,len(a),128):
        strip=a[j:j+128]
        sums=np.empty((len(strip),length+1),float)
        sums[:,0]=0
        np.cumsum(strip,axis=1,dtype=float,out=sums[:,1:])
        integral=sums[:,idx]+strip[:,idx]*frac
        out[j:j+128]=np.diff(integral,axis=1)/ratio
    return out

def scale_bayer(src, width, height, progress=lambda n: None,method='Lanczos 4'):
    """Resample four separate lattices referenced to full-frame pixel centers."""
    h, w = src.shape
    if method not in (DOWN if width*height<w*h else UP):raise ValueError('Invalid scaling method.')
    out = np.empty((height, width), np.uint16)
    for k,(j,i) in enumerate(((0,0), (0,1), (1,0), (1,1))):
        plane = np.ascontiguousarray(src[j::2, i::2])
        if method=='Area':
            reduced=area_axis(plane,width//2,i)
            reduced=area_axis(reduced.T,height//2,j).T
            out[j::2,i::2]=np.rint(np.clip(reduced,0,65535)).astype('uint16')
            progress(10+int(70*(k+1)/4))
            continue
        if width<w:
            plane=cv2.GaussianBlur(plane,(5,5),0.55*np.sqrt((w/width)**2-1))
        x = ((np.arange(i, width, 2, dtype=np.float32)+0.5)*w/width-0.5-i)/2
        y = ((np.arange(j, height, 2, dtype=np.float32)+0.5)*h/height-0.5-j)/2
        for start in range(0,len(y),256):
            progress(10+int(70*(k+start/len(y))/4))
            mx,my = np.meshgrid(x,y[start:start+256])
            out[j+2*start:j+2*(start+256):2,i::2] = cv2.remap(
                plane,mx,my,KERNELS[method],borderMode=cv2.BORDER_REFLECT_101)
    return out

def white_gain(temperature,tint):
    # Relative stops around As Shot. Normalize luminance for the RGB preview.
    t=temperature/100.;m=tint/100.
    if not (-1<=t<=1 and -1<=m<=1):raise ValueError('Invalid white balance offset.')
    v=np.exp2([.72*t+.23*m,-.34*m,-.72*t+.23*m])
    return v/(v @ [.2126,.7152,.0722])

def adjusted_wb(d,temperature,tint):
    if not temperature and not tint:return d['wb']
    # Transform the target neutral into camera space, relative to D65.
    cam=d['mat']@np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]])
    neutral=cam@(1/white_gain(temperature,tint))
    ref=cam.sum(axis=1)
    if np.any(neutral<=0) or np.any(ref<=0):raise ValueError('White balance outside the camera calibration range.')
    return d['wb']*ref/neutral

def write_dng(path,pixels,d,make,model,profile=True):
    h,w=pixels.shape[:2]
    matrix,wb,orientation=d['mat'],d['wb'],d['orient']
    black,white,cfa=d['black'],d['white'],d['cfa']
    def tag(code, dtype, value):
        count = 0 if dtype=='s' else len(value)//(2 if dtype in ('2i','2I') else 1)
        return (code,dtype,count,value,False)
    def rational(nums):
        return tuple(v for x in nums for v in (round(float(x)*1000000),1000000))
    tags = [
        tag(271,'s',make),tag(272,'s',model),tag(274,'H',(orientation,)),
        tag(33421,'H',(2,2)),tag(33422,'B',tuple(cfa)),
        tag(50706,'B',(1,4,0,0)),tag(50707,'B',(1,1,0,0)),
        tag(50708,'s','Kosai '+make+' '+model+' Bayer'),
        tag(50710,'B',(0,1,2)),tag(50711,'H',(1,)),
        tag(50713,'H',(2,2)),tag(50714,'H',tuple(black)),
        tag(50717,'I',(white,)),tag(50718,'2I',(1,1,1,1)),
        tag(50719,'I',(0,0)),tag(50720,'I',(w,h)),
        tag(50721,'2i',rational(matrix.flatten())),
        tag(50728,'2I',rational(wb[1]/wb)),
        tag(50778,'H',(21,)),tag(50829,'I',(0,0,h,w))]
    if profile:
        tags.extend([tag(50934,'s','Kosai Linear'),tag(50936,'s','Kosai Linear'),
                     tag(50940,'f',(0.,0.,1.,1.)),tag(50730,'2i',(0,1)),tag(51110,'I',(1,))])
    tifffile.imwrite(path,pixels,photometric=32803,metadata=None,subfiletype=0,
        byteorder='<',software='Kosai Bayer Master 10.2',extratags=tags,rowsperstrip=h)

def identity(p):
    try:
        with p.open('rb') as f:tags=exifread.process_file(f,details=False,stop_tag='Model')
        def get(k):
            return str(tags.get('Image '+k,'')).encode('ascii','ignore').decode().strip(' \0')[:80] or 'Unknown'
        return get('Make'),get('Model')
    except Exception:return 'Unknown','Unknown'

def convert(src,folder=None,progress=lambda n:None,mp=0,strength=0,shadow=0,W=0,B=0,global_strength=100,details=(0,0,0),profile=True,grade=None,eq=(100,)*7,punch=100,softness=(0,)*7,temperature=0,tint=0,upscale=UP[0],downscale=DOWN[0]):
    src=Path(src)
    if not 0<=global_strength<=300:raise ValueError("Global Strength must be between 0 and 300%.")
    if len(details)!=3 or not all(0<=i<=100 for i in details):raise ValueError("Set all detail values between 0 and 100.")
    if not 0<=punch<=300 or mp not in MP or not all(0<=i<=100 for i in (strength,shadow,W,B)):raise ValueError('Invalid output settings.')
    progress(2)
    with openraw(src) as r:
        d=describe(r,src)
        if not d['bayer']:raise ValueError(BAYER_ERROR)
        dst=Path(folder or src.parent)/f"{src.stem}_RX102_P{punch}_Bayer_{str(mp)+'MP' if mp else 'Native'}_H{strength}_S{shadow}_W{W}_B{B}_D{details[0]}-{details[1]}-{details[2]}_G{global_strength}_{'KL' if profile else 'Std'}.dng"
        if upscale not in UP or downscale not in DOWN:raise ValueError('Invalid resampler.')
        source=(d['w']//2*2,d['h']//2*2)
        size=dimensions(*source,mp)
        method=upscale if size[0]*size[1]>=source[0]*source[1] else downscale
        if size!=source:dst=dst.with_name(dst.stem+'_'+method.replace(' ','')+'.dng')
        if tuple(eq)!=(100,)*7:
            if len(eq)!=7 or not all(type(k)==int and 0<=k<=1000 for k in eq):raise ValueError('Invalid equalizer')
            dst=dst.with_name(dst.stem+'_EQ'+'-'.join(map(str,eq))+'.dng')
        if len(softness)!=7 or not all(type(k)==int and 0<=k<=100 for k in softness):
            raise ValueError('Invalid blur settings.')
        if any(softness):dst=dst.with_name(dst.stem+'_BL'+'-'.join(map(str,softness))+'.dng')
        output_wb=adjusted_wb(d,temperature,tint)
        if temperature or tint:dst=dst.with_name(dst.stem+f'_WB{temperature:+d}_{tint:+d}.dng')
        import grading,hashlib
        grading_on=grade is not None and grading.vectors(grade).any()
        if grading_on:
            code=hashlib.sha256(repr(grade).encode()).hexdigest()[:10]
            dst=dst.with_name(dst.stem+'_CG'+code+'.dng')
        original=dst
        serial=1
        while dst.exists():
            serial+=1;dst=original.with_name(original.stem+f'_{serial}.dng')
        progress(5)
        y,x=d['y'],d['x']
        data=r.raw_image_visible[y:y+d['h']//2*2,x:x+d['w']//2*2]
        grade_field=[] if grading_on else None
        out=adjust(data,d['black'],d['white'],d['wb'],d['cfa'],strength,shadow,details,global_strength,grade_field=grade_field,eq=eq,punch=punch,softness=softness)
        if out is data:out=data.copy()
    progress(12)
    size=dimensions(out.shape[1],out.shape[0],mp)
    if size!=out.shape[1::-1]:
        out=scale_bayer(out,*size,method=method,progress=lambda n:progress(12+int(n*.82)))
        np.minimum(out,d['white'],out=out)
    progress(80)
    tone(out,d,W,B)
    if grading_on:
        field=grading.coordinate(grade_field[0])
        if field.shape!=out[::2,::2].shape:
            field=cv2.resize(field,(out.shape[1]//2,out.shape[0]//2))
        grading.apply_bayer(out,d,field,grade)
    progress(84)
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        p=Path(tmp)/'verify.dng'
        write_dng(p,out,dict(d,wb=output_wb),*identity(src),profile)
        with tifffile.TiffFile(p) as t:
            pg=t.pages[0]
            if profile and (pg.tags[50940].value!=(0.,0.,1.,1.) or pg.tags[50936].value!='Kosai Linear'):
                raise RuntimeError('Kosai Linear profile verification failed.')
            if int(pg.photometric)!=32803 or not np.array_equal(pg.asarray(),out):
                raise RuntimeError('DNG pixel verification failed.')
        with rawpy.imread(str(p)) as check:
            if (check.sizes.raw_width,check.sizes.raw_height)!=size:raise RuntimeError('Decoded image dimensions do not match.')
        progress(96)
        with p.open('rb') as f,dst.open('xb') as g:
            try:shutil.copyfileobj(f,g)
            except BaseException:
                g.close();dst.unlink();raise
    progress(100)
    return dst
