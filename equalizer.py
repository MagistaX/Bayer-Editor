"""Seven linked columns with separate gain and blur curves."""
import math
from PySide6.QtCore import Qt,Signal,QPointF
from PySide6.QtGui import QColor,QPainter,QPen,QPainterPath,QLinearGradient
from PySide6.QtWidgets import QWidget,QSpinBox,QHBoxLayout,QVBoxLayout,QLabel,QPushButton

class Curve(QWidget):
    started=Signal(int)
    finished=Signal()
    def __init__(self,boxes):
        super().__init__()
        self.boxes=boxes;self.blur=False
        self.setFixedHeight(67)
        self.setCursor(Qt.SizeVerCursor)
        self.setToolTip('Alt + drag for precision. Double-click a column to reset the selected parameter.')
        self.drag=None
    def column(self,x):
        return max(0,min(6,int(7*x/max(1,self.width()))))
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w=self.width();step=w/7
        pts=[]
        for i,box in enumerate(self.boxes):
            v=box.value()
            y=60-.52*v if self.blur else (34-26*math.log10(v/100) if v>=100 else 34+(100-v)*.26)
            pts.append(QPointF((i+.5)*step,y))
        p.setPen(QPen(QColor('#435454'),1,Qt.DashLine))
        baseline=60 if self.blur else 34
        p.drawLine(0,baseline,w,baseline)
        for pt in pts:
            p.setPen(QColor('#2e383f'));p.drawLine(QPointF(pt.x(),5),QPointF(pt.x(),63))
        path=QPainterPath(pts[0])
        for a,b in zip(pts,pts[1:]):
            mid=(a.x()+b.x())/2
            path.cubicTo(mid,a.y(),mid,b.y(),b.x(),b.y())
        area=QPainterPath(path)
        area.lineTo(pts[-1].x(),66);area.lineTo(pts[0].x(),66);area.closeSubpath()
        grad=QLinearGradient(0,0,0,67);grad.setColorAt(0,QColor(97,153,255,85) if self.blur else QColor(72,207,167,85));grad.setColorAt(1,QColor(72,207,167,4))
        p.fillPath(area,grad)
        p.setPen(QPen(QColor('#91bcff' if self.blur else '#82dfbc'),2));p.drawPath(path)
        p.setBrush(QColor('#17201f'))
        for pt in pts:p.drawEllipse(pt,4.5,4.5)
        p.end()
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag=self.column(e.position().x())
            self.started.emit(self.drag)
            self.last=e.position().y()
            v=self.boxes[self.drag].value()
            self.offset=.52*v-26 if self.blur else (26*math.log10(v/100) if v>=100 else (v-100)*.26)
            if not e.modifiers() & Qt.AltModifier:
                self.offset=34-self.last
                self.mouseMoveEvent(e)
    def mouseMoveEvent(self,e):
        if self.drag is not None:
            y=e.position().y()
            speed=.1 if e.modifiers() & Qt.AltModifier else 1.
            d=self.offset=max(-26,min(26,self.offset+(self.last-y)*speed))
            self.last=y
            self.boxes[self.drag].setValue(round((26+d)/.52 if self.blur else (100*10**(d/26) if d>=0 else 100+d/.26)))
    def mouseReleaseEvent(self,e):
        self.drag=None;self.finished.emit()
    def mouseDoubleClickEvent(self,e):
        self.finished.emit();self.drag=None;self.boxes[self.column(e.position().x())].setValue(0 if self.blur else 100)

class Equalizer(QWidget):
    changed=Signal()
    def __init__(self):
        super().__init__()
        col=QVBoxLayout(self);col.setContentsMargins(12,2,12,6);col.setSpacing(2)
        top=QHBoxLayout();col.addLayout(top)
        title=QLabel('LAPLACIAN EQ');title.setObjectName('tag');top.addWidget(title)
        top.addStretch()
        self.preview=QPushButton('Band Preview');self.preview.setCheckable(True)
        self.preview.setToolTip('Show the selected band during Gain or Blur drags. Release to return to the photo. Alt + drag for precision.')
        top.addWidget(self.preview);top.addStretch()
        self.hint=QLabel('Detail + Shadow Punch')
        self.hint.setObjectName('minor');top.addWidget(self.hint);top.addStretch()
        reset=QPushButton('Reset EQ');reset.setObjectName('flat');reset.clicked.connect(self.reset);top.addWidget(reset)
        self.boxes=[];self.blurs=[];self.tabs=[]
        self.graph=Curve(self.boxes)
        def row():
            layout=QHBoxLayout();layout.setSpacing(0);col.addLayout(layout)
            return layout
        chart=row();chart.addSpacing(64);chart.addWidget(self.graph,1)
        labels=row();labels.addSpacing(64)
        for i in range(7):
            label=QLabel(('1  Fine','2','3','4','5','6','7  Broad')[i])
            label.setObjectName('minor');label.setAlignment(Qt.AlignCenter);labels.addWidget(label,1)
        for idx,(title,boxes,color) in enumerate([('Gain',self.boxes,'#8fe4c4'),('Blur',self.blurs,'#9ec6ff')]):
            line=row()
            tab=QPushButton(title);tab.setCheckable(True);tab.setFixedSize(64,24)
            tab.setStyleSheet('QPushButton {padding:1px;color:'+color+'} QPushButton:checked {border-color:'+color+';background:#25313c}')
            tab.clicked.connect(lambda _,n=idx:self.select(n))
            tab.setToolTip('Edit the '+title+' curve. Double-click a point to reset it.')
            self.tabs.append(tab);line.addWidget(tab)
            for i in range(7):
                box=QSpinBox();box.setRange(0,100 if idx else 1000);box.setValue(0 if idx else 100)
                box.setSuffix('%');box.setFixedSize(61,24);box.setAlignment(Qt.AlignCenter)
                box.setStyleSheet('QSpinBox {padding:1px;color:'+color+'}')
                box.setButtonSymbols(QSpinBox.NoButtons);box.setKeyboardTracking(False)
                box.setAccessibleName(f'Band {i+1} {title}')
                note='Softens this band only. Broad bands can spread halos farther. Reduce Gain to weaken them.' if idx else '100% keeps the adaptive weight. 0% mutes this band.'
                box.setToolTip(f'Band {i+1}  •  '+note)
                box.valueChanged.connect(lambda _,n=idx:self.notify(n))
                boxes.append(box)
                cell=QHBoxLayout();cell.addWidget(box,0,Qt.AlignCenter);line.addLayout(cell,1)
        self.select(0)
    def select(self,index):
        self.graph.drag=None
        self.graph.blur=bool(index)
        self.graph.boxes=self.blurs if index else self.boxes
        for i,t in enumerate(self.tabs):t.setChecked(i==index)
        self.graph.update()
    def notify(self,index):
        if self.graph.blur!=bool(index):self.select(index)
        self.graph.update();self.changed.emit()
    def values(self):return tuple(b.value() for b in self.boxes)
    def blur_values(self):return tuple(b.value() for b in self.blurs)
    def reset(self):
        for b in self.boxes:b.setValue(100)
        for b in self.blurs:b.setValue(0)
        self.select(0)
