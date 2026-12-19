"""Kosai Bayer Master desktop application."""
import sys
import adobe
from engine import UP,DOWN
import grading
from grade_ui import Grading
from pathlib import Path
from PySide6.QtCore import Qt,QThread,Signal,QUrl,QSettings,QSize,QTimer,QRectF,QLocale
from PySide6.QtGui import (QImage,QPixmap,QTransform,QDesktopServices,QColor,QPainter,
    QPen,QIcon,QShortcut,QKeySequence,QPainterPath)
from PySide6.QtWidgets import (QApplication,QDialog,QScrollArea,QFrame,QSizePolicy,QWidget,QLabel,
    QPushButton,QListWidget,QListWidgetItem,QVBoxLayout,QHBoxLayout,QProgressBar,QComboBox,
    QSlider,QFileDialog,QMessageBox,QGraphicsView,QGraphicsScene,QSpinBox,QAbstractSpinBox)
from engine import (convert,cv2,np,MP,EXT,openraw,describe,rgb,shoulders,dimensions,
                    identity,BAYER_ERROR,CPU,SIMD)
from retinex import illumination,preview_state
from equalizer import Equalizer
from precision import FineSlider
from async_preview import Renderer
from layers import Fade,Inspector,gray_map,pixmap

STYLE="""
QWidget {color:#e1e5ea; font:13px "Segoe UI","DejaVu Sans"; background:transparent}
QWidget#root {background:#101216}
QFrame#top,QFrame#panel,QFrame#strip {background:#1a1d22}
QFrame#top {border-bottom:1px solid #30343a}
QFrame#panel {border-left:1px solid #30343a}
QFrame#strip {border-top:1px solid #30343a}
QFrame#line {background:#30343a}
QLabel#brand {font-size:17px; font-weight:650; color:white}
QLabel#minor {color:#abb4c1;font-size:12px}
QLabel#tag {color:#84e7c2;font-size:11px;font-weight:650;letter-spacing:1px}
QLabel#name {font-weight:600}
QPushButton,QComboBox,QSpinBox {background:#272b32; border:1px solid #383e46; border-radius:5px; padding:6px 10px}
QPushButton:checked{background:#243f39;color:#9af2ce;border-color:#4c8774}
QPushButton:hover,QComboBox:hover,QSpinBox:hover {background:#343a43; border-color:#505862}
QPushButton:pressed {background:#41545a}
QPushButton:focus,QComboBox:focus,QSpinBox:focus {border-color:#80dcbc}
QPushButton#flat {border:none;color:#b5bfc9;background:transparent;padding:6px}
QPushButton#flat:hover {color:#fff;background:#2a3039}
QPushButton#action {background:#8ae5c4;color:#10281f;font-weight:bold;border:none;padding:11px}
QPushButton#action:hover {background:#a8f6d9}
QPushButton:disabled,QPushButton#action:disabled {background:#262c32;color:#727d87}
QComboBox QAbstractItemView {background:#23272d;selection-background-color:#39544f;color:white}
QSpinBox {padding:3px 4px;font-size:12px}
QSpinBox#gain {color:#9af2ce;background:#223c36;border:1px solid #426a5d;font-weight:bold}
QSlider::groove:horizontal {height:4px;background:#383e47;border-radius:2px}
QSlider::sub-page:horizontal {background:#8cdabe;border-radius:2px}
QSlider::handle:horizontal {width:12px;height:12px;background:#e2ece9;margin:-4px 0;border-radius:6px}
QSlider#gain::handle:horizontal {width:14px;background:#85eec3;margin:-5px 0;border-radius:7px}
QListWidget {border:none;outline:none;background:#1a1d22}
QListWidget::item {background:#22262c;border:1px solid #32363d;padding:4px 10px;border-radius:6px}
QListWidget::item:selected {background:#253c38;border-color:#6ed9b3;color:#ccffea}
QScrollBar {background:transparent;border:none;width:7px;height:7px}
QScrollBar::handle {background:#414950;border-radius:3px;min-height:20px;min-width:20px}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0}
QToolTip,QMessageBox {background:#20242a;color:white}
QProgressBar {background:#2d3239;border:0;max-height:3px}
QProgressBar::chunk {background:#88e7c4}
"""
def label(text,kind='minor'):
    w=QLabel(text);w.setObjectName(kind);w.setTextFormat(Qt.PlainText);return w

def button(text,slot=None,kind=''):
    w=QPushButton(text);w.setObjectName(kind);w.setCursor(Qt.PointingHandCursor)
    if slot:w.clicked.connect(slot)
    return w

def layout(parent,vertical=False,pad=(0,0,0,0),gap=8):
    l=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    l.setContentsMargins(*pad);l.setSpacing(gap);return l

def row(parent,*items):
    r=layout(None);parent.addLayout(r)
    for i in items:
        if i is None:r.addStretch()
        elif isinstance(i,tuple):r.addWidget(*i)
        else:r.addWidget(i)
    return r

def panel(name):
    w=QFrame();w.setObjectName(name);return w

