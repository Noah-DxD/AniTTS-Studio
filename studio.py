"""AniTTS Studio for Windows. The GUI has no models or network dependencies."""
import ctypes
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import tempfile
import uuid
import wave
import winsound

from PySide6.QtCore import Qt, QTimer, QUrl, QLockFile, QStandardPaths
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFileDialog, QFrame, QLineEdit, QListWidget,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QScrollArea, QStackedWidget, QWidget)
from design import CSS, Wave, SummaryPanel, box, button, card, combo, label, row, symbol
from project import SAMPLE, VARIETY, create, exportable, from_sample, profile, read, sha, write
from instructions import JAPANESE
from manager import Manager
from terms import confirm, notices
from picker import Picker
from versions import active, installed, location, pinned, STUDIO

ROOT = Path(__file__).resolve().parent
FROZEN = getattr(sys, 'frozen', False)
INSTALL = Path(sys.executable).parent if FROZEN else ROOT / "release" / "AniTTS Studio 0.3.0"
RUNTIME = INSTALL / "runtime"
LIBRARY = JAPANESE.items
COUNTS = JAPANESE.meta["sizes"]
LIMIT = JAPANESE.meta["wordingLimit"]
DATA = Path(os.environ["LOCALAPPDATA"]) / "AniTTS Studio"
HISTORY = DATA / "Projects"
SPEECH_NOTICE = ("Speech quality and accuracy depend on the selected engine. "
                 "Studio’s checks can miss errors. Listen to every instruction before approving it.")
DATA.mkdir(parents=True, exist_ok=True)
HISTORY.mkdir(exist_ok=True)


def gpu_info():
    try:
        # The renderer uses CUDA device zero.
        gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total",
                                       "--format=csv,noheader,nounits"], text=True, timeout=4,
                                      creationflags=subprocess.CREATE_NO_WINDOW).splitlines()[0]
        name, mem = gpu.rsplit(",", 1)
        return name.replace("NVIDIA GeForce ", "").replace(" Laptop GPU", ""), int(mem)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return "", 0


def duration(seconds):
    m = round(seconds / 60)
    if seconds < 60:
        return f"{round(seconds)} sec"
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m} min"


