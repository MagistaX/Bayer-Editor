"""Exposure maps at half linear resolution. Units are stops."""
import cv2
import numpy as np

def smooth(x):
    t=np.clip(x,0,1)
    return t*t*(3-2*t)

def detail7(illum,inspect=None):
    # All seven scales and their noise estimate come from log illumination.
    residual=(illum-cv2.GaussianBlur(illum,(5,5),1.))[::4,::4]
    sigma=np.clip(1.4826*np.median(np.abs(residual-np.median(residual))),.0006,.025)
    noise=float(sigma)
    levels=[]
    g=illum
    shift=np.clip(.5*np.log2(illum.size/6e6),-1.5,1.5)
    weights=np.exp(-.5*((np.arange(7)-2.8-shift)/1.48)**2)
    weights=weights/weights.sum()
    for weight in weights:
        low=cv2.pyrDown(g)
        b=g-cv2.pyrUp(low,dstsize=g.shape[::-1])
        # Shrink weak coefficients using the estimated illumination noise.
        b*=np.square(b)/(np.square(b)+noise*noise+1e-7)
        # Robust per-band contrast scale in stops. Limit high contrast edges.
        q=float(np.percentile(np.abs(b[::3,::3]),90))
        c=float(np.clip(q*2.5,.08,.55))
        boost=float(np.clip(.145/(q+.045),.62,1.6))
        levels.append((float(weight)*boost*c)*np.tanh(b/c))
        noise*=.64
        g=low
    if inspect is not None:inspect.extend(levels)
    return reconstruct7(levels,FLAT)

FLAT=(100,)*7
CLEAR=(0,)*7

def blur_band(b,amount):
    # Signed coefficients are filtered at their own scale, before expansion.
    # Interpolate at small radii to avoid dead travel below sigma 0.35.
    if not amount:return b
    sigma=2.5*amount/100.
    z=cv2.GaussianBlur(b,(0,0),max(.5,sigma))
    return z if sigma>=.5 else cv2.addWeighted(b,1-2*sigma,z,2*sigma,0)

def filter_bands(levels,softness):
    if len(softness)!=7 or not all(0<=a<=100 for a in softness):
        raise ValueError('Band blur must contain seven percentages from 0 to 100.')
    return [blur_band(b,a) for b,a in zip(levels,softness)]


def reconstruct7(levels,eq):
    if len(eq)!=7 or not all(0<=v<=1000 for v in eq):raise ValueError('Invalid equalizer')
    total=None
    for b,k in zip(reversed(levels),reversed(eq)):
        term=b if k==100 else b*(k/100)
        total=term if total is None else cv2.pyrUp(total,dstsize=b.shape[::-1])+term
    return np.clip(total,-.22,.22)

def protect_order(log_y,shadow,limit,passes=7):
    # Project local exposure onto the brightness order of each neighboring
    # pair. Split any correction between both sides to avoid dark seams.
    out=log_y+shadow
    for _ in range(passes):
        up=np.zeros_like(out);down=np.zeros_like(out)
        for axis in (0,1):
            gap=np.diff(log_y,axis=axis)
            err=np.diff(out,axis=axis)
            sign=np.sign(gap)
            amount=np.maximum(0,.08*np.abs(gap)-sign*err)
            amount[abs(gap)<.012]=0
            diff=sign*amount
            l,r=(np.s_[:-1,:],np.s_[1:,:]) if not axis else (np.s_[:,:-1],np.s_[:,1:])
            np.maximum(up[r],diff,out=up[r]);np.maximum(up[l],-diff,out=up[l])
            np.minimum(down[r],diff,out=down[r]);np.minimum(down[l],-diff,out=down[l])
        out+=.5*(up+down)
        np.maximum(out,log_y,out=out)
    return np.clip(out-log_y,0,limit)

SHADOW_WEIGHTS=(.55,.8,1.,1.25,1.1,.75,.45)
def shadow_response(levels,eq):
    out=None
    for i in range(6,-1,-1):
        b=levels[i]
        term=b*(SHADOW_WEIGHTS[i]*eq[i]/100)
        out=term if out is None else cv2.pyrUp(out,dstsize=b.shape[::-1])+term
    return np.clip(out,-.16,.16)

def equalize(state,eq,punch=100):
    # Reuse the unweighted calibration so changing one band cannot renormalize others.
    levels,base,env,limit,scale,safe,masks,factors,local=state
    resp=cv2.GaussianBlur(reconstruct7(levels,eq),(5,5),.72)
    mid=shadow_response(levels,eq)
    if mid.shape!=base.shape:mid=cv2.resize(mid,base.shape[::-1],interpolation=cv2.INTER_AREA)
    if resp.shape!=base.shape:
        resp=cv2.resize(resp,base.shape[::-1],interpolation=cv2.INTER_AREA)
    shadow=np.minimum(limit,np.maximum(0,base+env*np.tanh(mid*(scale*punch/100))))
    shadow=protect_order(local,shadow,limit,7)
    resp*=safe
    return shadow,tuple(mask*.35*np.tanh(resp*(factor/.35)) for mask,factor in zip(masks,factors))