def mark():
    pix=QPixmap(60,60);pix.fill(Qt.transparent)
    painter=QPainter(pix);painter.setRenderHint(QPainter.Antialiasing);painter.setPen(Qt.NoPen)
    for i,col in enumerate(('#84e7c2','#e8f4ed','#4da68b','#84e7c2')):
        painter.setBrush(QColor(col))
        painter.drawRoundedRect(QRectF(2+30*(i%2),2+30*(i//2),25,25),5,5)
    painter.end();return pix

class Histogram(QWidget):
    def __init__(self):
        super().__init__();self.setFixedHeight(69);self.data=[]
        self.setToolTip('RGB distribution of the displayed preview')
    def show_image(self,buf=None):
        self.data=[]
        if buf is not None:
            for c in range(3):
                hist=np.bincount(buf[::3,::3,c].ravel(),minlength=256).astype('f')
                self.data.append(np.log1p(cv2.GaussianBlur(hist.reshape(1,-1),(7,1),1.2)[0]))
        self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing);w,h=self.width(),self.height()
        p.fillRect(self.rect(),QColor('#111418'));p.setPen(QColor('#282e36'))
        for j in range(1,4):p.drawLine(w*j//4,0,w*j//4,h)
        p.drawLine(0,h//2,w,h//2)
        if self.data:
            peak=max(1,float(np.max(self.data)))
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            for channel,col in zip(self.data,('#ef647e','#44d79b','#5b92ec')):
                path=QPainterPath();path.moveTo(0,h)
                for i,v in enumerate(channel):path.lineTo(w*i/255,h-2-float(v/peak)**2*(h-6))
                path.lineTo(w,h);fill=QColor(col);fill.setAlpha(92)
                p.fillPath(path,fill);p.setPen(QPen(QColor(col),.8));p.drawPath(path)
        p.end()

class Canvas(QGraphicsView):
    def __init__(self):
        super().__init__();self.setScene(QGraphicsScene(self));self.item=self.scene().addPixmap(QPixmap())
        self.item.setTransformationMode(Qt.SmoothTransformation);self.setFrameShape(QFrame.NoFrame)
        self.setBackgroundBrush(QColor('#0e1013'));self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.zoom=1.;self.message='Drop camera RAW files here or choose Add photos'
        self.setMinimumSize(230,165);self.setAcceptDrops(False)
    def drawForeground(self,p,rect):
        if self.message:
            p.save();p.resetTransform();p.setPen(QColor('#9eaab8'));p.drawText(self.viewport().rect(),Qt.AlignCenter|Qt.TextWordWrap,self.message);p.restore()
    def show_pic(self,pic):
        changed=self.item.pixmap().size()!=pic.size()
        self.message='';self.item.setPixmap(pic)
        if changed:self.setSceneRect(self.item.boundingRect());self.fit()
    def clear_pic(self,text):
        self.item.setPixmap(QPixmap());self.message=text;self.viewport().update()
    def fit(self):
        self.zoom=1.
        if not self.item.pixmap().isNull():self.fitInView(self.item,Qt.KeepAspectRatio)
    def magnify(self,k):
        if self.item.pixmap().isNull():return
        new=min(10,max(1,self.zoom*k))
        if new==1:self.fit()
        else:self.scale(new/self.zoom,new/self.zoom);self.zoom=new
    def wheelEvent(self,e):
        self.magnify(1.22 if e.angleDelta().y()>0 else 1/1.22);e.accept()
    def mouseDoubleClickEvent(self,e):self.fit() if self.zoom>1 else self.magnify(2)
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if self.zoom==1:self.fit()

def preview(p):
    with openraw(p) as r:
        d=describe(r,p)
        if not d['bayer']:raise ValueError(BAYER_ERROR)
        rot={3:180,5:-90,6:90}.get(r.sizes.flip,0)
        y,x=d['y'],d['x']
        data=r.raw_image_visible[y:y+d['h']//2*2,x:x+d['w']//2*2]
        layers=[];state=[];grade_field=[]
        maps=illumination(data,d['black'],d['white'],d['wb'],d['cfa'],True,layers,cache=state,grade_field=grade_field)
        pic=rgb(r,d)
        h,w=pic.shape[:2];scale=min(1,1800/max(w,h))
        def small(a):return cv2.resize(a,(round(w*scale),round(h*scale)),interpolation=cv2.INTER_AREA)
        proxy=(small(maps[0]),small(maps[1]),*maps[2:5],tuple(small(a) for a in maps[5]))
        images=[gray_map(layer,(round(w*scale),round(h*scale)),i) for i,layer in enumerate(layers)]
        base=small(pic).astype('f')/65535
        full=(base,proxy,preview_state(state,small),small(grading.coordinate(grade_field[0])))
        return base,proxy,rot,d,identity(p),images,full

class Loader(QThread):
    loaded=Signal(object,object,str)
    def run(self):
        try:self.loaded.emit(self.path,preview(self.path),'')
        except Exception as e:self.loaded.emit(self.path,None,str(e))

class Importer(QThread):
    ready=Signal(object,object)
    def run(self):
        valid=[];bad=[]
        for p in self.paths:
            try:
                with openraw(p) as r:
                    if not describe(r,p)['bayer']:raise ValueError(BAYER_ERROR)
                    valid.append(p)
            except Exception as e:bad.append(f'{p.name} — {e}')
        self.ready.emit(valid,bad)

class Worker(QThread):
    step=Signal(int,int,str)
    result=Signal(int,bool,str)
    def run(self):
        for i,p in enumerate(self.paths):
            try:
                def report(n):
                    stage='Reading RAW' if n<5 else 'Applying adjustments' if n<12 else 'Resampling' if n<82 else 'Verifying' if n<96 else 'Saving'
                    self.step.emit(i,int((100*i+n)/len(self.paths)),stage)
                dst=convert(p,self.folder,report,**self.params)
                self.result.emit(i,True,str(dst))
            except Exception as e:self.result.emit(i,False,str(e))
            if self.isInterruptionRequested():break

class Studio(QWidget):
    def __init__(self):
        super().__init__();self.setObjectName('root')
        self.setWindowTitle('Kosai Bayer Master 10.2 Experimental');self.setWindowIcon(QIcon(mark()))
        self.settings=QSettings('Kosai','Bayer Master')
        self.setAcceptDrops(True);self.setStyleSheet(STYLE)
        self.paths=[];self.estimate=None;self.busy=False;self.loading=False
        self.folder=None;self.controls=[];self.knobs=[];self.jobs=[]
        self.generation=0;self.seq=0;self.shown=0;self.settled=0;self.sources=None
        self.renderer=Renderer(self);self.renderer.frame.connect(self.present)
        self.band=-1
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.render)
        self.resize(min(1320,int(self.screen().availableGeometry().width()*.94)),min(900,int(self.screen().availableGeometry().height()*.92)))
        frame=layout(self,True,gap=0)
        top=panel('top');frame.addWidget(top)
        logo=label('');logo.setPixmap(mark().scaled(26,26,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.addbtn=button('+  Add photos',self.pick);self.addbtn.setShortcut('Ctrl+O')
        self.addbtn.setToolTip('Import Bayer RAW files  •  Ctrl+O')
        self.cpu=label('SIMD  '+SIMD);self.cpu.setToolTip(CPU)
        header=layout(top,True,(18,10,18,10))
        row(header,logo,label('Kosai Bayer Master','brand'),label('  /  10.2 Experimental'),None,self.cpu,label('    '),self.addbtn)
        main=layout(None,gap=0);frame.addLayout(main,1)
        left=layout(None,True,gap=0);main.addLayout(left,1)
        tools=layout(None,True,(16,6,12,6));left.addLayout(tools)
        self.title=label('No photo selected','name');self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.canvas=Canvas()
        self.fade=Fade(self.canvas);self.base=QPixmap();self.active=-1
        self.inspect=Inspector();self.inspect.changed.connect(self.show_layer)
        self.layers_button=button('Layers');self.layers_button.setCheckable(True)
        self.layers_button.setChecked(True);self.layers_button.toggled.connect(self.inspect.setVisible)
        self.layers_button.setToolTip('Show or hide the layer inspector')
        self.compare=button('Hold to compare');self.compare.pressed.connect(self.render);self.compare.released.connect(self.render)
        self.eq=Equalizer();self.eq.changed.connect(self.schedule)
        self.controls.append(self.eq)
        self.eq.graph.started.connect(self.begin_band)
        self.eq.graph.finished.connect(self.end_band)
        self.eq.preview.toggled.connect(lambda on:None if on else self.end_band())
        self.eqbutton=button('EQ');self.eqbutton.setCheckable(True);self.eqbutton.setChecked(True)
        self.eqbutton.setToolTip('Show or hide the Laplacian equalizer. Gain and Blur stay active.')
        self.eqbutton.toggled.connect(self.eq.setVisible)
        row(tools,self.layers_button,self.eqbutton,(self.title,1),button('−',lambda:self.canvas.magnify(.8),'flat'),button('Fit',self.canvas.fit,'flat'),button('+',lambda:self.canvas.magnify(1.25),'flat'),self.compare)
        viewer=layout(None,gap=3);left.addLayout(viewer,1)
        viewer.addWidget(self.inspect);viewer.addWidget(self.canvas,1)
        self.note=label('Hover over a layer to inspect it. Move away to return to the photo.')
        self.note.setStyleSheet('font-size:11px;color:#b7c2ce;padding:4px 12px')
        self.note.setWordWrap(True);self.note.setFixedHeight(42)
        left.addWidget(self.note)
        self.legend=QWidget()
        legend=layout(self.legend,False,(12,3,12,3),12)
        for color,text in [('#38ddf7','+ Brighter'),('#ffa341','− Darker'),('#acb3ba','0 Unchanged')]:
            swatch=label('●  '+text)
            swatch.setStyleSheet('font-size:12px;font-weight:600;color:'+color)
            legend.addWidget(swatch)
        self.scale_info=label('±4.50 EV');legend.addStretch();legend.addWidget(self.scale_info)
        policy=self.legend.sizePolicy();policy.setRetainSizeWhenHidden(True);self.legend.setSizePolicy(policy)
        self.legend.hide();left.insertWidget(left.count()-1,self.legend)
        self.brightness=FineSlider(Qt.Horizontal);self.brightness.setRange(-20,60)
        self.brightness.setToolTip('Preview only. Hold Alt to drag at 1/10 speed.')
        self.brightval=label('0.0 EV','name');self.brightval.setFixedWidth(63)
        self.quality=label('Ready');self.quality.setFixedWidth(56)
        self.brightness.valueChanged.connect(self.schedule)
        lineview=layout(None,True,(15,0,14,2),0);left.addLayout(lineview)
        self.low=FineSlider(Qt.Horizontal);self.low.setRange(0,100)
        self.low.setToolTip('Preview only. Lift dark tones and compress highlights before display clipping.')
        self.low.valueChanged.connect(self.schedule)
        self.lowval=label('0%','name');self.lowval.setFixedWidth(42)
        self.quality.setFixedWidth(35)
        row(lineview,label('BRIGHTNESS','tag'),(self.brightness,1),self.brightval,label('LOW CONTRAST','tag'),(self.low,1),self.lowval)
        self.viewnote=label('')
        self.viewnote.setText('Preview only  •  Neither slider affects export')
        row(lineview,self.viewnote,None,button('Reset view',self.reset_view,'flat'),self.quality)
        left.addWidget(self.eq)
        strip=panel('strip');left.addWidget(strip)
        bottom=layout(strip,True,(14,4,14,8),2)
        self.count=label('QUEUE   0','tag');self.meta=label('')
        self.meta.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.remove=button('Remove',self.delete,'flat');self.remove.setToolTip('Remove the selected photo from the queue')
        row(bottom,self.count,(self.meta,1),self.remove)
        self.list=QListWidget();self.list.setAcceptDrops(False);self.list.setFlow(QListWidget.LeftToRight)
        self.list.setHorizontalScrollMode(QListWidget.ScrollPerPixel);self.list.setWrapping(False)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff);self.list.setFixedHeight(70)
        self.list.setIconSize(QSize(45,46));self.list.setSpacing(2);self.list.currentRowChanged.connect(self.select)
        bottom.addWidget(self.list)
        side=panel('panel');side.setFixedWidth(367);main.addWidget(side)
        deck=layout(side,True,(0,0,0,0),0)
        scroll=QScrollArea();scroll.setFrameShape(QFrame.NoFrame);scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        pane=QWidget();scroll.setWidget(pane);deck.addWidget(scroll,1)
        right=layout(pane,True,(18,14,18,10),6)
        self.hist=Histogram();self.ev=label('RGB')
        row(right,label('HISTOGRAM','tag'),None,self.ev);right.addWidget(self.hist)
        def line():
            rule=panel('line');rule.setFixedHeight(1);right.addSpacing(4);right.addWidget(rule);right.addSpacing(4)
        def knob(name,maximum=100,default=0,minimum=0):
            title=label(name,'name' if maximum==300 else 'text');title.setFixedWidth(106)
            bar=FineSlider(Qt.Horizontal);bar.setRange(minimum,maximum);bar.setValue(default);bar.setMinimumWidth(80)
            box=QSpinBox();box.setRange(minimum,maximum);box.setButtonSymbols(QAbstractSpinBox.NoButtons)
            box.setAlignment(Qt.AlignCenter);box.setFixedWidth(52);box.setValue(default);box.setKeyboardTracking(False)
            if maximum==300:
                box.setSuffix('%');box.setObjectName('gain');bar.setObjectName('gain')
                title.setToolTip('Scales all three detail amounts together. 100% is the original response.')
            bar.valueChanged.connect(box.setValue);box.valueChanged.connect(bar.setValue)
            bar.valueChanged.connect(self.schedule)
            self.knobs.append((bar,box,default));self.controls.extend([bar,box])
            bar.caption=title
            row(right,title,(bar,1),box);return bar
        line();row(right,label('WHITE BALANCE','tag'),None,label('Relative to As Shot'))
        self.temp=knob('Temperature',minimum=-100)
        self.tint=knob('Tint',minimum=-100)
        for bar,text,colors in [(self.temp,'Cool to warm',('#679dff','#ffc476')),(self.tint,'Green to magenta',('#78ce9a','#e493da'))]:
            bar.setToolTip(text+' • Saved as editable DNG white balance')
            bar.setStyleSheet('QSlider::groove:horizontal {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 '+colors[0]+',stop:0.5 #828990,stop:1 '+colors[1]+')} QSlider::sub-page:horizontal {background:transparent}')
        line();self.zero=button('Reset all',self.reset_all,'flat')
        row(right,label('TONE','tag'),None,self.zero)
        self.tone=[knob(s) for s in ['Highlights','Shadows','White shoulder','Black shoulder']]
        self.punch=knob('Shadow Punch',300,100)
        self.punch.caption.setToolTip('Scales all seven Retinex bands within Shadows. Set to 0% for base lift only.')
        self.punch.setToolTip(self.punch.caption.toolTip())
        line();row(right,label('DETAIL','tag'),None,label('7-band Laplacian'))
        self.gain=knob('Global Strength',300,100)
        self.detail=[knob(s) for s in ['Highlights','Midtones','Shadows']]
        self.gaininfo=label('');self.gaininfo.setWordWrap(True);right.addWidget(self.gaininfo)
        line();self.grade=Grading()
        self.grade.changed.connect(self.schedule);self.controls.append(self.grade)
        right.addWidget(self.grade)
        line();row(right,label('OUTPUT','tag'),None,label('Bayer DNG  •  16-bit'))
        self.profile=QComboBox();self.profile.addItems(['Kosai Linear','Standard'])
        self.res=QComboBox();self.res.addItems(['Native size','6 MP','12 MP','24 MP','42 MP'])
        self.up=QComboBox();self.up.addItems(UP)
        self.down=QComboBox();self.down.addItems(DOWN)
        self.up.setToolTip('Used only for enlargement. Each Bayer position is processed separately.')
        self.down.setToolTip('Used only for reduction. Area averages the source footprint.')
        for name,field in [('Profile',self.profile),('Resolution',self.res),('Upscaler',self.up),('Downscaler',self.down)]:
            key=label(name,'text');key.setFixedWidth(100);row(right,key,(field,1))
        self.res.currentIndexChanged.connect(self.sizeinfo)
        self.up.currentIndexChanged.connect(self.sizeinfo)
        self.down.currentIndexChanged.connect(self.sizeinfo)
        self.info=label('');right.addWidget(self.info)
        self.choose=button('Choose folder…',self.location)
        self.source=button('Use source folder',lambda:self.setfolder(None),'flat')
        row(right,(self.choose,1),self.source)
        self.dest=label('');self.dest.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);right.addWidget(self.dest)
        right.addStretch()
        self.go=button('Export Bayer DNG',self.start,'action')
        action=layout(None,True,(18,8,18,10),5);deck.addLayout(action)
        self.target=QComboBox();self.target.addItems(['Save DNG only','Photoshop','Lightroom'])
        self.target.setToolTip('Save DNGs first, then open successful exports together in the chosen desktop application.')
        self.browse=button('…',self.choose_app);self.browse.setFixedWidth(36)
        self.browse.setToolTip('Locate the selected Adobe application manually')
        self.target.currentIndexChanged.connect(self.export_caption)
        row(action,label('Export to','text'),(self.target,1),self.browse)
        action.addWidget(self.go)
        self.controls.extend([self.target,self.browse,self.up,self.down])
        self.bar=QProgressBar();self.bar.setTextVisible(False);frame.addWidget(self.bar)
        footer=layout(None,True,(15,3,14,3));frame.addLayout(footer)
        self.status=label('Ready');self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.stop=button('Stop after current photo',self.cancel,'flat');self.stop.hide()
        self.open=button('Open output folder',self.showfolder,'flat')
        row(footer,(self.status,1),self.stop,self.open)
        self.controls.extend([self.addbtn,self.remove,self.choose,self.source,self.res,self.zero,self.profile,self.list])
        self.setfolder(self.saved('output') if self.settings.value('custom',False,type=bool) else None)
        self.lock(False);self.schedule()
    def saved(self,key):
        name=self.settings.value(key,'',type=str)
        return Path(name) if name and Path(name).is_dir() else None
    def setfolder(self,path):
        self.folder=path
        if path:self.settings.setValue('output',str(path))
        self.settings.setValue('custom',bool(path));self.settings.sync()
        text=str(path) if path else 'Next to each source file'
        self.dest.setToolTip(text);self.dest.setText(self.dest.fontMetrics().elidedText(text,Qt.ElideMiddle,305))
    def pick(self):
        filt='Camera RAW ('+' '.join('*.'+x for x in EXT)+');;All files (*)'
        paths=QFileDialog.getOpenFileNames(self,'Add camera RAW files',str(self.saved('input') or Path.home()),filt)[0]
        if paths:self.add(paths)
    def location(self):
        start=self.saved('output') or self.saved('input') or Path.home()
        p=QFileDialog.getExistingDirectory(self,'Select export folder',str(start))
        if p:self.setfolder(Path(p))
    def showfolder(self):
        p=self.folder or self.paths[max(0,self.list.currentRow())].parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
    def dragEnterEvent(self,e):
        if not self.busy and e.mimeData().hasUrls():e.acceptProposedAction()
    def dropEvent(self,e):
        if not self.busy:self.add([u.toLocalFile() for u in e.mimeData().urls()])
    def job(self,w):
        self.jobs.append(w)
        def clean():
            self.jobs.remove(w);w.deleteLater()
        w.finished.connect(clean);w.start()
    def add(self,files):
        if self.busy:return
        photos=list(dict.fromkeys(Path(f).resolve() for f in files if f and Path(f).is_file()))
        if not photos:return
        self.settings.setValue('input',str(photos[-1].parent));self.settings.sync()
        photos=[p for p in photos if p not in self.paths]
        if not photos:return
        self.lock(True);self.status.setText('Checking camera RAW files…')
        w=Importer(self);w.paths=photos;w.ready.connect(self.imported);self.job(w)
    def imported(self,valid,bad):
        for p in valid:
            self.paths.append(p);item=QListWidgetItem(p.name);item.setToolTip(str(p));item.setSizeHint(QSize(195,56))
            self.list.addItem(item)
        self.lock(False);self.status.setText('Ready')
        if valid:self.list.setCurrentRow(len(self.paths)-1)
        if bad:QMessageBox.warning(self,'Unsupported files','\n'.join(bad[:10]))
    def lock(self,busy):
        self.busy=busy
        for c in self.controls:c.setEnabled(not busy)
        self.go.setEnabled(bool(self.paths) and not busy and not self.loading)
        self.open.setEnabled(bool(self.paths));self.remove.setEnabled(bool(self.paths) and not busy)
        self.count.setText(f'QUEUE   {len(self.paths)}   ')
        self.export_caption()
        self.compare.setEnabled(self.estimate is not None)
    def export_caption(self):
        app=self.target.currentText() if self.target.currentIndex()>0 else ''
        self.browse.setEnabled(bool(app) and not self.busy)
        count=f'{len(self.paths)} DNGs' if len(self.paths)>1 else 'DNG'
        self.go.setText(f'Export {count} to {app}' if app else ('Export Bayer DNG' if len(self.paths)<2 else f'Export {count}'))
    def choose_app(self):
        app=self.target.currentText()
        if app not in adobe.APPS:return None
        current=self.settings.value('apps/'+app,'',type=str)
        start=Path(current).parent if current else Path('C:/Program Files/Adobe')
        path=QFileDialog.getOpenFileName(self,'Locate Adobe '+app+' application (.exe)',str(start),'Windows applications (*.exe)')[0]
        if not path:return None
        p=Path(path)
        if not p.is_file() or p.suffix.lower()!='.exe':
            QMessageBox.warning(self,'Invalid application','Select an installed Windows application (.exe).');return None
        self.settings.setValue('apps/'+app,str(p));self.settings.sync()
        return p
    def delete(self):
        i=self.list.currentRow()
        if i>=0:
            self.list.blockSignals(True);self.paths.pop(i);self.list.takeItem(i)
            self.list.blockSignals(False);self.select(self.list.currentRow());self.lock(False)
    def selected(self):
        i=self.list.currentRow()
        return self.paths[i] if 0<=i<len(self.paths) else None
    def select(self,i):
        self.generation+=1;self.sources=None;self.timer.stop();self.band=-1
        self.quality.setText('Ready');self.grade_key=None
        self.legend.hide()
        self.active=-1;self.fade.reset();self.inspect.clear();self.base=QPixmap()
        self.note.setText('Hover over a layer to inspect it. Move away to return to the photo.')
        p=self.selected();self.estimate=None;self.hist.show_image();self.ev.setText('RGB');self.meta.clear()
        self.title.setText(p.name if p else 'No photo selected');self.sizeinfo()
        self.canvas.clear_pic('Preparing RAW preview…' if p else 'Drop camera RAW files here or choose Add photos')
        self.compare.setEnabled(False)
        if self.loading:return
        if p:
            self.loading=True;self.go.setEnabled(False)
            w=Loader(self);w.path=p;w.loaded.connect(self.loaded);self.job(w)
    def loaded(self,path,data,error):
        self.loading=False
        if self.selected()!=path:
            self.select(self.list.currentRow());self.lock(self.busy);return
        if error:
            self.canvas.clear_pic('Preview unavailable');self.status.setText(error)
        else:
            self.sources=data[6];self.grade_key=None
            self.estimate=data[:5];_,maps,rot,d,ident=self.estimate
            self.inspect.load(data[5],rot)
            self.ev.setText(f'H {maps[2]:.2f}   S {maps[3]:.2f} EV')
            self.meta.setText(f'{ident[1]}    /    {d["w"]} × {d["h"]}')
            self.sizeinfo();self.render()
        self.lock(self.busy)
    def sizeinfo(self):
        if self.estimate is None:self.info.setText('Dimensions follow the source aspect ratio');return
        d=self.estimate[3]
        w,h=dimensions(d['w']//2*2,d['h']//2*2,MP[self.res.currentIndex()])
        area=d['w']//2*2*(d['h']//2*2)
        method='Native' if w*h==area else (self.up.currentText() if w*h>area else self.down.currentText())
        self.info.setText(f'{w} × {h}   •   {w*h/1e6:.2f} MP   •   ~{2*w*h/1e6:.0f} MB   •   {method}')
    def schedule(self):
        k=self.gain.value()
        self.gaininfo.setText('EQ shapes Detail and Shadow Punch.' if not any(x.value() for x in self.detail) else
            ('Detail bypassed' if not k else f'{k/100:.2f}× detail   •   Global Strength affects Detail'))
        self.lowval.setText(f'{self.low.value()}%')
        self.brightval.setText(f'{self.brightness.value()/10:+.1f} EV')
        if self.sources is not None and not self.timer.isActive():self.timer.start(16)
    def reset_view(self):
        self.brightness.setValue(0);self.low.setValue(0)
    def reset_all(self):
        self.reset_view()
        self.eq.reset()
        self.grade.reset()
        for bar,box,default in self.knobs:bar.setValue(default)
        self.schedule()
    def params(self):
        h,s,w,b=[k.value() for k in self.tone]
        return dict(upscale=self.up.currentText(),downscale=self.down.currentText(),temperature=self.temp.value(),tint=self.tint.value(),softness=self.eq.blur_values(),punch=self.punch.value(),grade=self.grade.settings(),eq=self.eq.values(),mp=MP[self.res.currentIndex()],strength=h,shadow=s,W=w,B=b,global_strength=self.gain.value(),
                    details=tuple(k.value() for k in self.detail),profile=self.profile.currentIndex()==0)
    def hint(self):
        i=self.active
        self.legend.setVisible(i in (1,2))
        self.scale_info.setText('±4.50 EV' if i==1 else '±0.22 EV')
        if i<0:
            msg=('Low Contrast preview  •  Shadows are lifted and highlights compressed for inspection.' if self.low.value() else 'Linear RAW preview  •  No display gamma. Shadows may appear darker than a camera JPEG.')
        elif i==0:msg='Soft Retinex illumination  /  Source for the seven bands. Tone and grading retain the original light estimate.'
        elif i in (1,2):
            name='Retinex tone' if i==1 else 'Laplacian detail'
            msg=name+' gain  /  '
            if self.inspect.tiles[i].desc.text()=='Off':msg+='Increase the corresponding sliders to see an effect.'
            else:msg+='Stronger color means a larger change. The scale shows where the display saturates.'
        elif i>=10:
            zone=('Shadows','Midtones','Highlights')[i-10]
            msg=f'{zone} grading  /  Global Retinex illumination. White applies full tint and light, black applies none.'
        else:
            msg=f'Band {i-2} of 7  /  After Blur, before Gain • Light = positive, dark = negative. Each band has its own display scale.'
        self.note.setText(msg)
    def show_layer(self,i):
        if self.band>=0 or self.estimate is None or self.base.isNull() or self.active==i:return
        self.active=i
        if i==-1:
            # The original may be a composite after moving directly between tiles.
            if self.canvas.item.pixmap().cacheKey()!=self.base.cacheKey():
                current=self.canvas.item.pixmap().copy()
                p=QPainter(current);p.setOpacity(self.fade.overlay.opacity())
                p.drawPixmap(0,0,self.fade.overlay.pixmap());p.end()
                self.canvas.item.setPixmap(self.base);self.fade.overlay.setPixmap(current)
                self.fade.overlay.setOpacity(1.)
            self.fade.show()
        else:self.fade.show(self.inspect.image(i))
        self.hint()
    def begin_band(self,i):
        if not self.eq.preview.isChecked() or self.sources is None or self.base.isNull():return
        self.inspect.delay.stop();self.active=-1;self.fade.reset();self.legend.hide()
        self.band=i
        self.fade.overlay.setPixmap(self.inspect.image(i+3))
        self.fade.overlay.setOpacity(1.)
        self.render()
    def end_band(self):
        if self.band<0:return
        self.band=-1;self.fade.reset();self.canvas.show_pic(self.base)
        self.hint();self.render()
    def render(self):
        self.timer.stop()
        if self.sources is None:return
        self.seq+=1
        if not self.renderer.isRunning():self.renderer.start()
        before=self.compare.isDown()
        self.compare.setText('Original' if before else 'Hold to compare')
        if self.band>=0:
            i=self.band
            self.note.setText(f'Band {i+1} of 7   •   Gain {self.eq.values()[i]}%   •   Blur {self.eq.blur_values()[i]}%   •   Gray = neutral   •   Release to return to the photo')
        self.renderer.submit((self.generation,self.seq,self.band,self.sources,self.params(),before,self.brightness.value(),self.low.value()))
    def present(self,message):
        (gen,seq,band),options,result,error=message
        if self.sources is None or gen!=self.generation or seq<=self.shown or band!=self.band:return
        if error:
            self.status.setText('Preview failed  /  '+error);return
        self.shown=seq
        pic,_,rot,_,_=self.estimate
        if band>=0:
            self.fade.overlay.setPixmap(pixmap(result,rot));self.fade.overlay.setOpacity(1.)
            return
        buf,tone_ev,detail_ev,zones,band_images=result
        for idx,img in enumerate(band_images,3):
            if self.inspect.fixed.get(idx) is not img:self.inspect.set_band(idx,img)
        first=self.base.isNull()
        self.quality.setText('Full')
        self.hist.show_image(buf)
        self.inspect.update_gain(1,tone_ev,bool(options['strength'] or options['shadow']))
        self.inspect.update_gain(2,detail_ev,bool(any(options['details']) and options['global_strength']))
        key=options['grade'][1:]
        if self.grade_key!=key:
            self.grade_key=key;self.inspect.grading_maps(zones)
        self.base=pixmap(buf,rot)
        self.canvas.show_pic(self.base)
        if first:
            self.canvas.fit()
            self.list.currentItem().setIcon(QIcon(self.base.scaled(72,72,Qt.KeepAspectRatio,Qt.SmoothTransformation)))
        if self.active>=0:
            self.fade.reset();self.fade.overlay.setPixmap(self.inspect.image(self.active));self.fade.overlay.setOpacity(1.)
        self.settled=seq
        self.hint()
    def start(self):
        if self.busy or self.loading or not self.paths:return
        if self.folder and not self.folder.is_dir():
            QMessageBox.warning(self,'Missing output folder','Select another output folder.');return
        self.successful=[];self.exe=None
        if self.target.currentIndex()>0:
            app=self.target.currentText()
            self.exe=adobe.detect(app,self.settings.value('apps/'+app,'',type=str)) or self.choose_app()
            if not self.exe:
                self.status.setText('Export cancelled. Select an application or choose Save DNG only.');return
        self.lock(True);self.bar.setValue(0);self.done=0;self.errors=[]
        self.stop.show();self.stop.setEnabled(True)
        for i,p in enumerate(self.paths):
            item=self.list.item(i);item.setText(p.name);item.setForeground(QColor('#e7eeee'))
        w=self.w=Worker(self);w.paths=self.paths.copy();w.folder=self.folder;w.params=self.params()
        w.step.connect(self.updatebar);w.result.connect(self.result);w.finished.connect(self.finish);self.job(w)
    def updatebar(self,i,n,text):
        self.bar.setValue(n);self.status.setText(f'{i+1} of {len(self.paths)}     {text}     {n}%')
    def result(self,i,ok,msg):
        item=self.list.item(i);item.setText(('✓   ' if ok else '×   ')+self.paths[i].name)
        item.setToolTip(msg);item.setForeground(QColor('#8be7c0' if ok else '#ffac98'))
        if ok:self.done+=1;self.successful.append(Path(msg))
        else:self.errors.append(self.paths[i].name+' — '+msg)
    def cancel(self):
        self.w.requestInterruption();self.stop.setEnabled(False)
    def finish(self):
        self.lock(False);self.stop.hide()
        self.status.setText(f'{self.done} exported    /    {len(self.errors)} failed    /    {len(self.paths)-self.done-len(self.errors)} remaining')
        if self.exe and self.successful:
            app=self.target.currentText()
            try:
                adobe.launch(self.exe,self.successful)
                suffix='   •   Check Import in Lightroom' if app=='Lightroom' else '   •   Sent to Photoshop'
                self.status.setText(self.status.text()+suffix)
            except (OSError,ValueError) as err:
                QMessageBox.warning(self,'Could not open '+app,'The DNG files were saved. Check the application path using the … button.\n'+str(err))
        if self.errors:QMessageBox.warning(self,'Export errors','\n'.join(self.errors[:8]))
    def closeEvent(self,e):
        if any(j.isRunning() for j in self.jobs):
            self.status.setText('Please wait for the current task to finish before closing.');e.ignore()
        else:
            self.timer.stop();self.band=-1;self.sources=None
            self.renderer.shutdown();self.settings.sync();e.accept()

def welcome(parent):
    dlg=QDialog(parent);dlg.setObjectName('root');dlg.setWindowTitle('Kosai Bayer Master')
    dlg.setFixedWidth(466)
    col=layout(dlg,True,(26,24,26,24),14)
    col.addWidget(label('KOSAI BAYER MASTER    /    RAW WORKFLOW','tag'))
    col.addWidget(label('Before you start editing','brand'))
    for text in [
        'Kosai Bayer Master prepares your RAW files for further development in Lightroom, Camera Raw or another RAW editor.',
        'The linear preview can look dark, flat or muted because it skips the usual display gamma and camera tone curve. Your finished photo may look different.',
        'Use Brightness to inspect shadows. Raise Low Contrast to keep bright details visible. Both controls affect only the preview and histogram.']:
        body=label(text,'text');body.setWordWrap(True);col.addWidget(body)
    ok=button('Start editing',dlg.accept,'action');ok.setDefault(True);col.addWidget(ok)
    dlg.exec()

if __name__=='__main__':
    QLocale.setDefault(QLocale(QLocale.English,QLocale.UnitedStates))
    app=QApplication(sys.argv);app.setStyle('Fusion')
    win=Studio();win.show();welcome(win);win.add(sys.argv[1:]);sys.exit(app.exec())
