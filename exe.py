import sys
import os
import time
import shutil
import subprocess
import tempfile
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QFileDialog, QVBoxLayout,
    QHBoxLayout, QBoxLayout, QMessageBox, QLineEdit, QProgressBar, QTextEdit,
    QComboBox, QCheckBox, QGridLayout, QGroupBox, QScrollArea, QSizePolicy
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QUrl, QTimer
from PyQt6.QtGui import QIcon, QPixmap, QDesktopServices, QDragEnterEvent, QDropEvent

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

APP_LOGO_DIR = r"C:\Users\LAPTOP-ARTOR\Desktop\PyForge Studio"


def get_pyinstaller_base_cmd():
    """پیدا کردن مسیر واقعی Python یا PyInstaller حتی زمانی که خود برنامه EXE است"""
    if not getattr(sys, "frozen", False):
        return [sys.executable, "-m", "PyInstaller"]

    pyinstaller_exe = shutil.which("pyinstaller")
    if pyinstaller_exe:
        return [pyinstaller_exe]

    python_exe = shutil.which("python") or shutil.which("python3")
    if python_exe:
        return [python_exe, "-m", "PyInstaller"]

    return None


def find_app_logo():
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(base_dir, "1.ico"),
        os.path.join(base_dir, "2.png"),
        os.path.join(APP_LOGO_DIR, "2.png"),
        os.path.join(APP_LOGO_DIR, "1.ico"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return ""


def convert_to_ico(image_path):
    if image_path.lower().endswith(".ico") or not HAS_PIL:
        return image_path
    temp_ico = os.path.join(tempfile.gettempdir(), f"pyforge_icon_{int(time.time())}.ico")
    img = Image.open(image_path).convert("RGBA")
    img.save(temp_ico, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])
    return temp_ico


class BuildThread(QThread):
    log_signal = pyqtSignal(str)
    done_signal = pyqtSignal(bool, str)

    def __init__(self, pyinstaller_cmd, config):
        super().__init__()
        self.pyinstaller_cmd = pyinstaller_cmd
        self.config = config
        self.process = None
        self._is_cancelled = False

    def stop(self):
        self._is_cancelled = True
        if self.process and self.process.poll() is None:
            self.process.terminate()

    def run(self):
        try:
            self.log_signal.emit("⚡ در حال ساخت فایل EXE...")
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            self.process = subprocess.Popen(
                self.pyinstaller_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creation_flags
            )

            for line in iter(self.process.stdout.readline, ""):
                if self._is_cancelled:
                    self.done_signal.emit(False, "⛔ فرآیند توسط کاربر متوقف شد.")
                    return
                text = line.rstrip()
                if text:
                    self.log_signal.emit(text)

            self.process.wait()

            if self._is_cancelled:
                self.done_signal.emit(False, "⛔ فرآیند توسط کاربر متوقف شد.")
                return

            if self.process.returncode != 0:
                self.done_signal.emit(False, "❌ خطا در ساخت EXE! جزئیات را در کادر بالا بررسی کنید.")
                return

            if self.config["clean_build"]:
                self._cleanup()

            self.done_signal.emit(True, "✅ فایل EXE با موفقیت ساخته شد!")

        except Exception as e:
            self.done_signal.emit(False, f"⚠️ خطای اجرا: {e}")

    def _cleanup(self):
        try:
            shutil.rmtree(self.config["work_path"], ignore_errors=True)
            spec_file = os.path.join(self.config["spec_path"], f"{self.config['app_name']}.spec")
            if os.path.exists(spec_file):
                os.remove(spec_file)
        except Exception:
            pass