def preview_state(state,small):
    levels,base,env,limit,scale,safe,masks,factors,local=state
    return (levels,small(base),small(env),small(limit),scale,small(safe),tuple(small(m) for m in masks),factors,small(local))

def illumination(x,black,white,wb,cfa,detail=False,inspect=None,eq=FLAT,cache=None,grade_field=None,punch=100,softness=CLEAR):
    if not np.isfinite(wb).all() or min(wb)<=0 or max(black)>=white:
        raise ValueError('Invalid RAW calibration.')
    shape=(x.shape[0]//2,x.shape[1]//2)
    y=np.zeros(shape,np.float32)
    peak=np.zeros_like(y)
    for n,c in enumerate(cfa):
        v=x[n//2::2,n%2::2].astype(np.float32)
        v-=black[n]
        v/=white-black[n]
        np.maximum(peak,v,out=peak)
        y+=v*(float(wb[c]/wb[1])*(.2126,.3576,.0722)[c])
    np.maximum(y,1/65536,out=y)
    # Robust empirical noise proxy from the darkest 15% of sampled cells.
    blur=cv2.GaussianBlur(y,(5,5),1.1)
    lo=blur[::4,::4]
    residual=(y[::4,::4]-lo)[lo<=np.percentile(lo,15)]
    sigma=float(np.clip(np.median(np.abs(residual-np.median(residual)))*1.4826,
                        1/(white-max(black)),.008))
    log=np.log2(np.maximum(blur,sigma))
    base=np.zeros_like(log)
    for factor in (4,20):
        small=cv2.resize(log,(shape[1]//factor,shape[0]//factor),interpolation=cv2.INTER_AREA)
        base+=.5*cv2.resize(cv2.bilateralFilter(small,11,.72,2.8),shape[::-1])
    illum=.68*base+.32*log
    # Keep tone and grading stable. For detail only, omit the 32% local
    # log signal and smooth the seams between upsampled Retinex cells.
    radius=float(np.clip(2.4*np.sqrt(base.size/6e6),1.6,4.5))
    light=cv2.GaussianBlur(base,(0,0),radius)
    if inspect is not None:inspect.append(light)
    if grade_field is not None:grade_field.append(illum)
    low,high=np.percentile(illum[::3,::3],[32,88])
    high=float(np.clip(high,-3.5,-1.5))
    low=float(np.clip(low,-6.5,min(-2.7,high-.85)))
    # A smooth knee with sub-unit slope in log light. A local term
    # catches specular points too small to survive the broad Retinex scales.
    local=np.log2(np.maximum(y,sigma))
    bright=np.maximum(illum,.18*illum+.42*log+.40*local)
    bright=np.maximum(bright,.75*local+.25*illum)
    bright=np.clip(bright,local-.65,local+.18)
    distance=np.maximum(bright-high,0)
    h=3*np.tanh((.90/3)*distance*distance/(distance+.18))
    # Anchor the shadow knee to sensor light when a dark frame drags its
    # own percentiles down. Leave the original detail partitions intact.
    median=float(np.median(illum[::3,::3]))
    under=float(smooth((-median-3.05)/1.8))
    knee=max(low,min(high-.12,-3.92+.35*under))
    # Estimate a structure field in stops. Smooth texture within a surface,
    # then revert to pointwise luminance near contrast boundaries to avoid
    # a bright or dark fringe from filtering across them.
    local_y=np.log2(y)
    edge_base=cv2.bilateralFilter(local,7,.34,2.0)
    edge_span=cv2.morphologyEx(edge_base,cv2.MORPH_GRADIENT,np.ones((7,7),'uint8'))
    edge=smooth((edge_span-.32)/.85)
    broad=np.clip(illum-edge_base,-.38,.38)
    guard=1-cv2.GaussianBlur(cv2.dilate(edge,np.ones((31,31),np.uint8)),(0,0),5)
    texture_gate=smooth(edge_span/.10)
    dark=edge_base+.78*broad*guard*texture_gate
    depth=np.maximum(knee-dark,0)
    ceiling=3.5+1.0*under
    lift=ceiling*np.tanh((.88/ceiling)*depth*depth/(depth+.24))
    # SNR gates the detail boost only. Low-SNR light still gets base lift.
    confidence=smooth((blur/sigma-2)/8)
    levels=[]
    response=detail7(light,levels)
    filtered=filter_bands(levels,softness)
    if inspect is not None:inspect.extend(filtered)
    custom=tuple(eq)!=FLAT or any(softness)
    response=cv2.GaussianBlur(response,(5,5),.72)
    # The noise-shrunk pyramid already discounts fine grain. Permit
    # mid-scale structure at moderate SNR, without lifting pure noise as texture.
    structure=smooth((blur/sigma-1.5)/4.5)
    texture=shadow_response(levels,FLAT)
    sample=texture[::4,::4]
    usable=(depth[::4,::4]>.35)&(structure[::4,::4]>.65)
    q=float(np.percentile(np.abs(sample[usable]),95)) if usable.sum()>=48 else .08
    factor=float(np.clip(.21/max(q,.001),.5,6.))
    weighted=cv2.GaussianBlur(reconstruct7(filtered,eq),(5,5),.72) if custom else response
    shadow_scale=factor/.45
    # Reduce halos at both sides of larger discontinuities, without
    # suppressing the base exposure lift. Radius in Bayer cells.
    s=lift
    # Keep the transition in illumination space. A hard local brightness
    # gate made small bright details drop back toward black too abruptly.
    local_y=np.log2(y)
    depth_ref=np.maximum(knee-local_y,0)
    anchor=ceiling*np.tanh((.88/ceiling)*depth_ref**2/(depth_ref+.24))
    limit=np.minimum(ceiling,np.maximum(0,-np.log2(np.maximum(peak,.0001))-.08))
    anchor=np.minimum(anchor,limit)
    gate=smooth((knee+.76-dark)/1.22)
    base=(s*(1-edge)+anchor*edge)*gate
    # Separate Retinex zone selection and local edge protection for texture.
    span_rx=cv2.morphologyEx(illum,cv2.MORPH_GRADIENT,np.ones((5,5),np.uint8))
    edge_rx=smooth((span_rx-.55)/1.25)
    narrow=1-cv2.GaussianBlur(cv2.dilate(edge_rx,np.ones((9,9),np.uint8)),(9,9),2)
    zone=smooth((knee-illum)/1.15)
    env=.45*structure*zone*gate*(1-edge)*narrow*texture_gate
    if custom:texture=shadow_response(filtered,eq)
    s=np.clip(base+env*np.tanh(texture*(shadow_scale*punch/100)),0,limit)
    s=protect_order(local_y,s,limit)
    result=(h,np.minimum(s,limit),high,knee,sigma)
    if not detail:return result
    # Overlapping partitions of log illumination. Sum is exactly one before protection.
    span=min(.75,(high-low)*.45)
    hi=smooth((illum-high+span)/(2*span))
    lo=smooth((low-illum+span)/(2*span))
    mid=np.maximum(0,1-hi-lo)
    # Only standalone detail injection is suppressed near saturation.
    peaks=cv2.dilate(peak,np.ones((9,9),np.uint8))
    protect=cv2.GaussianBlur(1-smooth((peaks-.78)/.19),(7,7),1.25)
    # Calibrate the 95th percentile separately in each zone. Do not amplify
    # nearly empty or textureless zones indefinitely.
    safe=response*protect*confidence
    maps=[];factors=[]
    detail_signal=weighted*protect*confidence if custom else safe
    for mask,target in zip((hi,mid,lo),(.095,.14,.085)):
        samples=np.abs(safe[::4,::4][mask[::4,::4]>.55])
        p95=float(np.percentile(samples,95)) if samples.size>=48 else target
        factor=float(np.clip(target/max(p95,.001),.55,3.5))
        factors.append(factor)
        maps.append((mask*.35*np.tanh(detail_signal*(factor/.35))).astype('f'))
    if cache is not None:cache.extend((levels,base,env,limit,shadow_scale,protect*confidence,(hi,mid,lo),factors,local_y))
    return result+(tuple(maps),)

def combine(maps,strength,shadow,details,global_strength=100):
    ev=cv2.addWeighted(maps[1],shadow/100,maps[0],-strength/100,0)
    if any(details):
        for field,amount in zip(maps[5],details):
            if amount:cv2.addWeighted(ev,1,field,(amount/100)*(global_strength/100),0,dst=ev)
    return ev

def adjust(x,black,white,wb,cfa,strength,shadow,details=(0,0,0),global_strength=100,eq=FLAT,grade_field=None,punch=100,softness=CLEAR):
    if not global_strength:details=(0,0,0)
    if not strength and not shadow and not any(details) and grade_field is None:return x
    maps=illumination(x,black,white,wb,cfa,any(details),eq=eq,grade_field=grade_field,punch=punch,softness=softness)
    if not strength and not shadow and not any(details):return x
    ev=combine(maps,strength,shadow,details,global_strength)
    gain=np.exp2(ev)
    out=x.copy()
    # If all channels are effectively white after WB and one clips,
    # rolling down raw counts alone reveals a WB tint. Blend only these
    # cells towards the weakest balanced channel as Highlights increases.
    neutral=None
    if strength:
        peak=np.zeros_like(gain)
        floor=np.full_like(gain,np.inf)
        for n,c in enumerate(cfa):
            z=(x[n//2::2,n%2::2].astype('f')-black[n])/(white-black[n])
            np.maximum(peak,z,out=peak)
            np.minimum(floor,z*float(wb[c]/wb[1]),out=floor)
        neutral=smooth((peak-.97)/.03)*smooth((floor-.90)/.10)*smooth(maps[0]*strength/50)
    for n,b in enumerate(black):
        v=out[n//2::2,n%2::2]
        f=v.astype(np.float32)-b
        if neutral is not None:
            f+=neutral*(floor*float((white-b)*wb[1]/wb[cfa[n]])-f)
        corrected=np.rint(f*gain+b)
        change=(v>b)&((v<white)|((maps[0]>0)&(strength>0)))
        v[:]=np.where(change,np.clip(corrected,0,white),v).astype(np.uint16)
    return out
