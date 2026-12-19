"""View-only display transforms and the layer inspector."""
import numpy as np
import cv2
from PySide6.QtCore import Qt, Signal, QVariantAnimation, QEasingCurve, QObject, QTimer
from PySide6.QtGui import QPixmap, QImage, QTransform, QPainter
from PySide6.QtWidgets import (QFrame, QLabel, QWidget, QVBoxLayout, QHBoxLayout,
                               QScrollArea, QSizePolicy)

# 16-bit lookup table for the transfer function only. The input preview is
# already rendered into linear sRGB primaries by LibRaw.
def display_table():
    x=np.arange(65536,dtype=np.float64)/65535.
    return np.rint(255*np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)).astype('uint8')
SRGB=display_table()

def encode_preview(linear,srgb):
    x=np.clip(linear,0,1)
    if srgb:
        return np.ascontiguousarray(SRGB[np.rint(x*65535).astype(np.uint16)])
    return np.ascontiguousarray(np.rint(x*255).astype(np.uint8))

def pixmap(buf,rotation):
    a=np.ascontiguousarray(buf)
    fmt=QImage.Format_Grayscale8 if a.ndim==2 else QImage.Format_RGB888
    img=QImage(a.data,a.shape[1],a.shape[0],a.strides[0],fmt)
    return QPixmap.fromImage(img).transformed(QTransform().rotate(rotation))

def gray_map(src,size,index):
    # Display-only stretching. The engine's arrays are never modified.
    src=cv2.resize(src,size,interpolation=cv2.INTER_LINEAR)
    sample=src[::3,::3]
    if index==0:
        low,high=np.percentile(sample,[.5,99.5])
        if high-low<.01:return np.full(src.shape,128,np.uint8)
        a=(src-low)*(255/(high-low))
    else:
        scale=max(1e-5,float(np.percentile(np.abs(sample),99.5)))
        a=127.5+src*(111/scale)
    return np.rint(np.clip(a,0,255)).astype(np.uint8)

def gain_map(ev,guide,limit):
    # Cyan raises exposure, amber lowers it. Fixed scales preserve slider feedback.
    m=np.minimum(1,np.abs(ev)/limit)**.62
    a=guide*(1-m)
    out=np.empty((*ev.shape,3),np.uint8)
    for i,(up,down) in enumerate(((56,255),(221,163),(247,65))):
        out[:,:,i]=a+m*np.where(ev>=0,np.float32(up),np.float32(down))
    return out

class Fade(QObject):
    """Fade between any two views without changing the scene transform."""
    def __init__(self,canvas):
        super().__init__(canvas)
        self.canvas=canvas
        self.overlay=canvas.scene().addPixmap(QPixmap())
        self.overlay.setTransformationMode(Qt.SmoothTransformation)
        self.overlay.setZValue(1)
        self.anim=QVariantAnimation(self)
        self.anim.setDuration(185)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self.overlay.setOpacity)
        self.anim.finished.connect(self.end)
        self.reset()
    def reset(self):
        self.anim.stop()
        self.overlay.setPixmap(QPixmap());self.overlay.setOpacity(0.)
        self.back=False
    def end(self):
        if self.back:self.reset()
    def show(self,target=None):
        base=self.canvas.item.pixmap()
        if base.isNull():return
        self.anim.stop()
        alpha=self.overlay.opacity()
        if target is None:
            self.back=True
            if alpha<=.001:self.reset();return
            start,end=alpha,0.
        else:
            self.back=False
            if alpha>.001:
                # Snapshot a partially completed transition when scrubbing rapidly.
                prior=base.copy()
                p=QPainter(prior);p.setOpacity(alpha);p.drawPixmap(0,0,self.overlay.pixmap());p.end()
                self.canvas.item.setPixmap(prior)
            self.overlay.setPixmap(target)
            start,end=0.,1.
        self.overlay.setOpacity(start)
        self.anim.setStartValue(start);self.anim.setEndValue(end);self.anim.start()

