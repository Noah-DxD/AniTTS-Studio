"""Studio's visual components. All icons and waveform artwork are drawn locally."""
import math
from PySide6.QtCore import Qt, QPoint, QPointF, QRectF, QSize
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath, QPen,
                           QIcon, QPixmap, QBrush)
from PySide6.QtWidgets import (QLabel, QWidget, QFrame, QVBoxLayout, QHBoxLayout,
                               QPushButton, QComboBox, QSizePolicy, QMenu)

CSS = """
* {font-family:'Segoe UI'; font-size:14px; color:#1e2238;}
QWidget#root, QScrollArea, QWidget#page {background:#f4f5fa;border:none;}
QFrame#rail {background:#17192b;}
QLabel {background:transparent;}
QLabel#brand {color:white; font-size:20px; font-weight:700;}
QLabel#studio {color:#b4b1fb;font-size:11px;letter-spacing:3px;font-weight:700;}
QLabel#eyebrow {color:#777697; font-size:11px;letter-spacing:1.6px;font-weight:700;}
QLabel#onDark {color:#b9bdd2;font-size:13px;}
QLabel#title {font-size:29px;font-weight:700;letter-spacing:-0.8px;}
QLabel#heading {font-weight:650;font-size:17px;}
QLabel#caption {font-weight:600;font-size:13px;}
QLabel#body {color:#646981;font-size:14px;}
QLabel#small {color:#646981;font-size:12px;}
QLabel#ok {color:#13725a;background:#ddf6ee;border-radius:12px;padding:4px 11px;font-size:12px;font-weight:600;}
QLabel#white {color:white;font-weight:600;font-size:17px;}
QLabel#number {color:white;font-weight:650;font-size:32px;}
QLabel#jp {font-family:'Yu Gothic UI';font-weight:600;font-size:20px;}
QLabel#warning {color:#a04026; background:#fff0e8;padding:10px;border-radius:8px;}
QFrame#card {background:white;border:1px solid #e2e4ef;border-radius:16px;}
QFrame#drop {background:#f7f6ff;border:1px dashed #b5adea;border-radius:12px;}
QFrame#rule {background:#e8e9f1;max-height:1px;min-height:1px;}
QFrame#railRule {background:#303147;max-height:1px;min-height:1px;}
QPushButton {background:white;border:1px solid #dcdfea;border-radius:9px;padding:10px 15px;font-weight:600;}
QPushButton:hover {background:#f3f1ff;border-color:#9186eb;}
QPushButton:pressed {background:#e1dcff;}
QPushButton#primary {background:#6650d9;color:white;border:1px solid #604ccd;min-height:23px;}
QPushButton#primary:hover {background:#5341ba;}
QPushButton#link {background:transparent;border:none;color:#5843c0;padding:7px;}
QPushButton#link:hover {background:#eeebff;}
QPushButton#segment {padding:9px 5px;font-size:13px;}
QPushButton#segment:checked {background:#efecff;border:1px solid #7964e7;color:#5139c2;}
QPushButton:disabled,QPushButton#primary:disabled {background:#e9e9f1;border-color:#e4e6f0;color:#83869d;}
QPushButton#nav {font-weight:500;text-align:left;background:transparent;border:0;border-radius:9px;color:#c3c4da;padding:12px;}
QPushButton#nav:checked {color:white;background:#373452;font-weight:600;}
QPushButton#nav:hover {background:#2b2d46;}
QComboBox, QLineEdit {border:1px solid #dcdfea;background:white;border-radius:8px;padding:9px 11px;}
QComboBox {padding-right:27px;}
QComboBox:focus {border:1px solid #7964e7;}
QMenu {background:white;border:1px solid #d2d3e2;padding:4px;}
QMenu::item {padding:9px 22px 9px 30px;border-radius:5px;}
QMenu::item:selected {color:#4235a5;background:#edeaff;}
QMenu::item:disabled {color:#9295a9;}
QComboBox:hover,QLineEdit:focus {border-color:#9186eb;}
QComboBox::drop-down {width:23px;border:none;}
QComboBox QAbstractItemView {background:white;padding:6px;selection-background-color:#eeeaff;selection-color:#352884;}
QListWidget,QPlainTextEdit {background:white;border:1px solid #e0e1ec;border-radius:10px;padding:6px;outline:none;}
QListWidget::item {padding:10px;border-radius:6px;}
QListWidget::item:selected {color:#4935ac;background:#efedff;}
QListWidget::item:hover {background:#f4f3fc;}
QProgressBar {background:#e7e5f7;border:none;border-radius:5px;height:10px;}
QProgressBar::chunk {background:#7156e4;border-radius:5px;}
QScrollBar:vertical {width:9px;background:transparent;}
QScrollBar::handle:vertical {background:#c9cadd;min-height:36px;border-radius:4px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QToolTip {color:white;background:#222338;padding:6px;border:none;}
"""


def box(parent=None, gap=12, pad=0, horizontal=False):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setSpacing(gap)
    layout.setContentsMargins(pad, pad, pad, pad)
    return layout


def row(parent=None, gap=10, pad=0):
    return box(parent, gap, pad, True)


def label(text, style="body", wrap=False):
    item = QLabel(text)
    item.setTextFormat(Qt.PlainText)
    item.setObjectName(style)
    item.setWordWrap(wrap)
    return item


