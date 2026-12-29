"""Per-user offline setup. Only files bound to this installer at build time are accepted."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QLineEdit, QProgressBar, QWidget

from design import CSS, button, card, box, label, row, symbol

FROZEN = getattr(sys, 'frozen', False)
HERE = Path(__file__).resolve().parent
KIT = Path(sys.executable).parent if FROZEN else HERE / "release/Offline setup"
META = json.loads(((HERE if FROZEN else HERE / "build") / "packages.json").read_text())


def install(dest, selected, report):
    if dest.exists():
        raise ValueError("This folder already exists. Choose a new folder to keep your current installation.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    total = sum(META[k]["size"] for k in selected)
    if shutil.disk_usage(dest.parent).free < total + (256 << 20):
        raise ValueError("There isn't enough space on this drive for the selected engines.")
    done = 0
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".studio-") as tmp:
        target = Path(tmp) / "app"
        target.mkdir()
        for key in selected:
            pkg = META[key]
            name = pkg["file"]
            with (KIT / name).open("rb") as stream:
                report(f"Checking {name}", int(done * 100 / total))
                if hashlib.file_digest(stream, "sha256").hexdigest() != pkg["digest"]:
                    raise ValueError(f"{name} does not match this version of setup. Get a fresh copy.")
                stream.seek(0)
                with zipfile.ZipFile(stream) as z:
                    last = -1
                    for entry in z.infolist():
                        out = target / entry.filename
                        if not out.resolve().is_relative_to(target.resolve()) or out.exists():
                            raise ValueError("Invalid package path")
                        out.parent.mkdir(exist_ok=True, parents=True)
                        with z.open(entry) as src, out.open("xb") as dst:
                            while chunk := src.read(4 << 20):
                                dst.write(chunk)
                                done += len(chunk)
                                n = int(done*100 / total)
                                if n != last:
                                    report(f"Installing {name[:-4]}   ·   {n}%", n)
                                    last = n
        if not (target / "AniTTS Studio.exe").is_file() or total != done:
            raise ValueError("Incomplete installation.")
        target.rename(dest)


class InstallThread(QThread):
    progress = Signal(str, int)

    def run(self):
        try:
            install(self.dest, self.selected, self.progress.emit)
        except Exception as exc:
            self.failure = str(exc)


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
        area.addWidget(label("Choose one or both engines. All files come from the offline kit. No administrator access is needed.", "body", True))
        pane = card(area)
        self.choices = {}
        for key, title in [("irodori","Irodori v5 Small   ·   CPU or NVIDIA"),("fish","Fish S1 Mini   ·   CPU")]:
            present = (KIT / META[key]["file"]).is_file()
            caption = f'{META[key]["size"]/1e9:.1f} GB' if present else "Archive missing"
            check = QCheckBox(f"{title}   ·   {caption}")
            check.setEnabled(present)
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
        area.addWidget(label("New installation folder","caption"))
        line = row()
        area.addLayout(line)
        self.folder = QLineEdit(str(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "AniTTS Studio"))
        line.addWidget(self.folder, 1)
        self.choose = button("Browse", self.browse)
        line.addWidget(self.choose)
        area.addStretch()
        self.status = label("Keep the setup EXE and package ZIP files together.", "body", True)
        area.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        area.addWidget(self.bar)
        self.start = button("Install",self.begin,"primary")
        area.addWidget(self.start)
        self.task = None
        self.update_size()

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self,"Choose a parent folder")
        if folder:
            self.folder.setText(str(Path(folder)/"AniTTS Studio"))

    def update_size(self):
        selected = self.selected()
        self.space.setText(f'{sum(META[k]["size"] for k in selected)/1e9:.1f} GB total including Studio and speech verification')
        self.start.setEnabled(len(selected)>1 and (KIT / META["app"]["file"]).is_file())

    def selected(self):
        return ["app"] + [k for k,c in self.choices.items() if c.isChecked()]

    def begin(self):
        dest = Path(self.folder.text().strip())
        if not dest.is_absolute() or dest.exists():
            self.status.setText("Choose a new folder with a full path. Existing installations are kept.")
            return
        self.task = InstallThread(self)
        self.task.selected = self.selected()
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
        if self.task.failure:
            self.status.setText(self.task.failure)
            self.folder.setEnabled(True)
            self.choose.setEnabled(True)
            for k,c in self.choices.items():
                c.setEnabled((KIT / META[k]["file"]).is_file())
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