class Tile(QFrame):
    hover=Signal(int)
    def __init__(self,index,name,desc):
        super().__init__();self.index=index;self.setObjectName('layerTile')
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(47)
        box=QHBoxLayout(self);box.setContentsMargins(5,3,5,3);box.setSpacing(9)
        self.icon=QLabel();self.icon.setFixedSize(39,39);self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setStyleSheet('background:#101318;border-radius:3px')
        box.addWidget(self.icon)
        text=QVBoxLayout();text.setSpacing(0);box.addLayout(text,1)
        a=QLabel(name);a.setStyleSheet('color:#edf1f5;font-size:12px;font-weight:600')
        self.desc=QLabel(desc);self.desc.setStyleSheet('color:#a4b0ba;font-size:11px')
        text.addWidget(a);text.addWidget(self.desc)
        for w in (self.icon,a,self.desc):w.setAttribute(Qt.WA_TransparentForMouseEvents)
    def thumb(self,p):
        self.icon.setPixmap(p.scaled(39,39,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def enterEvent(self,e):
        super().enterEvent(e);self.hover.emit(self.index)
    def leaveEvent(self,e):
        super().leaveEvent(e);self.hover.emit(-1)

class Inspector(QScrollArea):
    changed=Signal(int)
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame);self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.setFixedWidth(205)
        body=QWidget();self.setWidget(body)
        self.setStyleSheet('QFrame#layerTile{background:#191d23;border-radius:5px;border:1px solid #252b32} QFrame#layerTile:hover{background:#213d37;border-color:#80dbb7}')
        box=QVBoxLayout(body);box.setContentsMargins(9,2,7,6);box.setSpacing(3)
        self.tiles=[]
        self.delay=QTimer(self);self.delay.setSingleShot(True)
        self.delay.timeout.connect(lambda:self.changed.emit(-1))
        def title(t):
            l=QLabel(t);l.setObjectName('tag');l.setFixedHeight(23);box.addWidget(l)
        def tile(t,desc):
            w=Tile(len(self.tiles),t,desc);w.hover.connect(self.hover);self.tiles.append(w);box.addWidget(w)
        title('RETINEX')
        tile('Illumination','Soft • EQ source')
        tile('Tone gain','Live • EV')
        box.addSpacing(3);title('RETINEX BANDS')
        tile('Detail gain','Live • EV')
        for i,desc in enumerate(('Finest','Fine','Small','Medium','Broad','Large','Coarsest')):
            tile('Band '+str(i+1),desc)
        box.addSpacing(3);title('GRADING MASKS')
        for name in ('Shadows','Midtones','Highlights'):tile(name,'Retinex weight')
        for i in (1,2):
            self.tiles[i].setToolTip('Cyan adds light • Amber removes light • Gray means no change')
        box.addStretch()
        self.clear()
    def hover(self,i):
        self.delay.stop()
        if i<0:self.delay.start(35)
        else:self.changed.emit(i)
    def clear(self):
        self.delay.stop();self.setEnabled(False)
        self.fixed={};self.live={};self.cache={}
        for w in self.tiles:w.icon.clear()
    def load(self,images,rot):
        self.rot=rot
        for index,a in zip((0,3,4,5,6,7,8,9),images):
            self.fixed[index]=a
            # Average unsigned strength for small thumbnails so opposite signs
            # cannot cancel as the finest bands are reduced to a few pixels.
            src=a if index==0 else cv2.absdiff(a,128)
            tiny=cv2.resize(src,self.thumbsize(a),interpolation=cv2.INTER_AREA)
            if index:
                ceiling=max(6.,float(np.percentile(tiny,98)))
                tiny=np.clip(15+tiny.astype('f')*(226/ceiling),0,255).astype('uint8')
            self.tiles[index].thumb(pixmap(tiny,rot))
        self.guide=self.fixed[0].astype('f')*.43+15
        self.tiny=cv2.resize(self.guide,self.thumbsize(self.guide),interpolation=cv2.INTER_AREA)
        self.setEnabled(True)
    def set_band(self,index,a):
        self.fixed[index]=a
        self.cache.pop(index,None)
        tiny=cv2.resize(cv2.absdiff(a,128),self.thumbsize(a),interpolation=cv2.INTER_AREA)
        ceiling=max(6.,float(np.percentile(tiny,98)))
        tiny=np.clip(15+tiny.astype('f')*(226/ceiling),0,255).astype('uint8')
        self.tiles[index].thumb(pixmap(tiny,self.rot))
    def grading_maps(self,masks):
        for i,m in enumerate(masks,10):
            a=cv2.convertScaleAbs(m,alpha=255)
            self.fixed[i]=a;self.cache.pop(i,None)
            thumb=cv2.resize(a,self.thumbsize(a),interpolation=cv2.INTER_AREA)
            self.tiles[i].thumb(pixmap(thumb,self.rot))
    def thumbsize(self,a):
        h,w=a.shape[:2];f=96/max(w,h)
        return max(1,round(w*f)),max(1,round(h*f))
    def update_gain(self,i,ev,enabled):
        self.live[i]=ev
        self.cache.pop(i,None)
        val=cv2.resize(ev,self.tiny.shape[::-1],interpolation=cv2.INTER_AREA)
        buf=gain_map(val,self.tiny,4.5 if i==1 else .22)
        self.tiles[i].desc.setText('Live • EV' if enabled else 'Off')
        self.tiles[i].thumb(pixmap(buf,self.rot))
    def image(self,i):
        if i not in self.cache:
            a=self.fixed[i] if i in self.fixed else gain_map(self.live[i],self.guide,4.5 if i==1 else .22)
            self.cache[i]=pixmap(a,self.rot)
        return self.cache[i]
    def hideEvent(self,event):
        self.delay.stop();self.changed.emit(-1);super().hideEvent(event)
