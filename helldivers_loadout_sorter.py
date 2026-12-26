#!/usr/bin/env python3
"""
Helldivers 2 Loadout Sorter.

Shows a screenshot (supplied externally) with a pre-focused title box.
Enter (or Save) copies the image into the selected faction / subfolder
under the loadout root, using the typed title as the filename, then closes.

Optionally overlays the matching faction/subfaction SVG icon onto the
image (top-right corner) before saving, via imagemagick.

Image supply:
    ./helldivers_loadout_sorter.py /path/to/shot.png   # initial image
    --watch FILE                                       # reload when file changes
    --fifo PATH                                        # echo new path into pipe
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(_HERE, "hd2_skull_y.png")
SOUND_PATH = os.path.join(_HERE, "stratagem_hero_correct.ogg")
ICONS_DIR = os.path.join(_HERE, "factions_logos")
CONFIG_PATH = os.path.join(_HERE, "config.json")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

DEFAULT_ROOT = os.path.expanduser("~/Pictures/Helldivers/HD2 Loadouts")

# Hard-coded faction / subfaction structure, auto-generated on startup.
# Order here is the order the combos show.
STRUCTURE = {
    "🤖 Automaton": [
        "🤖 Cyborgs",
        "🤖 Incineration Corps",
        "🤖 Jet Brigade",
    ],
    "🐛 Terminid": [
        "🐛 Caustic Strain",
        "🐛 Noxious Strain",
        "🐛 Predator Strain",
        "🐛 Rupture Strain",
        "🐛 Spore Burst Strain",
    ],
    "🦑 Illuminate": [
        "🦑 Appropriators",
        "🦑 Mindless Masses",
        "🦑 Vote Snatchers",
    ],
}

EMOJIS = "🐛🤖🦑"


def strip_emoji(name):
    return name.lstrip(EMOJIS + " ").strip()


def icon_for(faction, sub=None):
    """Path of the SVG icon for a faction, or for a subfaction if given.

    Mapping rule: folder display name minus emoji, spaces -> underscores,
    suffixed with _Icon.svg, inside ICONS_DIR/<stripped faction name>/.
    """
    fac = strip_emoji(faction)
    if sub and sub != "<none>":
        name = strip_emoji(sub)
    else:
        name = fac
    return os.path.join(ICONS_DIR, fac, name.replace(" ", "_") + "_Icon.svg")


def load_config():
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)
    except OSError as e:
        print(f"Warning: could not write config: {e}", file=sys.stderr)


def ensure_structure(root):
    """Create the hard-coded faction/subfaction folder tree if missing."""
    for fac, subs in STRUCTURE.items():
        os.makedirs(os.path.join(root, fac), exist_ok=True)
        for sub in subs:
            os.makedirs(os.path.join(root, fac, sub), exist_ok=True)


class MainWindow(QWidget):
    def __init__(self, args):
        super().__init__()
        self.args = args
        self.setWindowTitle("Save Loadout Image")
        self.setWindowIcon(QIcon(ICON_PATH))
        self._pix = None
        self._src_path = None
        self._preview_tmp = None
        self._root = args.root
        self._config = load_config()

        # ----- left: image -----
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

        self.overlay_check = QCheckBox("Overlay Faction Icon")
        self.overlay_check.setChecked(
            bool(self._config.get("overlay_enabled", False)))

        right = QVBoxLayout()
        right.addWidget(QLabel("Faction"))
        right.addWidget(self.faction_box)
        right.addWidget(QLabel("Subfolder"))
        right.addWidget(self.sub_box)
        right.addWidget(new_sub_btn)
        right.addWidget(self.overlay_check)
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
        self.faction_box.currentTextChanged.connect(self._refresh_preview)
        self.sub_box.currentTextChanged.connect(self._refresh_preview)
        new_sub_btn.clicked.connect(self.new_subfolder)
        self.overlay_check.toggled.connect(self._overlay_toggled)
        self.overlay_check.toggled.connect(self._refresh_preview)

        ensure_structure(self._root)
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

    # ---------------- config ----------------

    def _overlay_toggled(self, checked):
        self._config["overlay_enabled"] = checked
        save_config(self._config)

    # ---------------- root / destination ----------------

    def reload_root(self):
        self.faction_box.blockSignals(True)
        self.faction_box.clear()
        self.faction_box.addItem("<none>")
        self.faction_box.addItems(STRUCTURE.keys())
        self.faction_box.blockSignals(False)
        self.refresh_subs()

    def refresh_subs(self, *_):
        self.sub_box.clear()
        self.sub_box.addItem("<none>")
        faction = self.faction_box.currentText()
        if faction and faction in STRUCTURE:
            self.sub_box.addItems(STRUCTURE[faction])

    def new_subfolder(self):
        faction = self.faction_box.currentText()
        if not faction or faction == "<none>":
            return
        name, ok = QInputDialog.getText(self, "New subfolder", "Name:")
        if ok and name.strip():
            full = name.strip()
            if not full.startswith(tuple(EMOJIS)):
                full = faction[0] + " " + full  # inherit faction emoji
            os.makedirs(os.path.join(self._root, faction, full), exist_ok=True)
            STRUCTURE[faction].append(full)
            STRUCTURE[faction].sort()
            save_config(self._config)
            self.refresh_subs()
            self.sub_box.setCurrentText(full)

    # ---------------- image ----------------

    def load_image(self, path):
        pix = QPixmap(path)
        if pix.isNull():
            print(f"Could not load image: {path}", file=sys.stderr)
            return False
        self._pix = pix
        self._src_path = path
        self._preview_tmp = None
        self._fit_window_to_image(pix)
        self._refresh_preview()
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

    # ---------------- overlay / live preview ----------------

    def _display(self, pix):
        """Show pix in the image label, scaled to the current label size."""
        scaled = pix.scaled(
            max(self.image_label.width(), 1),
            max(self.image_label.height(), 1),
            Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_label.setPixmap(scaled)
        self.image_label.setText("")

    def _refresh_preview(self, *_):
        """Re-render the icon overlay into the preview when relevant picks change.

        Renders asynchronously (QTimer.singleShot(0)) so combo signals settle
        before the magick subprocess runs.
        """
        if self._pix is None:
            return
        QTimer.singleShot(0, self._render_preview)

    def _render_preview(self):
        if self._pix is None:
            return
        # drop any previous preview render
        if self._preview_tmp:
            try:
                os.remove(self._preview_tmp)
            except OSError:
                pass
            self._preview_tmp = None

        rendered = self._make_overlaid(self._src_path) \
            if self.overlay_check.isChecked() else None
        if rendered:
            self._preview_tmp = rendered
            self._display(QPixmap(rendered))
        else:
            self._display(self._pix)

    def _make_overlaid(self, src_path):
        """Composite the selected icon onto a copy of the image.

        Returns the path of the overlaid temp PNG, or None on any failure
        (caller then falls back to the unmodified source).
        """
        faction = self.faction_box.currentText()
        if not faction or faction == "<none>":
            return None
        icon = icon_for(faction, self.sub_box.currentText())
        if not os.path.isfile(icon):
            print(f"Warning: icon not found, saving without overlay: {icon}",
                  file=sys.stderr)
            return None

        out = os.path.join("/tmp", f"hd2_overlay_{os.getpid()}.png")
        cmd = ["magick", src_path,
               "-background", "black", icon,
               "-gravity", "NorthWest",
               #"-geometry", "100x100+50+50",
               "-geometry", "84x84+10+10",
               "-composite", out]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            detail = getattr(e, "stderr", b"") or b""
            print(f"Warning: overlay failed ({e}) {detail!r}; "
                  f"saving without overlay.", file=sys.stderr)
            return None
        return out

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

        # use the live-previewed render when present; it was produced with
        # exactly one icon: the subfaction's when one is selected, else the
        # base faction's.
        src = self._preview_tmp or self._src_path

        ext = os.path.splitext(src)[1].lower() or ".png"
        safe = title.replace("/", "_")
        dest = os.path.join(dest_dir, safe + ext)
        n = 2
        while os.path.exists(dest):
            dest = os.path.join(dest_dir, f"{safe}_{n}{ext}")
            n += 1
        shutil.copy2(src, dest)
        print(f"Saved: {dest}")
        if self._preview_tmp:
            try:
                os.remove(self._preview_tmp)
            except OSError:
                pass
            self._preview_tmp = None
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
