"""Per-user setup with offline and resumable download sources."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from downloads import Network, Paused, Transfer, validate
from manager import access
from versions import compatible, number

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QLineEdit, QProgressBar, QWidget

from design import CSS, button, card, box, label, row, symbol

FROZEN = getattr(sys, 'frozen', False)
HERE = Path(__file__).resolve().parent
KIT = Path(sys.executable).parent if FROZEN else HERE / "release/Offline setup"
ENGINE_CATALOG = validate(json.loads((HERE / "assets/engines.json").read_text(encoding="utf-8")))
BASE = json.loads(((HERE if FROZEN else HERE / "build") / "base.json").read_text())
META = {"app": BASE}
for name in ("irodori","fish"):
    META[name] = max((p for (k,v),p in ENGINE_CATALOG.items() if k==name and compatible(p)),
                     key=lambda p:number(p["version"]))
CACHE = Path(os.environ["LOCALAPPDATA"]) / "AniTTS Studio/Downloads"


def install(dest, selected, report, token="", paused=lambda:False, kit=KIT):
    if dest.exists():
        raise ValueError("Choose a new folder to keep your current installation.")
    dest.parent.mkdir(parents=True,exist_ok=True)
    total = sum(META[k]["offline"]["unpacked"] for k in selected)
    if shutil.disk_usage(dest.parent).free < total + (256 << 20):
        raise ValueError("Not enough space on this drive for the selected engines.")
    network = Network(token)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix=".studio-") as tmp:
        target = Path(tmp)/"app"
        for i,k in enumerate(selected):
            def progress(text,percent):
                report(text, (100*i+percent)//len(selected))
            transfer = Transfer(CACHE,progress,paused,network)
            if k=="app":
                transfer.materialize(BASE,target,kit)
            else:
                transfer.install(META[k],target/"runtime",kit)
        if paused():
            raise Paused()
        target.rename(dest)


class InstallThread(QThread):
    progress = Signal(str, int)

    def run(self):
        try:
            install(self.dest, self.selected, self.progress.emit, self.token, self.isInterruptionRequested)
        except Paused:
            self.failure = "Paused. Choose Install again to resume."
        except Exception as exc:
            self.failure = str(exc)
        finally:
            self.token = ""


class Setup(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AniTTS Studio Setup")
        self.setWindowIcon(symbol("logo"))
        self.setObjectName("root")
        self.resize(578,526)
        area = box(self, 15, 26)
        area.addWidget(label("ANITTS   /   WINDOWS", "eyebrow"))
        area.addWidget(label("Install AniTTS Studio", "title"))
        area.addWidget(label("Choose an engine. Setup uses nearby ZIP files first and downloads any missing packages.", "body", True))
        pane = card(area)
        self.choices = {}
        for key, title in [("irodori","Irodori v5 Small   ·   CPU or NVIDIA"),("fish","Fish S1 Mini   ·   CPU")]:
            pkg = META[key]
            present = (KIT / pkg["offline"]["name"]).is_file()
            caption = f'{pkg["offline"]["unpacked"]/1e9:.1f} GB'
            check = QCheckBox(f"{title}   ·   {caption}" + ("   ·   Offline" if present else ""))
            self.choices[key] = check
            pane.addWidget(check)
        for option in self.choices.values():
            if option.isEnabled():
                option.setChecked(True)
                break
        for option in self.choices.values():
            option.toggled.connect(self.update_size)
        self.space = label("", "small")
        pane.addWidget(self.space)
        self.token=access()
        area.addWidget(self.token)
        area.addWidget(label("Private GitHub access uses your signed-in GitHub CLI or a read-only token. Tokens are never saved.", "small",True))
        area.addWidget(label("New installation folder","caption"))
        line = row()
        area.addLayout(line)
        self.folder = QLineEdit(str(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "AniTTS Studio"))
        line.addWidget(self.folder, 1)
        self.choose = button("Browse", self.browse)
        line.addWidget(self.choose)
        area.addStretch()
        self.status = label("No administrator access required. Keep all offline ZIP files beside setup.", "body", True)
        area.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        area.addWidget(self.bar)
        self.start = button("Install",self.begin,"primary")
        area.addWidget(self.start)
        self.pause_btn = button("Pause download",self.pause)
        self.pause_btn.hide()
        area.addWidget(self.pause_btn)
        self.task = None
        self.update_size()

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self,"Choose a parent folder")
        if folder:
            self.folder.setText(str(Path(folder)/"AniTTS Studio"))

    def update_size(self):
        selected = self.selected()
        installed=sum(META[k]["offline"]["unpacked"] for k in selected)
        needed=sum(sum(x["size"] for x in META[k].get("archive",{}).get("parts",[])+META[k].get("files",[]))
                   for k in selected if not (KIT/META[k]["offline"]["name"]).is_file())
        self.space.setText(f"{installed/1e9:.1f} GB installed   ·   Up to {needed/1e9:.2f} GB downloaded and cached")
        self.start.setEnabled(len(selected)>1)
        self.token.setVisible(needed>0)

    def pause(self):
        self.task.requestInterruption()
        self.status.setText("Pausing after the current read…")

    def selected(self):
        return ["app"] + [k for k,c in self.choices.items() if c.isChecked()]

    def begin(self):
        dest = Path(self.folder.text().strip())
        if not dest.is_absolute() or dest.exists():
            self.status.setText("Choose a new folder with a full path. Existing installations are kept.")
            return
        self.task = InstallThread(self)
        self.task.selected = self.selected()
        self.task.token = self.token.text()
        self.token.setEnabled(False)
        self.pause_btn.show()
        self.task.dest = dest
        self.task.failure = None
        self.task.progress.connect(self.progress)
        self.task.finished.connect(self.done)
        for widget in [self.folder,self.choose,self.start,*self.choices.values()]:
            widget.setEnabled(False)
        self.bar.show()
        self.task.start()

    def progress(self, text, n):
        self.status.setText(text)
        self.bar.setValue(n)

    def done(self):
        self.pause_btn.hide()
        self.token.setEnabled(True)
        if self.task.failure:
            self.status.setText(self.task.failure)
            self.folder.setEnabled(True)
            self.choose.setEnabled(True)
            for k,c in self.choices.items():
                c.setEnabled(True)
            self.bar.hide()
            self.update_size()
            return
        self.status.setText("Installation complete. You can move the whole application folder together.")
        self.start.setText("Open AniTTS Studio")
        self.start.clicked.disconnect()
        self.start.clicked.connect(self.launch)
        self.start.setEnabled(True)

    def launch(self):
        os.startfile(self.task.dest / "AniTTS Studio.exe")
        self.close()

    def closeEvent(self, event):
        if self.task and self.task.isRunning():
            self.pause()
            event.ignore()
        else:
            event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    window = Setup()
    if "--self-test" in sys.argv:
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
        app.processEvents()
        if not window.start.isEnabled():
            raise SystemExit(2)
        window.close()
    else:
        window.show()
        app.exec()
