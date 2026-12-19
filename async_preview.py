"""One full-quality worker with a replaceable pending request."""
import threading
import cv2,numpy as np
from PySide6.QtCore import QThread,Signal
from retinex import blur_band,FLAT,combine,equalize
from engine import shoulders,white_gain
from layers import gray_map,encode_preview
import grading

def band_view(b,amount,gain,size,cache,key):
    # Fixed contrast reference from the unblurred, unity-gain band.
    if key not in cache:
        cache[key]=max(1e-6,float(np.percentile(np.abs(b[::2,::2]),99.5)))
    z=cv2.resize(blur_band(b,amount),size,interpolation=cv2.INTER_LINEAR)
    z*=gain*.01/cache[key]
    return np.rint(127.5+127.5*np.tanh(z)).astype('uint8')

def display(linear,brightness,low):
    lit=linear*(2**(brightness/10))
    if not low:return encode_preview(lit,False)
    # Compress before 8-bit clipping. Scale all channels by the same factor.
    # A power curve lifts shadows around middle gray, followed by a smooth
    # shoulder whose slope matches at the knee and tends to zero at infinity.
    t=low/100.
    peak=lit.max(axis=2)
    pivot=.18
    mapped=pivot*np.power(peak/pivot,1-.58*t)
    width=.78*t
    knee=1-width
    over=np.maximum(mapped-knee,0)
    mapped=np.minimum(mapped,knee)+width*over/(width+over)
    lit*= (mapped/np.maximum(peak,1e-10))[:,:,None]
    return encode_preview(lit,False)

def calculate(request,cache):
    generation,number,band,data,options,before,brightness,low=request
    pic,maps,state,field=data
    eq=options['eq']
    punch=options['punch']
    softness=options['softness']
    native=state[0]
    if band>=0:
        return band_view(native[band],softness[band],eq[band],pic.shape[1::-1],cache,('scale',generation,band))
    images=[];bands=[]
    for i,(b,amount) in enumerate(zip(native,softness)):
        key=(generation,amount)
        if cache.get(('band',i))!=key:
            filtered=blur_band(b,amount)
            cache['img',i]=gray_map(filtered,pic.shape[1::-1],i+1)
            cache['data',i]=filtered
            cache['band',i]=key
        bands.append(cache['data',i])
        images.append(cache['img',i])
    state=(bands,*state[1:])
    if (eq!=FLAT or punch!=100 or any(softness)) and not before:
        key=(generation,eq,punch,softness)
        if cache.get('key')!=key:
            s,details=equalize(state,eq,punch)
            cache.update(key=key,shadow=s,details=details)
        maps=(maps[0],cache['shadow'],*maps[2:5],cache['details'])
    h,s=options['strength'],options['shadow']
    w,b=options['W'],options['B']
    tone=combine(maps,h,s,(0,0,0))
    detail=combine(maps,0,0,options['details'],options['global_strength'])
    settings=options['grade']
    key=(generation,settings[1:])
    if cache.get('zonekey')!=key:
        cache.update(zonekey=key,zones=grading.zones(field,*settings[1:]))
    zones=cache['zones']
    if before:linear=pic
    else:
        linear=pic*np.exp2(tone+detail)[:,:,None]
        if w or b:
            g,t=shoulders(linear.max(axis=2),w,b)
            linear=linear*g[:,:,None]+t[:,:,None]
        if grading.vectors(settings).any():
            for i,gain in enumerate(grading.gains(zones,settings)):
                linear[:,:,i]*=gain
            linear/=np.maximum(1,linear.max(axis=2,keepdims=True))
        if options['temperature'] or options['tint']:
            linear*=white_gain(options['temperature'],options['tint']).astype('f')
    buf=display(linear,brightness,low)
    return buf,tone,detail,zones,images

class Renderer(QThread):
    frame=Signal(object)
    def __init__(self,parent):
        super().__init__(parent)
        self.ready=threading.Condition()
        self.pending=None
        self.stopping=False
    def submit(self,req):
        with self.ready:
            self.pending=req
            self.ready.notify()
    def shutdown(self):
        with self.ready:
            self.stopping=True
            self.ready.notify()
        self.wait()
    def run(self):
        cache={};generation=None
        while True:
            with self.ready:
                self.ready.wait_for(lambda:self.stopping or self.pending is not None)
                if self.stopping:return
                req,self.pending=self.pending,None
            if generation!=req[0]:
                generation=req[0];cache.clear()
            try:
                result=calculate(req,cache)
                self.frame.emit((req[:3],req[4],result,None))
            except Exception as err:self.frame.emit((req[:3],req[4],None,str(err)))
            req=result=None
