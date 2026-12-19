from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSlider

class FineSlider(QSlider):
    """Relative motion lets Alt change speed during a drag without jumping."""
    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:return super().mousePressEvent(e)
        self.setFocus();self.setSliderDown(True)
        self.last=e.position().x()
        self.posValue=float(self.value())
        span=max(self.width()-14,1)
        if not e.modifiers() & Qt.AltModifier and abs(self.last-7-span*(self.value()-self.minimum())/max(1,self.maximum()-self.minimum()))>9:
            self.setValue(round(self.minimum()+(self.last-7)*(self.maximum()-self.minimum())/span))
            self.posValue=float(self.value())
        e.accept()
    def mouseMoveEvent(self,e):
        if not self.isSliderDown():return
        motion=e.position().x()-self.last;self.last=e.position().x()
        speed=.1 if e.modifiers() & Qt.AltModifier else 1.
        self.posValue=max(self.minimum(),min(self.maximum(),self.posValue+motion*speed*(self.maximum()-self.minimum())/max(1,self.width()-14)))
        self.setValue(round(self.posValue));e.accept()
    def mouseReleaseEvent(self,e):
        if e.button()==Qt.LeftButton:self.setSliderDown(False);e.accept()
        else:super().mouseReleaseEvent(e)