def reveal(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def page(title, subtitle=""):
    frame = QWidget()
    frame.setObjectName("page")
    stack = box(frame, 17, 30)
    header = box(gap=4)
    header.addWidget(label(title, "title"))
    if subtitle:
        header.addWidget(label(subtitle, "body", True))
    stack.addLayout(header)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(frame)
    return scroll, stack


def pair(layout, title, value, dark=False):
    line = row()
    line.addWidget(label(title, "onDark" if dark else "body"), 1)
    amount = label(value, "white" if dark else "caption")
    line.addWidget(amount)
    layout.addLayout(line)
    return amount


def status(cfg, results):
    if results.get("active") or not results:
        return "Paused"
    return f"{len(results['clips']):,} verified"


def missing(engine, version=None):
    items = ["python/python.exe", "java/bin/java.exe", "lib/benchmark.jar", "sensevoice/model.int8.onnx",
             "sensevoice/tokens.txt", "scripts/job.py", "bin/ffmpeg.exe"]
    version = version or active(RUNTIME,engine)
    if not version or version not in installed(RUNTIME,engine):
        return [engine+" "+(version or "engine")]
    directory = location(RUNTIME,engine,version)
    files = ("python/python.exe","revision","hf/hub") if engine == "irodori" else ("dac_decoder.onnx","slow_prefill.onnx")
    return ([s for s in items if not (RUNTIME / s).exists()] +
            [s for s in files if not (directory/s).exists()])



class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AniTTS Studio")
        self.setWindowIcon(symbol("logo"))
        bounds = self.screen().availableGeometry()
        self.setMinimumSize(min(940,bounds.width()-32),min(600,bounds.height()-64))
        self.resize(min(1170,bounds.width()-32), min(750,bounds.height()-64))
        self.setAcceptDrops(True)
        self.source = None
        self.samples = tempfile.TemporaryDirectory(prefix="studio-samples-")
        self.custom = []
        self.folder = None
        self.gpu, self.vram = gpu_info()
        self.process = None
        self.pages = QStackedWidget()
        self.action = ""
        self.finished_audio = set()
        self.playback = QTimer(self)
        self.playback.setSingleShot(True)
        self.playback.timeout.connect(self.heard)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = row(root, 0)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(203)
        nav = box(rail, 7, 17)
        logo = row(gap=10)
        icon = label("")
        icon.setPixmap(symbol("logo").pixmap(41,41))
        logo.addWidget(icon)
        brand = box(gap=0)
        brand.addWidget(label("AniTTS", "brand"))
        brand.addWidget(label("STUDIO","studio"))
        logo.addLayout(brand,1)
        nav.addSpacing(10)
        nav.addLayout(logo)
        nav.addSpacing(34)
        nav.addWidget(label("   WORKSPACE", "eyebrow"))
        nav.addSpacing(2)
        self.nav = []
        for i, (title, icon) in enumerate([("New voice pack","new"),("Projects","folder"),("Downloads","chip")]):
            b = button("  "+title, lambda i=i: self.go(i), "nav", icon)
            b.setCheckable(True)
            nav.addWidget(b)
            self.nav.append(b)
        nav.addStretch()
        rule = QFrame()
        rule.setObjectName("railRule")
        nav.addWidget(rule)
        nav.addSpacing(4)
        nav.addWidget(button("Licenses and privacy", lambda: notices(self), "nav"))
        nav.addWidget(label(f"  v{STUDIO}   /   Public beta", "onDark"))
        layout.addWidget(rail)
        layout.addWidget(self.pages, 1)
        self.build_new()
        self.go(0)

    def alert(self, message):
        QMessageBox.warning(self, "AniTTS Studio", str(message))

    def go(self, index):
        if self.process:
            return
        self.stop_audio()
        if index == 0:
            self.pages.setCurrentIndex(0)
            self.estimate()
        else:
            self.show_page(self.projects() if index == 1 else self.engines(), index)
        for i,b in enumerate(self.nav):
            b.setChecked(index == i)

    def show_page(self, widget, active=1):
        while self.pages.count() > 1:
            old = self.pages.widget(1)
            self.pages.removeWidget(old)
            old.deleteLater()
        self.pages.addWidget(widget)
        self.pages.setCurrentWidget(widget)
        for i,b in enumerate(self.nav):
            b.setChecked(i == active)

    def build_new(self):
        view, area = page("Create a voice pack", "Build an offline Japanese navigation library from a voice profile or audio sample.")
        grid = row(gap=20)
        area.addLayout(grid)
        left = box(gap=14)
        right = box(gap=13)
        grid.addLayout(left, 17)
        grid.addLayout(right, 10)
        voice = card(left)
        voice_header = row()
        voice_header.addWidget(label("Voice profile", "heading"),1)
        voice_header.addWidget(button("Use an audio sample",self.new_sample,"link"))
        voice.addLayout(voice_header)
        strip = QFrame()
        strip.setObjectName("drop")
        voice.addWidget(strip)
        content = row(strip, 10, 14)
        glyph = label("")
        glyph.setPixmap(symbol("upload","#6a50c8").pixmap(24,24))
        content.addWidget(glyph)
        texts = box(gap=2)
        self.voice_name = label("Drop a voice ZIP here", "caption", True)
        self.voice_note = label("On Android, open Studio → Voices → Export", "small", True)
        texts.addWidget(self.voice_name)
        texts.addWidget(self.voice_note)
        content.addLayout(texts,1)
        self.choose = button("Choose ZIP",self.pick_voice)
        content.addWidget(self.choose)
        settings = card(left, gap=11)
        settings.addWidget(label("Generation", "heading"))
        options = row(gap=14)
        settings.addLayout(options)
        self.engine = combo(["Irodori v5 Small", "Fish S1 Mini"])
        self.refresh_engines()
        self.device = combo([])
        for name,ctrl in [("Speech engine", self.engine),("Processor", self.device)]:
            col = box(gap=6)
            col.addWidget(label(name, "caption"))
            col.addWidget(ctrl)
            options.addLayout(col,1)
        self.hw = label("", "small", True)
        settings.addWidget(self.hw)
        rule = QFrame()
        rule.setObjectName("rule")
        settings.addWidget(rule)
        settings.addWidget(label("Instruction library","caption"))
        self.scope = combo(["Essential   ·   250 instructions", "Standard   ·   2,000 instructions",
                            "Complete   ·   4,788 instructions", "Custom   ·   Choose instructions"])
        self.scope.setCurrentIndex(0)
        settings.addWidget(self.scope)
        self.browse_list = button("Choose instructions or import TXT",self.pick_list)
        settings.addWidget(self.browse_list)
        self.scope_note = label("", "small", True)
        settings.addWidget(self.scope_note)
        settings.addSpacing(2)
        settings.addWidget(label("Wording variety", "caption"))
        choices = row(gap=7)
        settings.addLayout(choices)
        self.variation = QButtonGroup(self)
        for idx, title in enumerate(VARIETY):
            b = button(title,self.estimate,"segment")
            b.setCheckable(True)
            self.variation.addButton(b,idx)
            choices.addWidget(b,1)
        self.variation.button(0).setChecked(True)
        self.var_note = label("", "small", True)
        settings.addWidget(self.var_note)
        left.addStretch()
        panel = SummaryPanel()
        right.addWidget(panel)
        summary = box(panel, 9, 21)
        summary.addWidget(label("Pack estimate", "white"))
        summary.addWidget(Wave())
        self.howmany = label("", "number")
        summary.addWidget(self.howmany)
        summary.addWidget(label("planned recordings", "onDark"))
        summary.addSpacing(8)
        self.filesize = pair(summary, "Final pack", "—", True)
        self.howlong = pair(summary, "Generation", "—", True)
        summary.addSpacing(4)
        self.basis = label("", "onDark", True)
        summary.addWidget(self.basis)
        self.start = button(" Generate voice pack",lambda: self.begin(False),"primary","sound")
        self.sample = button(" Benchmark && preview",lambda: self.begin(True),"", "play")
        right.addWidget(label(SPEECH_NOTICE, "body", True))
        right.addWidget(self.start)
        right.addWidget(self.sample)
        self.hint = label("", "small", True)
        right.addWidget(self.hint)
        right.addStretch()
        area.addStretch()
        self.engine.currentIndexChanged.connect(self.devices)
        self.device.currentIndexChanged.connect(self.estimate)
        self.scope.currentIndexChanged.connect(self.estimate)
        self.devices()
        self.pages.addWidget(view)

    def refresh_engines(self):
        self.engine.blockSignals(True)
        for i, (kind, title) in enumerate((("irodori","Irodori v5 Small"),("fish","Fish S1 Mini"))):
            absent = bool(missing(kind))
            self.engine.model().item(i).setEnabled(not absent)
            self.engine.setItemText(i, title + ("  (missing)" if absent else ""))
        if self.engine.currentIndex()<0 or not self.engine.model().item(self.engine.currentIndex()).isEnabled():
            self.engine.setCurrentIndex(1 if not missing("fish") else 0)
        self.engine.blockSignals(False)

    def manage(self):
        kit = INSTALL.parent / "Offline setup 0.3.0"
        Manager(self,RUNTIME,DATA,kit if kit.is_dir() else None).exec()
        device = self.device.currentData()
        self.refresh_engines()
        self.devices()
        if self.device.findData(device) >= 0:
            self.device.setCurrentIndex(self.device.findData(device))
        self.go(2)

    def devices(self):
        self.device.blockSignals(True)
        self.device.clear()
        kind = "fish" if self.engine.currentIndex() else "irodori"
        version = active(RUNTIME,kind)
        meta = read(location(RUNTIME,kind,version)/"installed.json",{}) if version else {}
        if kind=="irodori" and "cuda" in meta.get("devices",["cuda"]) and self.vram >= meta.get("vramMiB",7900):
            self.device.addItem("NVIDIA GPU", "cuda")
        self.device.addItem("CPU", "cpu")
        self.device.blockSignals(False)
        self.estimate()

    def estimate(self):
        engine = "fish" if self.engine.currentIndex() else "irodori"
        device = self.device.currentData()
        self.current_version = active(RUNTIME,engine)
        hardware = f"{self.gpu}  ·  {self.vram/1024:.0f} GB graphics memory" if device=="cuda" else "CPU rendering"
        if engine == "fish":
            hardware += "   ·   Noncommercial use"
        self.hw.setText(f"Version {self.current_version}   ·   {hardware}" if self.current_version else "Open Downloads to install an engine.")
        preset = ["Essential","Standard","Complete","Custom"][self.scope.currentIndex()]
        self.browse_list.setVisible(preset == "Custom")
        count = COUNTS.get(preset,len(self.custom))
        self.scope_note.setText({"Essential":"The most frequent directions in the reference routes.",
                                "Standard":"Includes additional distances, turns and lane guidance.",
                                "Complete":"All instructions in the Japanese navigation library.",
                                "Custom": f"{count:,} instructions selected. Put the most frequent first."}[preset])
        title = self.variation.checkedButton().text()
        ways = VARIETY[title]
        n = count + min(LIMIT,count)*(ways-1)
        self.var_note.setText("One original wording per instruction." if ways == 1 else
                              f"Up to {ways} ways to say each of the first {min(LIMIT,count)} directions. Others keep one wording.")
        self.howmany.setText(f"{n:,}" if n else "—")
        self.filesize.setText(f"~{max(1, round(n*.075)):,} MB" if n else "—")
        bench = read(DATA / "timings.json", {}).get(engine+self.current_version+device) if self.current_version else None
        secs = bench or (1.5 if device == "cuda" else 10.56 if engine=="irodori" else 6.15)
        self.howlong.setText("~"+duration(n*secs) if n else "—")
        self.basis.setText(("Your four-clip test." if bench else "Based on short sample clips.") +
                           " Longer speech and retries can take more time. Review time is extra.")
        self.hint.setText("The benchmark makes four sample clips." if self.source else
                          "Choose a profile or audio sample to begin. The benchmark makes four sample clips.")
        self.sample.setEnabled(bool(self.source))
        self.start.setEnabled(bool(self.source and n))
        if missing(engine):
            self.hint.setText("This engine is missing. See Downloads to check your installation.")
            self.sample.setEnabled(False)
            self.start.setEnabled(False)
        self.selection = engine, device, preset, title, count

    def pick_voice(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open an exported voice", "", "AniTTS voice (*.zip)")
        if path:
            self.load_voice(Path(path))

    def new_sample(self):
        source, _ = QFileDialog.getOpenFileName(self, "Choose a voice sample", "", "Voice audio (*.wav *.mp3 *.m4a *.ogg *.flac)")
        if not source or not confirm(self):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Use an audio sample")
        dialog.setMinimumWidth(440)
        form = box(dialog,12,22)
        form.addWidget(label("Set up your voice","heading"))
        form.addWidget(label("Use a short, clean recording of one speaker you have permission to use. Only the first minute is read.","body",True))
        form.addWidget(label(Path(source).name[:60],"caption"))
        name = QLineEdit(Path(source).stem[:80])
        name.setMaxLength(80)
        form.addWidget(label("Voice name","caption"))
        form.addWidget(name)
        form.addWidget(label("Exact transcript of the sample","caption"))
        transcript = QPlainTextEdit()
        transcript.setPlaceholderText("Type exactly what the speaker says.")
        transcript.setFixedHeight(104)
        form.addWidget(transcript)
        submit = button("Use this voice", dialog.accept, "primary")
        form.addWidget(submit)
        while dialog.exec()==QDialog.Accepted:
            dest = Path(self.samples.name)/(uuid.uuid4().hex+".zip")
            try:
                from_sample(dest,name.text(),transcript.toPlainText(),Path(source))
                self.load_voice(dest, permitted=True)
                self.voice_note.setText(Path(source).name[:44])
                return
            except (ValueError,OSError) as exc:
                self.alert(exc)

    def load_voice(self, path, permitted=False):
        if not permitted and not confirm(self):
            return
        try:
            name = profile(path)
        except Exception as e:
            self.alert(e)
            return
        self.source = path
        self.voice_name.setText(name[:48])
        self.voice_note.setText(path.name[:50])
        self.choose.setText("Change")
        self.go(0)

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if not self.process and len(urls)==1 and urls[0].toLocalFile().lower().endswith(".zip"):
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.load_voice(Path(event.mimeData().urls()[0].toLocalFile()))

    def pick_list(self):
        editor = Picker(self,JAPANESE,self.custom)
        if editor.exec() == QDialog.Accepted:
            self.custom = list(editor.selection)
            self.browse_list.setText(f"Edit selection   ·   {len(self.custom):,} instructions")
            self.estimate()

    def begin(self, test):
        engine, device, preset, variety, count = self.selection
        if missing(engine):
            self.go(2)
            return
        cues = self.custom if preset=="Custom" else LIBRARY[:count]
        if test:
            preset, variety, cues = "Sample", "Simple", [LIBRARY[i] for i in SAMPLE]
        expected = len(cues)+min(LIMIT,len(cues))*(VARIETY[variety]-1)
        free = shutil.disk_usage(HISTORY).free
        if free < expected*3500000 + 500000000:
            if QMessageBox.question(self,"Working space", "Space may run low during generation. Continue anyway?") != QMessageBox.Yes:
                return
        try:
            self.folder = create(HISTORY,self.source,engine,device,cues,preset,variety,test,
                                 engine_version=self.current_version,language=JAPANESE.code,pack_revision=JAPANESE.revision)
        except Exception as e:
            self.alert(e)
            return
        self.run("generate")

    def engines(self):
        view, area = page("Downloads", "Install engines, check for updates or switch back to an earlier version.")
        area.addWidget(button("Manage engine versions",self.manage,"primary","chip"))
        for engine, title, text in [
            ("irodori","Irodori v5 Small","CPU or NVIDIA CUDA with at least 8 GB of VRAM. The voice watermark stays enabled."),
            ("fish","Fish S1 Mini","CPU generation for noncommercial use under CC BY-NC-SA 4.0.")]:
            pane = card(area)
            issue = missing(engine)
            pair(pane, title, "Unavailable" if issue else "Active   ·   "+active(RUNTIME,engine))
            pane.addWidget(label(text, "body", True))
            if issue:
                pane.addWidget(label("Install or restore " + ", ".join(issue),"warning",True))
        language = card(area)
        pair(language,JAPANESE.title+" navigation",f"{len(LIBRARY):,} instructions   ·   Pack {JAPANESE.revision}")
        pair(language,"SenseVoice verification", "Bundled   ·   Japanese")
        info = card(area)
        info.addWidget(label("This computer", "heading"))
        pair(info,"CPU",f"{os.cpu_count()} logical processors")
        pair(info,"NVIDIA GPU",f"{self.gpu} ({self.vram/1024:.0f} GB)" if self.gpu else "Unavailable")
        pair(info,"Free workspace",f"{shutil.disk_usage(HISTORY).free / 2**30:.1f} GB")
        info.addWidget(label("Each clip is checked with SenseVoice before and after Opus compression. You decide which recordings to keep.", "body",True))
        area.addWidget(button("Open project folder",lambda:reveal(HISTORY)))
        area.addStretch()
        return view

    def projects(self):
        view, area = page("Projects", "Continue a generation run, review recordings or export a finished pack.")
        items = sorted(HISTORY.glob("*/job.json"), reverse=True)
        for path in items:
            try:
                cfg = read(path)
                results = read(path.parent / "results.json", {})
                detail = f"{cfg['preset']}   /   {cfg['engine'].title()} {pinned(cfg)}   /   {cfg['device'].upper()}   /   {cfg['variety']}"
                name = cfg["name"]
                state = status(cfg,results)
            except (OSError, KeyError, ValueError, TypeError):
                area.addWidget(label("Unreadable project " + path.parent.name, "warning"))
                continue
            pane = card(area, pad=15, gap=6)
            line = row()
            pane.addLayout(line)
            block = box(gap=4)
            block.addWidget(label(name[:55],"heading"))
            block.addWidget(label(detail+"   ·   "+state,"small",True))
            block.addWidget(label(time.strftime("%d %b %Y   %H:%M",time.localtime(path.stat().st_mtime)),"small"))
            line.addLayout(block,1)
            line.addWidget(button("Folder",lambda p=path.parent: reveal(p),"link"))
            line.addWidget(button("Resume" if state=="Paused" else "Review",lambda p=path.parent:self.open_job(p)))
        if not items:
            pane = card(area)
            pane.addWidget(label("No projects yet", "heading"))
            pane.addWidget(label("Start with a voice ZIP exported from AniTTS on Android."))
            pane.addWidget(button("Create a voice pack", lambda:self.go(0),"primary"))
        area.addStretch()
        return view

    def open_job(self, folder):
        self.folder = folder
        results = read(folder / "results.json")
        if not results or results.get("active"):
            self.run("generate")
        else:
            self.review()

    def run(self, action):
        if self.process:
            return
        self.stop_audio()
        self.action = action
        self.cfg = read(self.folder / "job.json")
        absent = missing(self.cfg["engine"],pinned(self.cfg))
        if absent:
            self.alert("Restore the pinned version under Downloads. Missing " + ", ".join(absent))
            return
        (self.folder / "pause").unlink(missing_ok=True)
        for nav in self.nav:
            nav.setEnabled(False)
        saving = action == "export"
        view, area = page("Export voice pack" if saving else "Generating recordings",
                          f"{self.cfg['name']}   /   {self.cfg['engine'].title()}   /   {self.cfg['device'].upper()}")
        pane = card(area)
        self.stage = label("Checking the project…", "heading", True)
        pane.addWidget(self.stage)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0,0)
        pane.addWidget(self.bar)
        self.count = label("First launch can take several minutes while the model loads.", "body", True)
        pane.addWidget(self.count)
        pane.addWidget(label("Clips must pass speech recognition before and after Opus compression.", "small", True))
        if not saving:
            pane.addWidget(label(SPEECH_NOTICE, "body", True))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(150)
        self.output.setMinimumHeight(190)
        area.addWidget(self.output, 1)
        footer = row()
        footer.addWidget(button("Open project folder", lambda: reveal(self.folder), "link"))
        footer.addStretch()
        self.pause_btn = button("Pause generation",self.pause)
        self.pause_btn.setVisible(not saving)
        footer.addWidget(self.pause_btn)
        area.addLayout(footer)
        self.show_page(view)
        self.offset = 0
        self.carry = ""
        self.log = self.folder / "studio.log"
        self.last_speed = None
        self.log_file = self.log.open("ab")
        self.offset = self.log_file.tell()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        try:
            self.process = subprocess.Popen([str(RUNTIME/"python/python.exe"),"-X","utf8","-u","-B",
                str(RUNTIME/"scripts/job.py"),str(self.folder),action], cwd=self.folder,
                stdin=subprocess.DEVNULL, stdout=self.log_file, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW)
            self.timer.start(350)
        except OSError as exc:
            self.log_file.close()
            self.alert(exc)
            for nav in self.nav:
                nav.setEnabled(True)
            self.go(1)

    def pause(self):
        (self.folder / "pause").touch()
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pausing at next checkpoint…")

    def poll(self):
        code = self.process.poll()
        with self.log.open("rb") as stream:
            stream.seek(self.offset)
            new = stream.read()
            self.offset = stream.tell()
        self.carry += new.decode("utf-8",errors="replace")
        lines = self.carry.split("\n")
        self.carry = lines.pop()
        if code is not None and self.carry:
            lines.append(self.carry)
        for line in (l.strip() for l in lines):
            if line.startswith("@progress "):
                self.completed,self.total,take,n = map(int,line.split()[1:])
                self.bar.setRange(0,self.total)
                self.bar.setValue(self.completed)
                self.stage.setText(f"Recording up to {n} clips  ·  Take {take}" if n else "Ready to review")
                self.count.setText(f"{self.completed:,} of {self.total:,} recordings passed both checks")
            elif line:
                self.output.appendPlainText(line)
                speed = re.search(r"(\d+) / (\d+), ([\d.]+) s each",line)
                if speed:
                    self.last_speed = float(speed[3])
                    self.stage.setText(f"Rendering clip {speed[1]} of {speed[2]} in this group")
                if line.startswith(("Checking","Decoded","Staged","Packed","Voice model ready")):
                    self.stage.setText(line[:100])
        if code is None:
            return
        self.timer.stop()
        self.timer.deleteLater()
        self.log_file.close()
        self.process = None
        for nav in self.nav:
            nav.setEnabled(True)
        if code == 10:
            self.go(1)
        elif code:
            self.stage.setText("Stopped. Your previous recordings are saved.")
            self.bar.setRange(0,1)
            self.pause_btn.setVisible(True)
            self.pause_btn.setEnabled(True)
            self.pause_btn.setText("Back to projects")
            self.pause_btn.clicked.disconnect()
            self.pause_btn.clicked.connect(lambda:self.go(1))
        elif self.action=="export":
            self.save_as()
        else:
            if self.cfg["benchmark"]:
                result = read(self.folder/"results.json")
                if len(result["clips"]) == len(SAMPLE):
                    timings = read(DATA/"timings.json",{})
                    timings[self.cfg["engine"] + pinned(self.cfg) + self.cfg["device"]] = self.last_speed or result["seconds"]/len(SAMPLE)
                    write(DATA/"timings.json",timings)
            self.review()

    def save_as(self):
        safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", self.cfg["name"]).strip(". ")[:75] or "Voice"
        suggested = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)) / (safe+".anv")
        path, _ = QFileDialog.getSaveFileName(self, "Save verified library", str(suggested), "AniTTS library (*.anv)")
        receipt = read(self.folder / "export.json")
        saved = self.folder / "voice.anv"
        if path:
            destination = Path(path)
            if destination.suffix.lower() != ".anv":
                destination = Path(path + ".anv")
                if destination.exists():
                    self.alert("A library already exists there. Choose another filename.")
                    return self.save_as()
            if HISTORY.resolve() in destination.resolve().parents:
                self.alert("Choose a location outside the Studio projects folder.")
                return self.save_as()
            temp = destination.with_name(uuid.uuid4().hex+".part")
            try:
                shutil.copyfile(saved, temp)
                if sha(temp) != receipt["sha256"]:
                    raise ValueError("The copy failed verification.")
                temp.replace(destination)
                saved = destination
            except (ValueError,OSError) as exc:
                self.alert(exc)
            finally:
                temp.unlink(missing_ok=True)
        view, area = page("Voice pack ready", f"{receipt['instructions']:,} instructions   ·   {receipt['recordings']:,} recordings")
        panel = card(area)
        panel.addWidget(label("Verified library","heading"))
        panel.addWidget(label(str(saved),"body",True))
        panel.addWidget(button("Open containing folder", lambda: reveal(saved.parent)))
        install = card(area)
        install.addWidget(label("Install on your phone","heading"))
        for step in ["1. Copy the .anv file to Downloads on your Android phone.",
                     "2. In AniTTS, open Voices and choose Add from a file.",
                     "3. Select the file, choose All recordings and tap Install.",
                     "4. Activate the voice, then choose your wording variety in Settings."]:
            install.addWidget(label(step,"body",True))
        area.addWidget(button("Back to project",self.review))
        area.addStretch()
        self.show_page(view)

    def review(self):
        self.stop_audio()
        self.cfg = read(self.folder / "job.json")
        self.results = read(self.folder / "results.json")
        self.marks = read(self.folder / "decisions.json",{})
        self.clips = sorted(self.results["clips"],key=lambda c:(c["group"], c["source"]))
        self.uses = read(self.folder / "plan.json")["uses"]
        self.origins = {}
        for use in self.uses:
            self.origins.setdefault(use["sentence"], []).append(use["source"])
        self.finished_audio.clear()
        verified = len(self.clips)
        details = f"{self.cfg['name']}   /   {verified:,} of {self.results['total']:,} verified"
        if self.cfg["benchmark"]:
            details += f"   /   Test took {duration(self.results['seconds'])} including loading and checks"
        view, area = page("Review recordings", details)
        self.summary = label("", "body", True)
        area.addWidget(self.summary)
        columns = row(gap=15)
        area.addLayout(columns,1)
        self.listing = QListWidget()
        self.listing.setMinimumHeight(270)
        self.listing.setMinimumWidth(280)
        columns.addWidget(self.listing, 4)
        right = box()
        columns.addLayout(right,5)
        pane = card(right)
        self.detail = label("", "small",True)
        self.sentence = label("No clips passed both checks.","jp",True)
        self.original = label("", "body",True)
        for item in (self.detail,self.sentence,self.original):
            pane.addWidget(item)
        self.play = button(" Play recording",self.listen,"primary","play")
        pane.addWidget(self.play)
        self.approve = button("Approve",lambda:self.mark("approved"))
        self.flag = button("Flag for retry",lambda:self.mark("flagged"))
        actions = row()
        actions.addWidget(self.approve,1)
        actions.addWidget(self.flag,1)
        pane.addLayout(actions)
        pane.addWidget(label("Listen to the end before approving. Check distances, directions and pronunciation.", "small",True))
        right.addWidget(label("Only approved recordings are exported. An alternate wording also needs its original instruction approved.","small",True))
        right.addStretch()
        self.listing.addItems([self.caption(r) for r in self.clips])
        self.listing.currentRowChanged.connect(self.selected)
        bottom = row()
        self.retry = button("Retry missing or flagged",lambda:self.run("generate"))
        self.pack = button("Export approved .anv",lambda:self.run("export"),"primary")
        bottom.addWidget(button("Project folder",lambda:reveal(self.folder),"link"))
        bottom.addStretch()
        bottom.addWidget(self.retry)
        bottom.addWidget(self.pack)
        area.addLayout(bottom)
        self.show_page(view)
        self.update_review()
        if self.clips:
            first = next((i for i,c in enumerate(self.clips) if c["key"] not in self.marks),0)
            self.listing.setCurrentRow(first)
        else:
            for b in (self.approve,self.flag,self.play):
                b.setEnabled(False)

    def caption(self,c):
        mark = {"approved":"✓","flagged":"×"}.get(self.marks.get(c["key"]),"○")
        return f"{mark}   {c['source']}"

    def update_review(self):
        base, _, mapping = exportable(self.clips,self.marks,self.uses)
        rejected = sum(self.marks.get(c["key"])=="flagged" for c in self.clips)
        missing_count = self.results["total"] - len(self.clips)
        left = sum(c["key"] not in self.marks for c in self.clips)
        self.summary.setText(f"{len(base)+len(mapping):,} ready to export   ·   {left:,} pending   ·   {rejected:,} flagged   ·   {missing_count:,} missing")
        self.pack.setEnabled(bool(base))
        self.retry.setEnabled(bool(rejected+missing_count) and self.results["take"]<16)

    def selected(self, idx):
        self.stop_audio()
        if idx < 0:
            return
        clip = self.clips[idx]
        self.sentence.setText(clip["source"])
        extra = clip["group"]=="extra"
        self.detail.setText(("Alternate wording" if extra else "Original instruction")+f"   /   Take {clip['take']}")
        self.original.setText("For " + " · ".join(self.origins[clip["source"]]) if extra else "")
        self.play.setEnabled(True)
        self.play.setText(" Play recording")
        self.approve.setEnabled(clip["key"] in self.finished_audio)

    def listen(self):
        idx = self.listing.currentRow()
        if idx < 0:
            return
        c = self.clips[idx]
        path = self.folder/c["pack"]/"decoded"/(c["key"]+".wav")
        try:
            with wave.open(str(path),"rb") as sample:
                ms = 1000*sample.getnframes()/sample.getframerate()
                pcm = sample.readframes(sample.getnframes())
            if hashlib.sha256(pcm).hexdigest() != c["pcm"]:
                raise ValueError("The review clip changed. Keep it out of the export.")
            winsound.PlaySound(str(path),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
            self.playback.start(int(ms)+120)
            self.play.setEnabled(False)
            self.play.setText(" Playing…")
        except (RuntimeError, ValueError, OSError, wave.Error) as e:
            self.alert(e)

    def heard(self):
        idx = self.listing.currentRow()
        self.finished_audio.add(self.clips[idx]["key"])
        self.play.setEnabled(True)
        self.play.setText(" Replay")
        self.approve.setEnabled(True)

    def stop_audio(self):
        if self.playback.isActive():
            self.playback.stop()
            winsound.PlaySound(None,0)

    def mark(self, state):
        idx = self.listing.currentRow()
        clip = self.clips[idx]
        if state=="approved" and clip["key"] not in self.finished_audio:
            return
        self.marks[clip["key"]] = state
        write(self.folder/"decisions.json",self.marks)
        self.listing.item(idx).setText(self.caption(clip))
        self.update_review()
        for n in range(1,len(self.clips)):
            target = (idx+n)%len(self.clips)
            if self.clips[target]["key"] not in self.marks:
                self.listing.setCurrentRow(target)
                return
        self.selected(idx)

    def closeEvent(self, event):
        if self.process is not None:
            if self.action=="generate":
                self.pause()
            event.ignore()
            return
        self.stop_audio()
        event.accept()


def main():
    if FROZEN:
        # Keep the isolated renderer and Java from loading Qt's bundled DLLs.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    if "--self-test" in sys.argv:
        window = Studio()
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
        app.processEvents()
        window.go(2)
        window.go(0)
        if len(LIBRARY) != 4788 or (missing("irodori") and missing("fish")):
            raise SystemExit(2)
        subprocess.run([RUNTIME / "python/python.exe", "-B", "-c",
                        "import job, audio, sherpa_onnx, numpy"], check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        window.close()
        return
    lock = QLockFile(str(DATA / "studio.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, "AniTTS Studio", "This workspace is already open.")
        return
    window = Studio()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()
