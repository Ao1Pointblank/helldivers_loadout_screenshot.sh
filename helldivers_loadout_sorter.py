#!/usr/bin/env python3
"""
Helldivers 2 Loadout Sorter.

Shows a screenshot (supplied externally) with a pre-focused title box.
Enter (or Save) copies the image into the selected faction / subfolder
under the loadout root, using the typed title as the filename, then closes.

Image supply:
    ./hd2_loadout_sorter.py /path/to/shot.png         # initial image
    --watch FILE                                      # reload when file changes
    --fifo PATH                                       # echo new path into pipe
"""

import argparse
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(_HERE, "hd2_skull_y.png")
SOUND_PATH = os.path.join(_HERE, "stratagem_hero_correct.ogg")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

DEFAULT_ROOT = os.path.expanduser("~/Pictures/Helldivers/HD2 Loadouts")


def pretty(name):
    return name.lstrip("🦑🤖🐛 ").strip()


class MainWindow(QWidget):
    def __init__(self, args):
        super().__init__()
        self.args = args
        self.args = args
        self.setWindowTitle("Save Loadout Image")
        self.setWindowIcon(QIcon(ICON_PATH))
        self._pix = None
        self._src_path = None
        self._root = args.root

        # ----- left: image + title -----
        self.image_label = QLabel("No image loaded")
        self.image_label.setAlignment(Qt.AlignCenter)

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Loadout title… (Enter to save)")
        self.title_input.setFocus()
        self.title_input.returnPressed.connect(self.save)

        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self.save)

        title_row = QHBoxLayout()
        title_row.addWidget(self.title_input, stretch=1)
        title_row.addWidget(save_btn)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.image_label, stretch=1)

        # ----- right: destination picker -----
        self.faction_box = QComboBox()
        self.sub_box = QComboBox()
        new_sub_btn = QPushButton("+ New subfolder")

        right = QVBoxLayout()
        right.addWidget(QLabel("Faction"))
        right.addWidget(self.faction_box)
        right.addWidget(QLabel("Subfolder"))
        right.addWidget(self.sub_box)
        right.addWidget(new_sub_btn)
        right.addStretch(1)

        self.rw = QWidget()
        self.rw.setLayout(right)
        self.rw.setMaximumWidth(260)

        splitter = QSplitter(Qt.Horizontal)
        lw = QWidget()
        lw.setLayout(left)
        splitter.addWidget(lw)
        splitter.addWidget(self.rw)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.addLayout(title_row)
        outer.addWidget(splitter)

        self.faction_box.currentTextChanged.connect(self.refresh_subs)
        new_sub_btn.clicked.connect(self.new_subfolder)
        self.reload_root()

        # external supply mechanisms
        if args.watch:
            self._last_mtime = None
            t = QTimer(self)
            t.setInterval(400)
            t.timeout.connect(self._check_watch)
            t.start()
        if args.fifo:
            try:
                os.mkfifo(args.fifo)
            except FileExistsError:
                pass
            t = QTimer(self)
            t.setInterval(300)
            t.timeout.connect(self._read_fifo)
            t.start()

        if args.prefill:
            self.title_input.setText(args.prefill)
            # select the whole text so typing replaces it; cursor stays in the box
            self.title_input.selectAll()

        if args.path:
            self.load_image(args.path)

    # ---------------- root / destination ----------------

    def reload_root(self):
        self.faction_box.blockSignals(True)
        self.faction_box.clear()
        factions = sorted(
            d for d in os.listdir(self._root)
            if os.path.isdir(os.path.join(self._root, d))
        ) if os.path.isdir(self._root) else []
        self.faction_box.addItem("<none>")
        self.faction_box.addItems(factions)
        self.faction_box.blockSignals(False)
        self.refresh_subs()

    def refresh_subs(self, *_):
        self.sub_box.clear()
        self.sub_box.addItem("<none>")
        faction = self.faction_box.currentText()
        if not faction or faction == "<none>":
            return
        fdir = os.path.join(self._root, faction)
        subs = sorted(
            d for d in os.listdir(fdir)
            if os.path.isdir(os.path.join(fdir, d))
        )
        self.sub_box.addItems(subs)
        self.sub_box.setToolTip("\n".join(pretty(s) for s in subs))

    def new_subfolder(self):
        faction = self.faction_box.currentText()
        if not faction or faction == "<none>":
            return
        name, ok = QInputDialog.getText(self, "New subfolder", "Name:")
        if ok and name.strip():
            os.makedirs(os.path.join(self._root, faction, name.strip()),
                        exist_ok=True)
            self.refresh_subs()
            self.sub_box.setCurrentText(name.strip())

    # ---------------- image ----------------

    def load_image(self, path):
        pix = QPixmap(path)
        if pix.isNull():
            print(f"Could not load image: {path}", file=sys.stderr)
            return False
        self._pix = pix
        self._src_path = path
        self._fit_window_to_image(pix)
        return True

    def _fit_window_to_image(self, pix):
        """Size the window so the displayed image exactly fills the image area."""
        screen = QApplication.primaryScreen().availableGeometry()
        max_h = int(screen.height() * 0.92)
        max_w = int(screen.width() * 0.62)
        scale = min(1.0, max_h / pix.height(), max_w / pix.width())
        disp_w = int(pix.width() * scale)
        disp_h = int(pix.height() * scale)

        scaled = pix.scaled(disp_w, disp_h,
                            Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_label.setPixmap(scaled)
        self.image_label.setText("")
        # lock the label to the pixmap size so the layout can't pad it
        self.image_label.setFixedSize(scaled.size())

        chrome_w = self.rw.sizeHint().width() + outer_margins(self) + 30
        chrome_h = self.title_input.sizeHint().height() + outer_margins(self) + 20
        self.resize(disp_w + chrome_w, max(420, disp_h + chrome_h))

    # ---------------- watch / fifo ----------------

    def _check_watch(self):
        path = self.args.watch
        try:
            mtime = os.stat(path).st_mtime
        except FileNotFoundError:
            return
        if mtime != self._last_mtime:
            self._last_mtime = mtime
            self.load_image(path)

    def _read_fifo(self):
        fd = os.open(self.args.fifo, os.O_RDONLY | os.O_NONBLOCK)
        try:
            data = os.read(fd, 4096)
        finally:
            os.close(fd)
        if data:
            path = data.decode().strip()
            if path:
                self.load_image(path)

    # ---------------- save ----------------

    def save(self):
        if self._src_path is None:
            QMessageBox.warning(self, "No image", "No image loaded to save.")
            return
        title = self.title_input.text().strip()
        if not title:
            QMessageBox.warning(self, "No title", "Type a loadout title first.")
            self.title_input.setFocus()
            return
        faction = self.faction_box.currentText()
        sub = self.sub_box.currentText()
        if not faction or faction == "<none>":
            dest_dir = self._root
        elif sub and sub != "<none>":
            dest_dir = os.path.join(self._root, faction, sub)
        else:
            dest_dir = os.path.join(self._root, faction)
        os.makedirs(dest_dir, exist_ok=True)

        ext = os.path.splitext(self._src_path)[1].lower() or ".png"
        safe = title.replace("/", "_")
        dest = os.path.join(dest_dir, safe + ext)
        n = 2
        while os.path.exists(dest):
            dest = os.path.join(dest_dir, f"{safe}_{n}{ext}")
            n += 1
        shutil.copy2(self._src_path, dest)
        print(f"Saved: {dest}")
        try:
            subprocess.Popen(["paplay", SOUND_PATH])
        except OSError as e:
            print(f"Note: could not play sound: {e}", file=sys.stderr)
        if self.args.delete_source:
            try:
                os.remove(self._src_path)
            except OSError as e:
                print(f"Warning: could not delete source: {e}", file=sys.stderr)
        self.close()


def outer_margins(win):
    lay = win.layout()
    m = lay.contentsMargins()
    return m.left() + m.right()


def parse_args():
    p = argparse.ArgumentParser(description="HD2 loadout screenshot sorter")
    p.add_argument("path", nargs="?", help="image to load at startup")
    p.add_argument("--watch", metavar="FILE", help="reload this file on change")
    p.add_argument("--fifo", metavar="PATH",
                   help="read lines containing image paths from this pipe")
    p.add_argument("--root", default=DEFAULT_ROOT,
                   help="loadout root folder (default: %(default)s)")
    p.add_argument("--prefill", metavar="TEXT",
                   help="pre-fill the title input (e.g. loadout_MMDDYY_HHMM) [named --prefill to avoid clashing with Qt's built-in --title arg]")
    p.add_argument("--delete-source", action="store_true",
                   help="delete the source file after a successful save")
    return p.parse_args()


def main():
    args = parse_args()
    app = QApplication(sys.argv)
    win = MainWindow(args)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
