"""Desktop controls for explicit package changes and resuming interrupted transfers."""
from pathlib import Path
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QMessageBox, QProgressBar, QScrollArea, QWidget

from design import box,row,button,card,label
from downloads import Network, Paused, Transfer, catalog
from versions import active, installed, location, number, compatible, select, remove, using

BUNDLED = Path(__file__).resolve().parent / "assets/engines.json"


def access():
    field = QLineEdit()
    field.setEchoMode(QLineEdit.Password)
    field.setPlaceholderText("GitHub token if not signed in with GitHub CLI")
    field.setToolTip("Use Contents read access for Noah-DxD/AniTTS-Studio only. The token stays in memory.")
    return field


class Task(QThread):
    progress = Signal(str,int)

    def __init__(self,parent,action):
        super().__init__(parent)
        self.action = action
        self.error = ""

    def run(self):
        try:
            self.action(self)
        except Paused:
            self.error = "Paused. Choose the same download again to resume."
        except Exception as exc:
            self.error = str(exc) or "Download failed. Retry to resume."


class Manager(QDialog):
    def __init__(self,parent,runtime,data,kit=None):
        super().__init__(parent)
        self.runtime,self.data,self.kit = runtime,data,kit
        self.saved = data / "engines.json"
        self.history = data / "Projects"
        self.task = None
        self.setWindowTitle("Downloads and engine versions")
        self.setObjectName("root")
        self.resize(855,650)
        area = box(self,12,22)
        area.addWidget(label("Engine manager","title"))
        area.addWidget(label("New projects use the active version. Existing projects keep their original engine. Updates are optional.","body",True))
        tools = row()
        self.token = access()
        tools.addWidget(self.token,1)
        self.check = button("Check for updates",self.refresh)
        self.offline = button("Offline kit",self.choose)
        tools.addWidget(self.check)
        tools.addWidget(self.offline)
        area.addLayout(tools)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        area.addWidget(self.scroll,1)
        self.status = label("Checks use your GitHub CLI login or a read-only token. Studio does not save tokens.","small",True)
        area.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.hide()
        area.addWidget(self.bar)
        line = row()
        area.addLayout(line)
        self.cache = data / "Downloads"
        self.clear = button("Clear cached downloads",self.clear_cache,"link")
        line.addWidget(self.clear)
        line.addStretch()
        self.cancel = button("Pause",self.pause)
        self.cancel.hide()
        line.addWidget(self.cancel)
        self.done_btn = button("Done",self.accept,"primary")
        line.addWidget(self.done_btn)
        self.draw()

    def draw(self):
        packages = catalog(BUNDLED,self.saved)
        host = QWidget()
        host.setObjectName("page")
        area = box(host,10)
        for engine in ("irodori","fish"):
            current = active(self.runtime,engine)
            have = installed(self.runtime,engine)
            releases = {v:p for (k,v),p in packages.items() if k==engine}
            versions = sorted(set(have)|set(releases),key=number,reverse=True)
            for version in versions:
                pkg = releases.get(version)
                pane = card(area,pad=14,gap=6)
                line = row()
                pane.addLayout(line)
                title = pkg["label"] if pkg else engine.title()
                line.addWidget(label(f"{title}   ·   {version}", "heading"),1)
                if version in have:
                    if current==version:
                        line.addWidget(label("Active","ok"))
                    else:
                        caption = "Roll back" if number(version)<number(current) else "Use version"
                        line.addWidget(button(caption,lambda k=engine,v=version:self.activate(k,v)))
                    folder = location(self.runtime,engine,version)
                    bundled = folder==self.runtime/engine
                    count = len(list(using(self.history,engine,version)))
                    if not bundled:
                        b = button("Remove",lambda k=engine,v=version:self.delete(k,v),"link")
                        b.setEnabled(not count and (current!=version or len(have)==1))
                        b.setToolTip("Switch versions first. Versions used by saved projects are protected.")
                        line.addWidget(b)
                    detail = "Included with the portable build" if bundled else "Installed"
                    detail += f"   ·   {count} saved projects"
                elif compatible(pkg):
                    local = self.kit and (self.kit/pkg["offline"]["name"]).is_file()
                    title = "Update" if current and number(version)>number(current) else "Install"
                    if local:
                        title += " offline"
                    line.addWidget(button(title,lambda p=pkg:self.download(p),"primary"))
                    detail = f"{pkg['offline']['unpacked']/1e9:.2f} GB installed"
                else:
                    detail = "Requires a compatible Studio update"
                if pkg:
                    detail += "   ·   " + " / ".join(pkg["devices"]).upper() + "   ·   " + ", ".join(pkg["languages"])
                pane.addWidget(label(detail,"small",True))
        area.addStretch()
        self.scroll.setWidget(host)

    def choose(self):
        path = QFileDialog.getExistingDirectory(self,"Folder containing engine ZIP files")
        if path:
            self.kit=Path(path)
            self.status.setText("Using verified archives where available in "+path)
            self.draw()

    def activate(self,engine,version):
        select(self.runtime,engine,version)
        self.status.setText(f"New {engine} projects will use {version}.")
        self.draw()

    def delete(self,engine,version):
        if QMessageBox.question(self,"Remove version",f"Remove {engine} {version} from this installation? Exported voices will stay.",
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            try:
                remove(self.runtime,self.history,engine,version)
                self.status.setText("Removed "+version)
            except (ValueError,OSError) as exc:
                self.status.setText(str(exc))
            self.draw()

    def clear_cache(self):
        if QMessageBox.question(self,"Clear downloads","Clear cached and partial downloads? Installed versions will stay.",
                                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            import re
            for path in self.cache.glob("*"):
                if re.fullmatch(r"[a-f0-9]{64}(\.part)?",path.name) and path.is_file():
                    path.unlink()
            self.status.setText("Download cache cleared.")

    def refresh(self):
        net = Network(self.token.text())
        self.start(lambda task:net.refresh(BUNDLED,self.saved),"Checking GitHub for updates…")

    def download(self,pkg):
        net = Network(self.token.text())
        def run(task):
            tx=Transfer(self.cache,task.progress.emit,task.isInterruptionRequested,net)
            tx.install(pkg,self.runtime,self.kit)
        self.start(run,"Preparing download…")

    def start(self,action,msg):
        if self.task:
            return
        self.task=Task(self,action)
        self.task.progress.connect(self.progress)
        self.task.finished.connect(self.finished_task)
        self.status.setText(msg)
        self.busy(True)
        self.task.start()

    def busy(self,flag):
        self.bar.setVisible(flag)
        self.bar.setValue(0)
        self.cancel.setVisible(flag)
        for control in (self.offline,self.token,self.check,self.done_btn,self.scroll,self.clear):
            control.setEnabled(not flag)

    def pause(self):
        if self.task:
            self.task.requestInterruption()
            self.status.setText("Pausing after the current read…")

    def progress(self,text,percent):
        self.status.setText(text)
        self.bar.setValue(percent)

    def finished_task(self):
        self.busy(False)
        self.status.setText(self.task.error or "Ready. Select any installed version for new projects.")
        self.task.deleteLater()
        self.task=None
        self.draw()

    def reject(self):
        if self.task:
            self.pause()
        else:
            super().reject()
