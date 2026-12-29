"""Local notices, engine-specific acknowledgements and permission to use a voice."""
from pathlib import Path
from PySide6.QtWidgets import QDialog, QTextBrowser, QCheckBox
from design import box, row, label, button, combo, card

HOME = Path(__file__).resolve().parent
TERMS = {
    "irodori": ("Irodori v5 Small", "Use your own voice or get the speaker’s explicit consent. "
                "Do not impersonate or mislead people. Keep the SilentCipher watermark. "
                "The Windows runtime includes PyTorch and NVIDIA libraries."),
    "fish": ("Fish S1 Mini", "The model is for noncommercial use under CC BY-NC-SA 4.0. "
             "Credit Fish Audio and crobs808. Share model adaptations under the same license. "
             "Commercial use requires separate permission.")
}


def notices(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Licenses and privacy")
    dialog.setObjectName("root")
    dialog.resize(780, 560)
    area = box(dialog, 12, 20)
    area.addWidget(label("Licenses and privacy", "title"))
    files = [HOME / "THIRD_PARTY_NOTICES.md", HOME / "NOTICE", *sorted((HOME / "assets/licenses").glob("*.txt"))]
    selector = combo(["Models, software and privacy", "Studio attribution"] + [p.stem for p in files[2:]])
    area.addWidget(selector)
    text = QTextBrowser()
    text.setOpenExternalLinks(True)
    area.addWidget(text, 1)
    def show(index):
        content = files[index].read_text(encoding="utf-8-sig", errors="replace")
        if index == 0:
            text.setMarkdown(content)
        else:
            text.setPlainText(content)
    selector.currentIndexChanged.connect(show)
    show(0)
    area.addWidget(button("Done", dialog.accept, "primary"))
    dialog.exec()


def confirm(parent, engines=()):
    voice = not engines
    dialog = QDialog(parent)
    dialog.setWindowTitle("Voice permission" if voice else "Engine terms")
    dialog.setObjectName("root")
    dialog.setMinimumWidth(495)
    area = box(dialog, 12, 20)
    area.addWidget(label(dialog.windowTitle(), "title"))
    if voice:
        area.addWidget(label("Studio uses a local copy of the recording to generate speech. "
                             "Use only recordings you have the right to use. Never use a voice to deceive people.", "body", True))
        consent = "This is my voice or I have the speaker’s explicit permission."
    else:
        for engine in engines:
            name, detail = TERMS[engine]
            pane = card(area, pad=14, gap=6)
            pane.addWidget(label(name, "heading"))
            pane.addWidget(label(detail, "body", True))
        consent = "I agree to the terms for the selected engines."
    check = QCheckBox(consent)
    area.addWidget(check)
    line = row()
    line.addWidget(button("Licenses and privacy", lambda: notices(dialog), "link"))
    line.addStretch()
    line.addWidget(button("Cancel", dialog.reject))
    accept = button("Use voice" if voice else "Install", dialog.accept, "primary")
    accept.setEnabled(False)
    check.toggled.connect(accept.setEnabled)
    line.addWidget(accept)
    area.addLayout(line)
    return dialog.exec() == QDialog.Accepted and check.isChecked()