def card(layout, kind="card", pad=20, gap=12):
    item = QFrame()
    item.setObjectName(kind)
    layout.addWidget(item)
    return box(item, gap, pad)


def button(text, fn, style="", icon=""):
    item = QPushButton(text)
    item.setCursor(Qt.PointingHandCursor)
    item.setObjectName(style)
    if icon:
        item.setIcon(symbol(icon, "#e1defe" if style in ("nav","primary") else "#6c53d8"))
        item.setIconSize(QSize(20,20))
    item.clicked.connect(lambda: fn())
    return item


class Dropdown(QComboBox):
    def showPopup(self):
        # A plain menu has independent sizing and isn't clipped by the scroll area.
        if not self.count() or getattr(self,"popup",None):
            return
        menu = self.popup = QMenu(self)
        menu.setMinimumWidth(self.width())
        for i in range(self.count()):
            action = menu.addAction(self.itemText(i).replace("&","&&"))
            action.setEnabled(self.model().item(i).isEnabled())
            action.setCheckable(True)
            action.setChecked(i == self.currentIndex())
            action.triggered.connect(lambda checked=False, idx=i: self.choose(idx))
        menu.aboutToHide.connect(self.dismiss)
        menu.popup(self.mapToGlobal(QPoint(0,self.height()+3)))

    def choose(self, idx):
        self.setCurrentIndex(idx)
        self.activated.emit(idx)

    def dismiss(self):
        if getattr(self,"popup",None):
            self.popup.deleteLater()
            self.popup = None
        super().hidePopup()

    def hidePopup(self):
        if getattr(self,"popup",None):
            self.popup.close()
        else:
            super().hidePopup()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#696786"), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.translate(self.width()-18, self.height()/2)
        p.drawPolyline([QPointF(-4,-2),QPointF(0,2),QPointF(4,-2)])
        p.end()

    def wheelEvent(self, event):
        # Scrolling a small window should not change the engine or instruction count.
        event.ignore()


def combo(labels):
    widget = Dropdown()
    widget.addItems(labels)
    widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    widget.setMinimumContentsLength(5)
    widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    widget.setFocusPolicy(Qt.StrongFocus)
    return widget


def symbol(which, color="#e1defe"):
    image = QPixmap(72,72)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(3,3)
    p.setPen(QPen(QColor(color), 1.65, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if which == "logo":
        grad = QLinearGradient(0,0,24,24)
        grad.setColorAt(0,QColor("#ab89ff"))
        grad.setColorAt(1,QColor("#6545d7"))
        p.setBrush(grad)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0,0,24,24),7,7)
        p.setPen(QPen(QColor("white"),2,Qt.SolidLine,Qt.RoundCap))
        for x,y in enumerate([2,5,8,4,1.5]):
            p.drawLine(QPointF(5+x*3.5,12-y),QPointF(5+x*3.5,12+y))
    if which == "new":
        p.drawRoundedRect(QRectF(3,3,18,18),5,5)
        p.drawLine(8,12,16,12)
        p.drawLine(12,8,12,16)
    if which == "folder":
        p.drawPolyline([QPointF(x,y) for x,y in [(2,6),(9,6),(11,8),(22,8),(22,20),(2,20),(2,6)]])
        p.drawLine(3,11,21,11)
    if which == "chip":
        p.drawRoundedRect(QRectF(5,5,14,14),3,3)
        p.drawRect(9,9,6,6)
        for i in [8,12,16]:
            p.drawLine(i,2,i,5)
            p.drawLine(i,19,i,22)
            p.drawLine(2,i,5,i)
            p.drawLine(19,i,22,i)
    if which == "upload":
        p.drawPolyline([QPointF(x,y) for x,y in [(3,15),(3,20),(21,20),(21,15)]])
        p.drawLine(12,3,12,15)
        p.drawPolyline([QPointF(7,8),QPointF(12,3),QPointF(17,8)])
    if which == "play":
        p.drawPolygon([QPointF(6,4),QPointF(20,12),QPointF(6,20)])
    if which == "sound":
        for i,h in enumerate([2,6,9,5,3]):
            p.drawLine(4+4*i,12-h,4+4*i,12+h)
    p.end()
    return QIcon(image)


class Wave(QWidget):
    """Continuous family of waveform curves in the pack summary."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(104)
        self.setMinimumWidth(210)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        width = self.width()
        g = QLinearGradient(0,0,width,0)
        for t, c in [(0,"#7264e8"),(.32,"#b8a0ff"),(.66,"#ffadcf"),(1,"#e98fb3")]:
            g.setColorAt(t,QColor(c))
        for n in range(25):
            k = n / 24
            line = QPainterPath()
            line.moveTo(0,52)
            for x in range(1,width+1,2):
                u = x / width
                env = math.sin(math.pi*u) ** 1.6
                value = (math.sin(13*u+4*k)*26 + math.sin(26*u-3*k)*15 + 14*(k-.5))
                line.lineTo(x,52+env*value)
            p.setOpacity(.38 + .47 * k)
            p.setPen(QPen(QBrush(g), 1.1))
            p.drawPath(line)
        p.end()


class SummaryPanel(QWidget):
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0,0,self.width(),self.height())
        g.setColorAt(0, QColor("#2e2955"))
        g.setColorAt(1, QColor("#1b1d34"))
        p.setBrush(g)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(self.rect()),16,16)
        p.end()
