from pathlib import Path
from PySide6.QtCore import Qt, QAbstractListModel, QModelIndex
from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QListView, QListWidget, QMessageBox

from design import box,row,button,combo,label


class Matches(QAbstractListModel):
    def __init__(self,parent):
        super().__init__(parent)
        self.dialog=parent
        self.visible=[]

    def rowCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.visible)

    def flags(self,index):
        return super().flags(index) | Qt.ItemIsUserCheckable

    def data(self,index,role):
        if not index.isValid():
            return
        text=self.visible[index.row()]
        if role==Qt.CheckStateRole:
            return Qt.Checked if text in self.dialog.selection else Qt.Unchecked
        if role==Qt.DisplayRole:
            return text if text in self.dialog.pack.known else "Unknown   ·   "+text
        if role==Qt.ToolTipRole:
            return text

    def setData(self,index,value,role):
        if role!=Qt.CheckStateRole or not index.isValid():
            return False
        key=self.visible[index.row()]
        if Qt.CheckState(value)==Qt.Checked:
            self.dialog.selection[key]=None
        else:
            self.dialog.selection.pop(key,None)
        self.dataChanged.emit(index,index,[role])
        self.dialog.count()
        return True


class Picker(QDialog):
    def __init__(self,parent,pack,chosen):
        super().__init__(parent)
        self.setWindowTitle("Custom instruction library")
        self.setObjectName("root")
        bounds = self.screen().availableGeometry()
        self.resize(min(922,bounds.width()-32),min(650,bounds.height()-64))
        self.pack=pack
        self.selection=dict.fromkeys(chosen)
        body=box(self,12,22)
        top=row()
        top.addWidget(label(pack.title+" instructions","title"),1)
        top.addWidget(button("TXT template",lambda:self.save(True),"link"))
        top.addWidget(button("Import TXT",self.load))
        self.export=button("Export TXT",lambda:self.save(False))
        top.addWidget(self.export)
        body.addLayout(top)
        body.addWidget(label("Combine categories and distances. Earlier selections get alternate wordings first.","body",True))
        main=row()
        body.addLayout(main,1)
        self.groups=QListWidget()
        self.groups.setFixedWidth(238)
        self.groups.addItems([*pack.categories,"Selected"])
        self.groups.setCurrentRow(0)
        main.addWidget(self.groups)
        side=box()
        main.addLayout(side,1)
        tools=row()
        side.addLayout(tools)
        self.search=QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find Japanese text or a number")
        tools.addWidget(self.search,1)
        self.distance=combo([])
        self.distance.setFixedWidth(167)
        self.distance.addItem("Any distance",None)
        self.distance.addItem("No distance",0)
        for d in sorted(set(pack.distances.values())):
            if 0 < d <= 3000:
                self.distance.addItem(f"{d} m" if d<1000 else f"{d/1000:g} km",d)
        self.distance.addItem("Over 3 km",-1)
        tools.addWidget(self.distance)
        action=row()
        side.addLayout(action)
        self.results=label("","caption")
        action.addWidget(self.results,1)
        action.addWidget(button("Select matches",lambda:self.change(True),"link"))
        action.addWidget(button("Deselect matches",lambda:self.change(False),"link"))
        self.model=Matches(self)
        self.list=QListView()
        self.list.setModel(self.model)
        self.list.setUniformItemSizes(True)
        self.list.setStyleSheet("QListView{background:white;border:1px solid #daddea;border-radius:10px;padding:5px;} QListView::item{padding:7px;} QListView::item:selected{background:#eeebff;color:#382980;}")
        side.addWidget(self.list,1)
        footer=row()
        self.total=label("","heading")
        footer.addWidget(self.total,1)
        footer.addWidget(button("Clear all",self.clear,"link"))
        footer.addWidget(button("Cancel",self.reject))
        self.ok=button("Use selection",self.accept,"primary")
        footer.addWidget(self.ok)
        body.addLayout(footer)
        self.groups.currentRowChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        self.distance.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        category=self.groups.currentItem().text()
        self.model.beginResetModel()
        self.model.visible=list(self.pack.filter(category,self.distance.currentData(),self.search.text(),self.selection))
        self.model.endResetModel()
        self.count()

    def count(self):
        n=len(self.selection)
        unknown=sum(t not in self.pack.known for t in self.selection)
        self.total.setText(f"{n:,} selected"+(f"  ·  {unknown} unknown" if unknown else "")+
                           ("  ·  Limit 5,000" if n>5000 else ""))
        self.results.setText(f"{len(self.model.visible):,} matches")
        self.ok.setEnabled(0<n<=5000)
        self.export.setEnabled(self.ok.isEnabled())

    def change(self,include):
        for text in self.model.visible:
            if include:
                self.selection[text]=None
            else:
                self.selection.pop(text,None)
        self.refresh()

    def clear(self):
        self.selection.clear()
        self.refresh()

    def load(self):
        path,_=QFileDialog.getOpenFileName(self,"Replace selection from UTF-8 text","","Instructions (*.txt)")
        if not path:
            return
        try:
            texts,unknown=self.pack.import_list(Path(path))
            if unknown:
                warn=QMessageBox(self)
                warn.setWindowTitle("Unrecognized instructions")
                warn.setTextFormat(Qt.PlainText)
                warn.setText(f"{len(unknown)} of {len(texts)} lines have no exact match. Maps may never request them. Check punctuation and spaces.")
                warn.setDetailedText("\n".join(unknown))
                known=warn.addButton("Keep known only",QMessageBox.AcceptRole)
                known.setEnabled(len(unknown)!=len(texts))
                keep=warn.addButton("Include unknown",QMessageBox.ActionRole)
                cancel=warn.addButton(QMessageBox.Cancel)
                warn.setDefaultButton(cancel)
                warn.exec()
                if warn.clickedButton()==known:
                    texts=[t for t in texts if t in self.pack.known]
                elif warn.clickedButton()!=keep:
                    return
            self.selection=dict.fromkeys(texts)
            self.search.clear()
            self.distance.setCurrentIndex(0)
            self.groups.setCurrentRow(self.groups.count()-1)
            self.refresh()
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,"Check your text file",str(exc))

    def save(self,template):
        name="AniTTS-template.txt" if template else "AniTTS-custom.txt"
        path,_=QFileDialog.getSaveFileName(self,"Save instructions",name,"Instructions (*.txt)")
        if path:
            try:
                Path(path).write_text(self.pack.template() if template else "\n".join(self.selection)+"\n", encoding="utf-8-sig")
            except OSError as exc:
                QMessageBox.warning(self,"Could not save",str(exc))
