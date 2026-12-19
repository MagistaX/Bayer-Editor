import math,re
from precision import FineSlider
from PySide6.QtCore import Qt,Signal,QPointF
from PySide6.QtGui import QColor,QPainter,QPen,QConicalGradient,QRadialGradient
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,QSpinBox,QSlider

class Wheel(QWidget):
    picked=Signal(str)
    def __init__(self):
        super().__init__()
        self.setFixedSize(90,90);self.setCursor(Qt.CrossCursor)
        self.color=QColor('#FFFFFF')
        self.setToolTip('Drag to choose hue and saturation. Double-click to neutralize.')
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        con=QConicalGradient(45,45,0)
        for i in range(7):con.setColorAt(i/6,QColor.fromHsv((i*60)%360,255,255))
        p.setPen(Qt.NoPen);p.setBrush(con);p.drawEllipse(5,5,80,80)
        white=QRadialGradient(45,45,40);white.setColorAt(0,QColor('white'));white.setColorAt(1,QColor(255,255,255,0))
        p.setBrush(white);p.drawEllipse(5,5,80,80)
        t=math.radians(self.color.hsvHue());r=40*self.color.hsvSaturationF()
        point=QPointF(45+r*math.cos(t),45-r*math.sin(t))
        p.setBrush(self.color);p.setPen(QPen(QColor('#15191e'),3));p.drawEllipse(point,4,4)
        p.setPen(QPen(QColor('white'),1));p.drawEllipse(point,4,4);p.end()
    def pick(self,e):
        a=e.position().x()-45;b=45-e.position().y()
        self.picked.emit(QColor.fromHsv(round(math.degrees(math.atan2(b,a)))%360,min(255,round(math.hypot(a,b)*255/40)),255).name().upper())
    def mousePressEvent(self,e):self.pick(e)
    def mouseMoveEvent(self,e):
        if e.buttons()&Qt.LeftButton:self.pick(e)
    def mouseDoubleClickEvent(self,e):self.picked.emit('#FFFFFF')

def tag(text):
    w=QLabel(text);w.setObjectName('minor');w.setAlignment(Qt.AlignCenter);return w

class Grading(QWidget):
    changed=Signal()
    def __init__(self):
        super().__init__()
        self.items=[]
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(4)
        head=QHBoxLayout();layout.addLayout(head)
        title=tag('RETINEX GRADING');title.setObjectName('tag');head.addWidget(title);head.addStretch()
        reset=QPushButton('Reset');reset.setObjectName('flat');reset.clicked.connect(self.reset);head.addWidget(reset)
        row=QHBoxLayout();row.setSpacing(5);layout.addLayout(row)
        for i,name in enumerate(('Shadows','Midtones','Highlights')):
            col=QVBoxLayout();col.setSpacing(3);row.addLayout(col,1);col.addWidget(tag(name))
            wheel=Wheel();col.addWidget(wheel,0,Qt.AlignCenter)
            code=QLineEdit('#FFFFFF');code.setFixedWidth(93);code.setAlignment(Qt.AlignCenter)
            code.setAccessibleName(name+' HEX');code.setToolTip('Enter #RRGGBB or RRGGBB. Gray is neutral.')
            col.addWidget(code,0,Qt.AlignCenter)
            boxes=[]
            for key,low,default in [('Mix',0,35),('Light',-100,0)]:
                v=FineSlider(Qt.Horizontal);v.setFixedWidth(94);v.setRange(low,100);v.setValue(default)
                v.setAccessibleName(name+' '+key)
                v.setToolTip('Tint strength' if low==0 else 'Zone exposure in hundredths of a stop')
                caption=tag('');col.addWidget(caption)
                def display(n,label=caption,k=key):
                    label.setText(f'Mix  {n}%' if k=='Mix' else f'Light  {n/100:+.2f} EV')
                display(default)
                v.valueChanged.connect(display)
                v.valueChanged.connect(lambda _:self.changed.emit());col.addWidget(v,0,Qt.AlignCenter);boxes.append(v)
            self.items.append((wheel,code,*boxes))
            wheel.picked.connect(lambda text,i=i:self.set_hex(i,text))
            code.editingFinished.connect(lambda i=i:self.set_hex(i,self.items[i][1].text()))
            self.set_hex(i,'#FFFFFF')
        self.sliders=[]
        for title,lo,initial in [('Blending',0,50),('Balance',-100,0)]:
            r=QHBoxLayout();layout.addLayout(r);caption=tag(title);caption.setFixedWidth(68);r.addWidget(caption)
            v=FineSlider(Qt.Horizontal);v.setRange(lo,100);v.setValue(initial);r.addWidget(v,1)
            lab=tag(str(initial));lab.setFixedWidth(33);r.addWidget(lab)
            v.valueChanged.connect(lambda n,l=lab:l.setText(str(n)));v.valueChanged.connect(lambda _:self.changed.emit())
            self.sliders.append(v)
    def set_hex(self,i,text):
        wheel,code,mix,light=self.items[i]
        valid=re.fullmatch(r'#?([0-9a-fA-F]{6})',text.strip())
        if valid:wheel.color=QColor('#'+valid.group(1))
        val=wheel.color.name().upper()
        code.setText(val);wheel.update()
        code.setStyleSheet('QLineEdit {background:#22262c;border:1px solid #414750;border-left:4px solid '+val+';border-radius:4px;padding:3px;font-size:12px;} QLineEdit:focus{border-color:#89e3bf}')
        self.changed.emit()
    def settings(self):
        return (tuple((w.color.name().upper(),m.value(),v.value()) for w,c,m,v in self.items),self.sliders[1].value(),self.sliders[0].value())
    def reset(self):
        for i,(_,_,mix,light) in enumerate(self.items):
            self.set_hex(i,'#FFFFFF');mix.setValue(35);light.setValue(0)
        self.sliders[0].setValue(50);self.sliders[1].setValue(0)
