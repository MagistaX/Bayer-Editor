"""Three-zone grading, keyed only by full-frame Retinex illumination in stops."""
import cv2
import numpy as np
from retinex import smooth

def coordinate(illum):
    # Robust global anchors with minimum spacing on low-contrast frames.
    low,center,high=np.percentile(illum[::3,::3],[10,50,90])
    diff=illum-float(center)
    return np.where(diff<0,diff/max(.8,float(center-low)),diff/max(.8,float(high-center))).astype('f')

def zones(field,balance,blend):
    center=-.60*balance/100
    radius=.12+.57*blend/100
    a=(field-center)
    lo=1-smooth((a+.48+radius)/(2*radius))
    hi=smooth((a-.48+radius)/(2*radius))
    return lo,np.maximum(0,1-lo-hi),hi

def vectors(settings):
    controls,balance,blend=settings
    rgb=np.array([list(bytes.fromhex(code.lstrip('#'))) for code,amount,light in controls],dtype='f')/255
    # HEX specifies tint direction and chroma. Keep exposure independent.
    rgb-=rgb@np.array([[.2126],[.7152],[.0722]],'f')
    return rgb*np.array([[amount*.014] for _,amount,_ in controls],'f')+np.array([[light*.01] for _,_,light in controls],'f')

def gains(masks,settings,mat=None):
    stops=vectors(settings)
    if mat is not None:
        # Convert RGB tint to a diagonal gain for white-balanced camera channels.
        back=mat@np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]])
        den=back.sum(1,keepdims=True)
        if np.min(den)>1e-6:
            stops=np.log2(np.clip(np.exp2(stops)@(back/den).T,.125,8)).astype('f')
    return [np.exp2(masks[0]*a+masks[1]*b+masks[2]*c) for a,b,c in stops.T]

def apply_bayer(out,d,field,settings):
    masks=zones(field,*settings[1:])
    factors=gains(masks,settings,d['mat'])
    peak=np.ones_like(field)
    for n,c in enumerate(d['cfa']):
        b=d['black'][n]
        v=out[n//2::2,n%2::2].astype('f')-b
        np.maximum(peak,v*factors[c]/(d['white']-b),out=peak)
    for n,c in enumerate(d['cfa']):
        b=d['black'][n];v=out[n//2::2,n%2::2]
        z=(v.astype('f')-b)*factors[c]/peak+b
        v[:]=np.where(v>b,np.rint(np.clip(z,0,d['white'])),v).astype('uint16')