class PyForgeStudio(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PyForge Studio")
        self.resize(780, 600)
        self.setMinimumSize(440, 480)
        self.setAcceptDrops(True)

        self.logo_path = find_app_logo()
        if self.logo_path:
            self.setWindowIcon(QIcon(self.logo_path))

        self.file_path = ""
        self.icon_path = ""
        # مسیر خروجی امن روی دسکتاپ تا در حالت نصب‌شده هم بدون مشکل دسترسی کار کند
        self.output_path = os.path.join(os.path.expanduser("~"), "Desktop", "PyForge_Output")
        self.build_thread = None
        self.start_time = 0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_timer)

        self.init_ui()
        self.apply_theme()

    def init_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        container = QWidget()
        self.main_layout = QVBoxLayout(container)
        self.main_layout.setSpacing(14)
        self.main_layout.setContentsMargins(20, 18, 20, 18)

        # --- هدر ---
        header = QHBoxLayout()
        header.setSpacing(12)
        header_logo = QLabel()
        header_logo.setFixedSize(50, 50)
        if self.logo_path:
            pix = QPixmap(self.logo_path).scaled(
                50, 50, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            header_logo.setPixmap(pix)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_lbl = QLabel("PyForge Studio")
        title_lbl.setObjectName("AppTitle")
        subtitle_lbl = QLabel("تبدیل سریع و حرفه‌ای فایل‌های پایتون به فایل اجرایی (EXE)")
        subtitle_lbl.setObjectName("AppSubtitle")
        subtitle_lbl.setWordWrap(True)
        title_box.addWidget(title_lbl)
        title_box.addWidget(subtitle_lbl)

        header.addWidget(header_logo)
        header.addLayout(title_box, 1)
        self.main_layout.addLayout(header)

        # --- مسیرها و نام ---
        grid = QGridLayout()
        grid.setSpacing(10)
        grid.setColumnStretch(1, 1)

        self.file_input = QLineEdit()
        self.file_input.setReadOnly(True)
        self.file_input.setPlaceholderText("فایل Python را انتخاب کنید یا بکشید و اینجا رها کنید...")
        btn_browse = QPushButton("انتخاب فایل")
        btn_browse.clicked.connect(self.open_file)

        self.app_name_input = QLineEdit()
        self.app_name_input.setPlaceholderText("نام نرم‌افزار خروجی (مثلاً MyApp)")

        self.output_input = QLineEdit(self.output_path)
        self.output_input.setReadOnly(True)
        btn_out = QPushButton("مسیر خروجی")
        btn_out.clicked.connect(self.choose_output_folder)

        grid.addWidget(QLabel("📂 فایل پایتون:"), 0, 0)
        grid.addWidget(self.file_input, 0, 1)
        grid.addWidget(btn_browse, 0, 2)

        grid.addWidget(QLabel("🏷 نام خروجی:"), 1, 0)
        grid.addWidget(self.app_name_input, 1, 1, 1, 2)

        grid.addWidget(QLabel("📁 مسیر ذخیره:"), 2, 0)
        grid.addWidget(self.output_input, 2, 1)
        grid.addWidget(btn_out, 2, 2)

        self.main_layout.addLayout(grid)

        # --- بخش میانی ریسپانسیو ---
        self.middle_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.middle_layout.setSpacing(12)

        opts_box = QGroupBox("تنظیمات ساخت EXE")
        opts_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        opts_layout = QVBoxLayout(opts_box)
        opts_layout.setSpacing(10)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["One File (یک فایل exe مستقل)", "One Dir (پوشه - سرعت اجرای بالاتر)"])

        self.type_combo = QComboBox()
        self.type_combo.addItems(["Windowed (بدون پنجره مشکی کنسول)", "Console Mode (با کنسول)"])

        self.chk_clean = QCheckBox("🧹 پاکسازی خودکار فایل‌های اضافه بعد از ساخت")
        self.chk_clean.setChecked(True)

        opts_layout.addWidget(self.mode_combo)
        opts_layout.addWidget(self.type_combo)
        opts_layout.addWidget(self.chk_clean)

        icon_box = QGroupBox("لوگو / آیکون نرم‌افزار")
        icon_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        icon_layout = QVBoxLayout(icon_box)
        icon_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_layout.setSpacing(8)

        self.icon_preview = QLabel("بدون آیکون")
        self.icon_preview.setFixedSize(68, 68)
        self.icon_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_preview.setStyleSheet("border: 1px dashed #30363D; border-radius: 10px; color: #8B949E;")

        icon_btns = QHBoxLayout()
        btn_icon = QPushButton("🎭 انتخاب لوگو")
        btn_icon.clicked.connect(self.choose_icon)
        btn_clear_icon = QPushButton("حذف")
        btn_clear_icon.clicked.connect(self.clear_icon)
        icon_btns.addWidget(btn_icon, 2)
        icon_btns.addWidget(btn_clear_icon, 1)

        icon_layout.addWidget(self.icon_preview, alignment=Qt.AlignmentFlag.AlignCenter)
        icon_layout.addLayout(icon_btns)

        self.middle_layout.addWidget(opts_box, 3)
        self.middle_layout.addWidget(icon_box, 2)
        self.main_layout.addLayout(self.middle_layout)

        # --- دکمه اجرا و تایمر ---
        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        self.btn_build = QPushButton("🚀 شروع ساخت EXE")
        self.btn_build.setObjectName("PrimaryBtn")
        self.btn_build.setMinimumHeight(44)
        self.btn_build.clicked.connect(self.start_build)

        self.btn_stop = QPushButton("⛔ توقف")
        self.btn_stop.setObjectName("DangerBtn")
        self.btn_stop.setMinimumHeight(44)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_build)

        self.timer_label = QLabel("⏱ 00:00")
        self.timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer_label.setMinimumWidth(68)

        action_row.addWidget(self.btn_build, 4)
        action_row.addWidget(self.btn_stop, 1)
        action_row.addWidget(self.timer_label)
        self.main_layout.addLayout(action_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.main_layout.addWidget(self.progress)

        # --- لاگ وضعیت ---
        self.output_box = QTextEdit()
        self.output_box.setReadOnly(True)
        self.output_box.setPlaceholderText("وضعیت ساخت اینجا نمایش داده می‌شود...")
        self.output_box.setMinimumHeight(100)
        self.output_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.main_layout.addWidget(self.output_box, 1)

        scroll.setWidget(container)
        outer_layout.addWidget(scroll)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() < 640:
            self.middle_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self.main_layout.setContentsMargins(12, 12, 12, 12)
        else:
            self.middle_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self.main_layout.setContentsMargins(20, 18, 20, 18)

    def apply_theme(self):
        self.setStyleSheet("""
        QWidget {
            background-color: #0D1117;
            color: #E6EDF3;
            font-family: "Segoe UI", "Tahoma", sans-serif;
            font-size: 13px;
        }
        QScrollBar:vertical {
            background: #0D1117;
            width: 8px;
            border-radius: 4px;
        }
        QScrollBar::handle:vertical {
            background: #30363D;
            border-radius: 4px;
            min-height: 24px;
        }
        QScrollBar::handle:vertical:hover {
            background: #00E676;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
        QLabel#AppTitle {
            font-size: 22px;
            font-weight: bold;
            color: #00E676;
        }
        QLabel#AppSubtitle {
            font-size: 12px;
            color: #8B949E;
        }
        QGroupBox {
            border: 1px solid #21262D;
            border-radius: 10px;
            margin-top: 10px;
            padding-top: 12px;
            font-weight: bold;
            color: #00E676;
            background-color: #161B22;
        }
        QLineEdit, QComboBox {
            background-color: #0D1117;
            color: #E6EDF3;
            border: 1px solid #30363D;
            border-radius: 7px;
            padding: 8px;
        }
        QLineEdit:focus, QComboBox:focus {
            border: 1px solid #00E676;
        }
        QPushButton {
            background-color: #21262D;
            color: #E6EDF3;
            border: 1px solid #30363D;
            border-radius: 7px;
            padding: 8px 12px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #2B333E;
            border-color: #00E676;
            color: #00E676;
        }
        QPushButton#PrimaryBtn {
            background-color: #00C853;
            color: #0D1117;
            border: none;
            font-size: 15px;
        }
        QPushButton#PrimaryBtn:hover {
            background-color: #00E676;
        }
        QPushButton#DangerBtn {
            background-color: #3D1A1A;
            color: #FF6B6B;
            border: 1px solid #FF6B6B;
        }
        QPushButton#DangerBtn:hover {
            background-color: #FF4C4C;
            color: white;
        }
        QTextEdit {
            background-color: #090C10;
            color: #39FF14;
            border: 1px solid #21262D;
            border-radius: 8px;
            font-family: Consolas, monospace;
            font-size: 12px;
        }
        QProgressBar {
            background-color: #161B22;
            border: 1px solid #30363D;
            border-radius: 6px;
            text-align: center;
            height: 20px;
            color: white;
            font-weight: bold;
        }
        QProgressBar::chunk {
            background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00C853, stop:1 #69F0AE);
            border-radius: 5px;
        }
        """)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().endswith(".py"):
                    event.acceptProposedAction()
                    return

    def dropEvent(self, event: QDropEvent):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.endswith(".py"):
                self.set_python_file(path)
                break

    def set_python_file(self, path):
        self.file_path = path
        self.file_input.setText(path)
        if not self.app_name_input.text().strip():
            self.app_name_input.setText(os.path.splitext(os.path.basename(path))[0])

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب فایل Python", "", "Python Files (*.py)")
        if path:
            self.set_python_file(path)

    def choose_output_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "انتخاب مسیر خروجی")
        if folder:
            self.output_path = folder
            self.output_input.setText(folder)

    def choose_icon(self):
        filt = "Images (*.ico *.png *.jpg *.jpeg)" if HAS_PIL else "Icon Files (*.ico)"
        icon, _ = QFileDialog.getOpenFileName(self, "انتخاب لوگو", "", filt)
        if icon:
            self.icon_path = icon
            pix = QPixmap(icon).scaled(
                64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            self.icon_preview.setPixmap(pix)

    def clear_icon(self):
        self.icon_path = ""
        self.icon_preview.clear()
        self.icon_preview.setText("بدون آیکون")

    def start_build(self):
        if not self.file_path or not os.path.exists(self.file_path):
            QMessageBox.warning(self, "⚠️", "لطفاً ابتدا فایل Python را انتخاب کنید!")
            return

        base_cmd = get_pyinstaller_base_cmd()
        if not base_cmd:
            QMessageBox.critical(self, "خطا ❌", "پایتون یا PyInstaller روی سیستم یافت نشد!\nلطفاً نصب کنید:\npip install pyinstaller")
            return

        try:
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            subprocess.run(
                base_cmd + ["--version"],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=creation_flags
            )
        except Exception:
            QMessageBox.critical(self, "PyInstaller یافت نشد ❌", "لطفاً با این دستور نصب کنید:\n\npip install pyinstaller")
            return

        os.makedirs(self.output_path, exist_ok=True)
        app_name = self.app_name_input.text().strip() or os.path.splitext(os.path.basename(self.file_path))[0]
        is_onefile = self.mode_combo.currentIndex() == 0
        window_mode = "--windowed" if self.type_combo.currentIndex() == 0 else "--console"

        work_path = os.path.join(tempfile.gettempdir(), f"pyforge_build_{app_name}")
        spec_path = tempfile.gettempdir()

        cmd = base_cmd + [
            "--onefile" if is_onefile else "--onedir",
            window_mode,
            "--name", app_name,
            "--distpath", self.output_path,
            "--workpath", work_path,
            "--specpath", spec_path,
            "--log-level", "WARN",
            "--noconfirm",
            "--noupx"
        ]

        if self.icon_path:
            try:
                ico_path = convert_to_ico(self.icon_path)
                cmd.extend(["--icon", ico_path])
            except Exception as e:
                QMessageBox.warning(self, "خطای آیکون", f"تبدیل آیکون انجام نشد: {e}")

        cmd.append(self.file_path)

        config = {
            "app_name": app_name,
            "work_path": work_path,
            "spec_path": spec_path,
            "clean_build": self.chk_clean.isChecked(),
        }

        self.output_box.clear()
        self.output_box.append(f"📁 مسیر خروجی: {self.output_path}")

        self.progress.setRange(0, 0)
        self.btn_build.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.start_time = time.time()
        self.timer_label.setText("⏱ 00:00")
        self.timer.start(1000)

        self.build_thread = BuildThread(cmd, config)
        self.build_thread.log_signal.connect(self.output_box.append)
        self.build_thread.done_signal.connect(self.on_done)
        self.build_thread.start()

    def stop_build(self):
        if self.build_thread:
            self.build_thread.stop()
            self.btn_stop.setEnabled(False)

    def update_timer(self):
        elapsed = int(time.time() - self.start_time)
        mins, secs = divmod(elapsed, 60)
        self.timer_label.setText(f"⏱ {mins:02d}:{secs:02d}")

    def on_done(self, success, msg):
        self.timer.stop()
        self.progress.setRange(0, 100)
        self.btn_build.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.output_box.append(msg)

        if success:
            self.progress.setValue(100)
            QMessageBox.information(self, "موفقیت ✅", f"{msg}\n📁 مسیر:\n{self.output_path}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.output_path))
        else:
            self.progress.setValue(0)
            QMessageBox.critical(self, "خطا ❌", msg)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = PyForgeStudio()
    window.show()
    sys.exit(app.exec())
