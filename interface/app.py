"""Primary JARVIS desktop experience: chat, tasks, memory, voice, and telemetry."""
from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Any

import psutil
from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.brain import Brain
from interface.workers import FunctionWorker
from voice.local_voice import LocalVoiceManager
from voice.wake_word import WakeWordWorker


BG = "#071018"
SIDEBAR = "#091722"
PANEL = "#0d202c"
PANEL_ALT = "#102936"
BORDER = "#1d4554"
CYAN = "#48e6f2"
CYAN_DIM = "#1aa7b7"
TEXT = "#e8f5f7"
MUTED = "#89a6af"
GREEN = "#65e6ad"
AMBER = "#f1c66d"
RED = "#ff7e83"


APP_STYLE = f"""
QWidget {{
    background: {BG};
    color: {TEXT};
    font-family: "Segoe UI";
    font-size: 13px;
}}
QMainWindow {{ background: {BG}; }}
QFrame#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
QFrame#TopBar {{ background: {BG}; border-bottom: 1px solid {BORDER}; }}
QFrame#Panel {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 13px;
}}
QLabel#Brand {{
    color: {CYAN};
    font-size: 22px;
    font-weight: 700;
    letter-spacing: 5px;
}}
QLabel#PageTitle {{ color: {TEXT}; font-size: 24px; font-weight: 650; }}
QLabel#SectionTitle {{ color: {CYAN}; font-size: 11px; font-weight: 700; letter-spacing: 2px; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#MetricValue {{ color: {TEXT}; font-size: 26px; font-weight: 650; }}
QLabel#Status {{ color: {GREEN}; font-size: 12px; font-weight: 700; }}
QPushButton {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 10px 15px;
    color: {TEXT};
    font-weight: 600;
}}
QPushButton:hover {{ border-color: {CYAN_DIM}; background: #143342; }}
QPushButton:disabled {{ color: #58717a; background: #101e26; border-color: #1c3039; }}
QPushButton#Primary {{
    background: #0b7280;
    border: 1px solid #27bdc9;
    color: #ffffff;
}}
QPushButton#Primary:hover {{ background: #0d8996; }}
QPushButton#Nav {{
    text-align: left;
    padding: 12px 14px;
    background: transparent;
    border: 1px solid transparent;
    color: {MUTED};
}}
QPushButton#Nav:hover {{ color: {TEXT}; background: #102631; }}
QPushButton#Nav:checked {{
    color: {CYAN};
    background: #102d39;
    border: 1px solid #245765;
}}
QLineEdit, QTextEdit {{
    background: #081821;
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 10px 12px;
    color: {TEXT};
    selection-background-color: #176879;
}}
QLineEdit:focus, QTextEdit:focus {{ border-color: {CYAN_DIM}; }}
QListWidget {{
    background: #081821;
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 5px;
    outline: 0;
}}
QListWidget::item {{ padding: 10px; border-radius: 6px; }}
QListWidget::item:selected {{ background: #143b49; color: {CYAN}; }}
QScrollArea {{ border: none; background: transparent; }}
QCheckBox {{ color: {MUTED}; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
"""


def _panel(title: str, subtitle: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("Panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(17, 15, 17, 15)
    layout.setSpacing(10)
    heading = QLabel(title.upper())
    heading.setObjectName("SectionTitle")
    layout.addWidget(heading)
    if subtitle:
        hint = QLabel(subtitle)
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
    return frame, layout


class MetricCard(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("Panel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        label = QLabel(title.upper())
        label.setObjectName("SectionTitle")
        self.value = QLabel("--")
        self.value.setObjectName("MetricValue")
        self.caption = QLabel("Waiting for telemetry")
        self.caption.setObjectName("Muted")
        layout.addWidget(label)
        layout.addWidget(self.value)
        layout.addWidget(self.caption)

    def update_value(self, value: str, caption: str):
        self.value.setText(value)
        self.caption.setText(caption)


class CoreOrb(QWidget):
    """Animated desktop core visual, driven by the live assistant state."""

    def __init__(self):
        super().__init__()
        self.phase = 0
        self.active = False
        self.setFixedSize(220, 220)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(35)

    def set_active(self, active: bool):
        self.active = bool(active)
        self.update()

    def _tick(self):
        self.phase = (self.phase + (4 if self.active else 2)) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2

        glow = QRadialGradient(cx, cy, 72)
        glow.setColorAt(0.0, QColor(18, 145, 173, 115 if self.active else 75))
        glow.setColorAt(0.45, QColor(11, 70, 91, 65))
        glow.setColorAt(1.0, QColor(7, 16, 24, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(QRectF(cx - 84, cy - 84, 168, 168))

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(CYAN_DIM), 1.2))
        painter.drawEllipse(QRectF(cx - 72, cy - 72, 144, 144))
        painter.setPen(QPen(QColor(BORDER), 2))
        painter.drawEllipse(QRectF(cx - 60, cy - 60, 120, 120))

        ring_pen = QPen(QColor(CYAN if self.active else CYAN_DIM), 3)
        painter.setPen(ring_pen)
        painter.drawArc(
            int(cx - 67), int(cy - 67), 134, 134,
            int(self.phase * 16), 92 * 16,
        )
        painter.drawArc(
            int(cx - 67), int(cy - 67), 134, 134,
            int((self.phase + 180) * 16), 42 * 16,
        )

        inner = QRadialGradient(cx - 8, cy - 10, 48)
        inner.setColorAt(0.0, QColor("#d9ffff"))
        inner.setColorAt(0.25, QColor("#36d9ee"))
        inner.setColorAt(0.72, QColor("#087b9d"))
        inner.setColorAt(1.0, QColor("#062d42"))
        painter.setBrush(QBrush(inner))
        painter.setPen(QPen(QColor("#79f2ff"), 1))
        painter.drawEllipse(QRectF(cx - 34, cy - 34, 68, 68))

        painter.setPen(QColor(TEXT))
        font = QFont("Segoe UI", 8)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            int(cx - 80), int(cy + 91), 160, 18,
            Qt.AlignCenter,
            "PROCESSING" if self.active else "JARVIS CORE",
        )


class JarvisWindow(QMainWindow):
    def __init__(self, brain: Brain | None = None):
        super().__init__()
        self.brain = brain or Brain()
        self._workers: set[FunctionWorker] = set()
        self._chat_busy = False
        self._task_busy = False
        self._last_assistant_text = ""
        self._wake_worker: WakeWordWorker | None = None

        self.setWindowTitle("JARVIS OS")
        self.setMinimumSize(1120, 720)
        self.resize(1480, 920)
        self.setStyleSheet(APP_STYLE)

        self._build_shell()
        self._build_dashboard()
        self._build_chat()
        self._build_tasks()
        self._build_memory()
        self._build_settings()
        self.navigate("chat")
        self._load_chat_history()
        self.refresh_tasks()
        self.refresh_memory()

        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.timeout.connect(self.refresh_telemetry)
        self.telemetry_timer.start(1800)
        self.refresh_telemetry()
        self._refresh_provider_badge()

    # ------------------------------------------------------------------
    # Window shell and navigation
    # ------------------------------------------------------------------

    def _build_shell(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(218)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(16, 22, 16, 18)
        side_layout.setSpacing(8)

        brand = QLabel("J A R V I S")
        brand.setObjectName("Brand")
        side_layout.addWidget(brand)

        tagline = QLabel("PERSONAL INTELLIGENCE")
        tagline.setObjectName("Muted")
        tagline.setStyleSheet("font-size: 9px; letter-spacing: 2px;")
        side_layout.addWidget(tagline)
        side_layout.addSpacing(24)

        self.nav_buttons: dict[str, QPushButton] = {}
        for key, label in [
            ("dashboard", "◈   Overview"),
            ("chat", "◉   Assistant"),
            ("tasks", "▤   Task Center"),
            ("memory", "⌘   Memory"),
            ("settings", "⚙   System"),
        ]:
            button = QPushButton(label)
            button.setObjectName("Nav")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, name=key: self.navigate(name))
            side_layout.addWidget(button)
            self.nav_buttons[key] = button

        side_layout.addStretch()

        local_label = QLabel("LOCAL-FIRST ENGINE")
        local_label.setObjectName("SectionTitle")
        side_layout.addWidget(local_label)
        self.sidebar_provider = QLabel("Ollama • checking")
        self.sidebar_provider.setObjectName("Muted")
        self.sidebar_provider.setWordWrap(True)
        side_layout.addWidget(self.sidebar_provider)

        privacy = QLabel("Your data stays on this device unless cloud inference is explicitly enabled.")
        privacy.setObjectName("Muted")
        privacy.setWordWrap(True)
        privacy.setStyleSheet("font-size: 10px;")
        side_layout.addSpacing(12)
        side_layout.addWidget(privacy)

        content_area = QWidget()
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(24, 18, 24, 18)
        content_layout.setSpacing(16)

        top = QFrame()
        top.setObjectName("TopBar")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 12)

        self.page_heading = QLabel("Overview")
        self.page_heading.setObjectName("PageTitle")
        self.provider_badge = QLabel("●  LOCAL AI")
        self.provider_badge.setObjectName("Status")
        self.global_status = QLabel("SYSTEM READY")
        self.global_status.setObjectName("Muted")
        top_layout.addWidget(self.page_heading)
        top_layout.addStretch()
        top_layout.addWidget(self.provider_badge)
        top_layout.addSpacing(18)
        top_layout.addWidget(self.global_status)
        content_layout.addWidget(top)

        self.pages = QStackedWidget()
        content_layout.addWidget(self.pages, 1)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(content_area, 1)
        self.setCentralWidget(root)
        self.navigate("chat")

    def navigate(self, page: str):
        indexes = {
            "dashboard": 0,
            "chat": 1,
            "tasks": 2,
            "memory": 3,
            "settings": 4,
        }
        if page not in indexes:
            return
        self.pages.setCurrentIndex(indexes[page])
        titles = {
            "dashboard": "Overview",
            "chat": "Assistant",
            "tasks": "Task Center",
            "memory": "Memory",
            "settings": "System",
        }
        self.page_heading.setText(titles[page])
        for key, button in self.nav_buttons.items():
            button.setChecked(key == page)

    def _add_page(self, page: QWidget):
        self.pages.addWidget(page)

    # ------------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------------

    def _build_dashboard(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(16)

        intro = QLabel("Your personal intelligence layer is ready.")
        intro.setObjectName("Muted")
        layout.addWidget(intro)

        metrics = QGridLayout()
        metrics.setSpacing(12)
        self.cpu_metric = MetricCard("Processor")
        self.ram_metric = MetricCard("Memory")
        self.disk_metric = MetricCard("Storage")
        self.gpu_metric = MetricCard("Graphics")
        for index, card in enumerate([
            self.cpu_metric, self.ram_metric, self.disk_metric, self.gpu_metric
        ]):
            metrics.addWidget(card, 0, index)
        layout.addLayout(metrics)

        middle = QHBoxLayout()
        provider_panel, provider_layout = _panel(
            "Intelligence Core",
            "The configured provider and local runtime status.",
        )
        self.dashboard_provider = QLabel("Checking provider…")
        self.dashboard_provider.setWordWrap(True)
        self.dashboard_provider.setStyleSheet(f"font-size: 18px; color: {CYAN};")
        self.dashboard_model = QLabel("Model: --")
        self.dashboard_model.setObjectName("Muted")
        self.dashboard_cloud = QLabel("Cloud fallback: --")
        self.dashboard_cloud.setObjectName("Muted")
        provider_layout.addWidget(self.dashboard_provider)
        provider_layout.addWidget(self.dashboard_model)
        provider_layout.addWidget(self.dashboard_cloud)

        core_panel, core_layout = _panel(
            "JARVIS Core",
            "Live visual state of the desktop assistant.",
        )
        self.core_orb = CoreOrb()
        core_layout.addWidget(self.core_orb, alignment=Qt.AlignCenter)

        task_panel, task_layout = _panel(
            "Active Work",
            "Your latest task plans and their current state.",
        )
        self.dashboard_tasks = QListWidget()
        self.dashboard_tasks.setMinimumHeight(190)
        task_layout.addWidget(self.dashboard_tasks)
        middle.addWidget(provider_panel, 1)
        middle.addWidget(core_panel, 1)
        middle.addWidget(task_panel, 1)
        layout.addLayout(middle, 1)

        actions = QHBoxLayout()
        chat_button = QPushButton("Open Assistant")
        chat_button.setObjectName("Primary")
        chat_button.clicked.connect(lambda: self.navigate("chat"))
        tasks_button = QPushButton("Open Task Center")
        tasks_button.clicked.connect(lambda: self.navigate("tasks"))
        actions.addWidget(chat_button)
        actions.addWidget(tasks_button)
        actions.addStretch()
        layout.addLayout(actions)

        self._add_page(page)

    def refresh_telemetry(self):
        try:
            cpu = psutil.cpu_percent()
            memory = psutil.virtual_memory()
            root_path = Path(os.path.abspath(os.sep))
            try:
                disk = psutil.disk_usage(str(root_path))
            except Exception:
                disk = psutil.disk_usage(os.getcwd())

            self.cpu_metric.update_value(
                f"{cpu:.0f}%",
                f"{psutil.cpu_count(logical=True) or '--'} logical processors",
            )
            self.ram_metric.update_value(
                f"{memory.percent:.0f}%",
                f"{memory.used / (1024 ** 3):.1f} / {memory.total / (1024 ** 3):.1f} GB",
            )
            self.disk_metric.update_value(
                f"{disk.percent:.0f}%",
                f"{disk.free / (1024 ** 3):.1f} GB free",
            )
        except Exception as error:
            self.global_status.setText(f"TELEMETRY: {error}")

        try:
            import subprocess
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                parts = [part.strip() for part in result.stdout.strip().split(",")]
                if len(parts) >= 5:
                    self.gpu_metric.update_value(
                        f"{parts[1]}%",
                        f"{parts[0]} • {parts[2]}/{parts[3]} MB • {parts[4]}°C",
                    )
                else:
                    self.gpu_metric.update_value("Online", result.stdout.strip())
            else:
                self.gpu_metric.update_value("Unavailable", "NVIDIA telemetry not found")
        except Exception:
            self.gpu_metric.update_value("Unavailable", "Optional NVIDIA telemetry")

    def _refresh_provider_badge(self):
        try:
            status = self.brain.providers.status()
            provider = status.get("configured", "unknown")
            model = status.get("local_model", "--")
            fallback = status.get("cloud_fallback_enabled", False)
            self.sidebar_provider.setText(f"{provider.upper()} • {model}")
            self.provider_badge.setText(f"●  {provider.upper()} CONFIGURED")
            self.dashboard_provider.setText(f"{provider.upper()} provider")
            self.dashboard_model.setText(f"Local model: {model}")
            self.dashboard_cloud.setText(
                f"Cloud fallback: {'Enabled' if fallback else 'Disabled'}"
            )
        except Exception as error:
            self.sidebar_provider.setText("Provider status unavailable")
            self.dashboard_provider.setText(str(error))

    # ------------------------------------------------------------------
    # Assistant chat
    # ------------------------------------------------------------------

    def _build_chat(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 5, 0, 0)
        layout.setSpacing(12)

        subtitle = QLabel(
            "Talk naturally. JARVIS uses your configured intelligence provider, memory, and tools."
        )
        subtitle.setObjectName("Muted")
        layout.addWidget(subtitle)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chat_scroll.setStyleSheet("QScrollArea { background: transparent; }")

        self.chat_canvas = QWidget()
        self.chat_messages = QVBoxLayout(self.chat_canvas)
        self.chat_messages.setContentsMargins(8, 8, 8, 8)
        self.chat_messages.setSpacing(12)
        self.chat_messages.addStretch()
        self.chat_scroll.setWidget(self.chat_canvas)
        layout.addWidget(self.chat_scroll, 1)

        composer, composer_layout = _panel("Message JARVIS")
        self.chat_input = QTextEdit()
        self.chat_input.setPlaceholderText(
            "Ask JARVIS to reason, research your workspace, plan work, or use an available tool…"
        )
        self.chat_input.setFixedHeight(88)
        self.chat_input.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        composer_layout.addWidget(self.chat_input)

        controls = QHBoxLayout()
        self.listen_button = QPushButton("🎙  Speak")
        self.listen_button.setToolTip(
            "One-shot local speech recognition using faster-whisper."
        )
        self.wake_button = QPushButton("Enable Hey JARVIS")
        self.wake_button.setToolTip(
            "Opt in to continuous local wake-word detection. The microphone stays active until disabled."
        )
        self.voice_replies = QCheckBox("Speak replies aloud")
        self.voice_replies.setToolTip("Uses local pyttsx3 text-to-speech when installed.")
        self.test_voice_button = QPushButton("Test voice")
        self.test_voice_button.setToolTip(
            "Play a short local speech sample without needing an AI response."
        )
        self.send_button = QPushButton("Send")
        self.send_button.setObjectName("Primary")
        self.plan_from_chat_button = QPushButton("Plan action")
        self.plan_from_chat_button.setToolTip(
            "Turn this request into an inspectable multi-step task. Sensitive actions require approval."
        )
        controls.addWidget(self.listen_button)
        controls.addWidget(self.wake_button)
        controls.addWidget(self.voice_replies)
        controls.addWidget(self.test_voice_button)
        controls.addStretch()
        controls.addWidget(self.plan_from_chat_button)
        controls.addWidget(self.send_button)
        composer_layout.addLayout(controls)
        layout.addWidget(composer)

        self.send_button.clicked.connect(self.send_message)
        self.plan_from_chat_button.clicked.connect(self.plan_chat_task)
        self.chat_input.installEventFilter(self)
        self.listen_button.clicked.connect(self.listen_for_message)
        self.wake_button.clicked.connect(self.toggle_wake_word)
        self.test_voice_button.clicked.connect(self.test_voice)
        self._add_page(page)

    def eventFilter(self, watched, event):
        from PySide6.QtCore import QEvent
        if watched is getattr(self, "chat_input", None) and event.type() == QEvent.KeyPress:
            from PySide6.QtGui import QKeyEvent
            if isinstance(event, QKeyEvent) and event.key() in (Qt.Key_Return, Qt.Key_Enter):
                if event.modifiers() & Qt.ControlModifier:
                    self.send_message()
                    return True
        return super().eventFilter(watched, event)

    def _load_chat_history(self):
        try:
            messages = self.brain.history.get_recent(
                self.brain.settings.conversation_id,
                limit=30,
            )
            if not messages:
                self._append_message(
                    "assistant",
                    "JARVIS is connected to your intelligence core. What would you like to work on?",
                )
                return
            for item in messages:
                self._append_message(item.get("role", "assistant"), item.get("content", ""))
        except Exception as error:
            self._append_message("assistant", f"Conversation history is unavailable: {error}")

    def _append_message(self, role: str, content: str):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        bubble = QFrame()
        bubble.setMaximumWidth(900)
        bubble.setStyleSheet(
            f"QFrame {{ background: {'#10313d' if role == 'user' else PANEL}; "
            f"border: 1px solid {'#246273' if role == 'user' else BORDER}; "
            "border-radius: 12px; }}"
        )
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(15, 11, 15, 11)
        name = QLabel("YOU" if role == "user" else "JARVIS")
        name.setObjectName("SectionTitle" if role != "user" else "Muted")
        label = QLabel(html.escape(str(content)).replace("\n", "<br>"))
        label.setTextFormat(Qt.RichText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bubble_layout.addWidget(name)
        bubble_layout.addWidget(label)
        if role == "user":
            row.addStretch(1)
            row.addWidget(bubble)
        else:
            row.addWidget(bubble)
            row.addStretch(1)
        # Insert before the trailing stretch.
        self.chat_messages.insertLayout(self.chat_messages.count() - 1, row)
        QTimer.singleShot(30, lambda: self.chat_scroll.verticalScrollBar().setValue(
            self.chat_scroll.verticalScrollBar().maximum()
        ))

    def plan_chat_task(self):
        """Create a task from the current chat request instead of executing it blindly."""
        goal = self.chat_input.toPlainText().strip()
        if not goal or self._task_busy or self._chat_busy:
            return

        self.chat_input.clear()
        self._append_message("user", goal)
        self._task_busy = True
        self.plan_from_chat_button.setEnabled(False)
        self.global_status.setText("PLANNING ACTION")
        self._start_worker(
            self.brain.plan_task,
            (goal,),
            lambda task, original_goal=goal: self._on_chat_task_planned(
                task, original_goal
            ),
            lambda error, original_goal=goal: self._on_chat_task_plan_error(
                error, original_goal
            ),
        )

    def _on_chat_task_planned(self, task: Any, original_goal: str):
        self._task_busy = False
        self.plan_from_chat_button.setEnabled(True)
        task_id = task.get("task_id") if isinstance(task, dict) else None
        lines = [
            "I created an execution plan. Nothing has been executed yet.",
            f"Task: {task.get('title', 'Untitled task')}",
            f"Task ID: {task_id}",
            "",
            "Proposed steps:",
        ]
        for step in task.get("steps", []):
            policy = self.brain.tools.get_tool_policy(step["tool_name"])
            lines.append(
                f"{step['position']}. {step['title']} "
                f"({step['tool_name']} · {policy})"
            )
        lines.extend([
            "",
            "Review the plan in Task Center. Approval-required actions will pause "
            "until you approve each step.",
        ])
        response = "\n".join(lines)
        self._append_message("assistant", response)
        try:
            self.brain.history.add_message(
                self.brain.settings.conversation_id, "user", original_goal
            )
            self.brain.history.add_message(
                self.brain.settings.conversation_id, "assistant", response
            )
        except Exception as error:
            self._set_status(f"Task saved; chat history could not be updated: {error}")

        self.refresh_tasks()
        self._select_task(task_id)
        self.navigate("tasks")
        self.global_status.setText("TASK PLAN READY")

    def _on_chat_task_plan_error(self, error: str, original_goal: str):
        self._task_busy = False
        self.plan_from_chat_button.setEnabled(True)
        response = f"I couldn't create a safe task plan: {error}"
        self._append_message("assistant", response)
        try:
            self.brain.history.add_message(
                self.brain.settings.conversation_id, "user", original_goal
            )
            self.brain.history.add_message(
                self.brain.settings.conversation_id, "assistant", response
            )
        except Exception:
            pass
        self.global_status.setText("SYSTEM READY")
        QMessageBox.warning(self, "Task planning failed", error)

    def send_message(self):
        message = self.chat_input.toPlainText().strip()
        if not message or self._chat_busy:
            return
        self.chat_input.clear()
        self._append_message("user", message)
        self._chat_busy = True
        self.core_orb.set_active(True)
        self.send_button.setEnabled(False)
        self.global_status.setText("JARVIS IS THINKING")
        self._start_worker(
            self.brain.respond,
            (message,),
            self._on_chat_response,
            self._on_chat_error,
        )

    def _on_chat_response(self, response: Any):
        text = str(response)
        self._last_assistant_text = text
        self._append_message("assistant", text)
        self._chat_busy = False
        self.core_orb.set_active(False)
        self.send_button.setEnabled(True)
        self.global_status.setText("SYSTEM READY")
        if self.voice_replies.isChecked():
            self._start_worker(
                LocalVoiceManager.speak,
                (text,),
                lambda _: None,
                lambda error: self._set_status(f"Voice output unavailable: {error}"),
            )

    def _on_chat_error(self, error: str):
        self._append_message("assistant", f"I couldn't complete that request: {error}")
        self._chat_busy = False
        self.core_orb.set_active(False)
        self.send_button.setEnabled(True)
        self.global_status.setText("SYSTEM READY")

    def toggle_wake_word(self):
        worker = self._wake_worker
        if worker is not None and worker.isRunning():
            self.wake_button.setEnabled(False)
            self._set_status("Stopping wake-word listener and releasing microphone…")
            worker.stop()
            return

        worker = WakeWordWorker(threshold=0.60, command_seconds=7, parent=self)
        worker.state_changed.connect(self._on_wake_state)
        worker.transcript_ready.connect(self._on_wake_transcript)
        worker.failed.connect(self._on_wake_failed)
        worker.finished.connect(self._on_wake_finished)
        self._wake_worker = worker
        self.wake_button.setText("Disable Hey JARVIS")
        self.wake_button.setEnabled(True)
        self._set_status("Starting local wake-word listener…")
        worker.start()

    def _on_wake_state(self, message: str):
        self._set_status(message)

    def _on_wake_transcript(self, transcript: str):
        if not transcript.strip():
            return
        self.chat_input.setPlainText(transcript.strip())
        self.send_message()

    def _on_wake_failed(self, error: str):
        self._set_status("Wake-word listener stopped")
        QMessageBox.warning(self, "Wake-word listener", error)

    def _on_wake_finished(self):
        self._wake_worker = None
        self.wake_button.setText("Enable Hey JARVIS")
        self.wake_button.setEnabled(True)
        self._set_status("Wake-word listener stopped")

    def test_voice(self):
        """Play a short local TTS sample, independently of the AI provider."""
        if self._chat_busy or self.test_voice_button.isEnabled() is False:
            return
        self.test_voice_button.setEnabled(False)
        self._set_status("JARVIS voice test • speaking locally")
        self._start_worker(
            LocalVoiceManager.speak,
            ("Hello. I am JARVIS. Your local voice system is ready.",),
            self._on_test_voice_done,
            self._on_test_voice_error,
        )

    def _on_test_voice_done(self, _result: Any):
        self.test_voice_button.setEnabled(True)
        self._set_status("Voice test completed")

    def _on_test_voice_error(self, error: str):
        self.test_voice_button.setEnabled(True)
        self._set_status("Voice test unavailable")
        QMessageBox.warning(self, "JARVIS voice test", str(error))

    def listen_for_message(self):
        if self._chat_busy:
            return
        self.listen_button.setEnabled(False)
        self.global_status.setText("LISTENING LOCALLY")
        self._start_worker(
            LocalVoiceManager().listen_once,
            (),
            self._on_voice_transcript,
            self._on_voice_error,
        )

    def _on_voice_transcript(self, transcript: Any):
        self.listen_button.setEnabled(True)
        self.global_status.setText("SYSTEM READY")
        if transcript:
            self.chat_input.setPlainText(str(transcript))
            self.chat_input.setFocus()
        else:
            self._set_status("No clear speech detected. Try again.")

    def _on_voice_error(self, error: str):
        self.listen_button.setEnabled(True)
        self.global_status.setText("SYSTEM READY")
        QMessageBox.information(
            self,
            "Local voice input",
            error,
        )

    # ------------------------------------------------------------------
    # Task center
    # ------------------------------------------------------------------

    def _build_tasks(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 5, 0, 0)
        layout.setSpacing(12)

        intro = QLabel(
            "Turn a goal into an execution plan, inspect each step, and approve sensitive actions."
        )
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        create_panel, create_layout = _panel(
            "Create a task",
            "Describe the outcome. JARVIS will propose a bounded plan before anything runs.",
        )
        create_row = QHBoxLayout()
        self.task_goal = QLineEdit()
        self.task_goal.setPlaceholderText(
            "Example: Create a project brief in the generated folder…"
        )
        self.plan_button = QPushButton("Generate plan")
        self.plan_button.setObjectName("Primary")
        create_row.addWidget(self.task_goal, 1)
        create_row.addWidget(self.plan_button)
        create_layout.addLayout(create_row)
        layout.addWidget(create_panel)

        body = QHBoxLayout()
        list_panel, list_layout = _panel("Your tasks")
        self.task_list = QListWidget()
        self.task_list.currentItemChanged.connect(self._show_selected_task)
        list_layout.addWidget(self.task_list)
        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.refresh_tasks)
        list_layout.addWidget(refresh_button)

        detail_panel, detail_layout = _panel("Task details")
        self.task_detail = QTextEdit()
        self.task_detail.setReadOnly(True)
        self.task_detail.setMinimumHeight(280)
        detail_layout.addWidget(self.task_detail, 1)
        action_row = QHBoxLayout()
        self.run_task_button = QPushButton("Run task")
        self.run_task_button.setObjectName("Primary")
        self.approve_task_button = QPushButton("Approve pending step")
        self.cancel_task_button = QPushButton("Cancel")
        action_row.addWidget(self.run_task_button)
        action_row.addWidget(self.approve_task_button)
        action_row.addWidget(self.cancel_task_button)
        detail_layout.addLayout(action_row)

        body.addWidget(list_panel, 1)
        body.addWidget(detail_panel, 2)
        layout.addLayout(body, 1)

        self.plan_button.clicked.connect(self.create_task_plan)
        self.task_goal.returnPressed.connect(self.create_task_plan)
        self.run_task_button.clicked.connect(self.run_selected_task)
        self.approve_task_button.clicked.connect(self.approve_selected_task)
        self.cancel_task_button.clicked.connect(self.cancel_selected_task)
        self._add_page(page)

    def create_task_plan(self):
        goal = self.task_goal.text().strip()
        if not goal or self._task_busy:
            return
        self._task_busy = True
        self.plan_button.setEnabled(False)
        self.global_status.setText("PLANNING TASK")
        self._start_worker(
            self.brain.plan_task,
            (goal,),
            self._on_task_planned,
            self._on_task_error,
        )

    def _on_task_planned(self, task: Any):
        self._task_busy = False
        self.plan_button.setEnabled(True)
        self.task_goal.clear()
        self.refresh_tasks()
        task_id = task.get("task_id") if isinstance(task, dict) else None
        self._select_task(task_id)
        self.global_status.setText("TASK PLAN SAVED")

    def _on_task_error(self, error: str):
        self._task_busy = False
        self.plan_button.setEnabled(True)
        self.global_status.setText("SYSTEM READY")
        QMessageBox.warning(self, "Task planning failed", error)

    def refresh_tasks(self):
        selected_id = self._selected_task_id()
        self.task_list.clear()
        self.dashboard_tasks.clear()
        try:
            tasks = self.brain.tasks.list_recent(limit=30)
        except Exception as error:
            self.task_detail.setPlainText(f"Task storage unavailable: {error}")
            return
        for task in tasks:
            item = QListWidgetItem(
                f"{task['title']}  •  {task['status'].replace('_', ' ').upper()}"
            )
            item.setData(Qt.UserRole, task["task_id"])
            self.task_list.addItem(item)
            dash_item = QListWidgetItem(
                f"{task['title']} — {task['status'].replace('_', ' ')}"
            )
            self.dashboard_tasks.addItem(dash_item)
        self._select_task(selected_id)
        if not tasks:
            self.task_detail.setPlainText("No tasks yet. Describe a goal above to create your first task.")

    def _selected_task_id(self):
        item = self.task_list.currentItem() if hasattr(self, "task_list") else None
        return item.data(Qt.UserRole) if item else None

    def _select_task(self, task_id: str | None):
        if not task_id:
            return
        for index in range(self.task_list.count()):
            item = self.task_list.item(index)
            if item.data(Qt.UserRole) == task_id:
                self.task_list.setCurrentItem(item)
                return

    def _show_selected_task(self, current, previous=None):
        if current is None:
            return
        task_id = current.data(Qt.UserRole)
        task = self.brain.tasks.get(task_id)
        if task is None:
            return
        lines = [
            task["title"],
            f"Task ID: {task['task_id']}",
            f"Status: {task['status'].upper()}",
            f"Goal: {task['goal']}",
            "",
            "EXECUTION PLAN",
        ]
        for step in task["steps"]:
            policy = self.brain.tools.get_tool_policy(step["tool_name"])
            lines.append(
                f"{step['position']}. {step['title']} — {step['status'].upper()}"
            )
            lines.append(f"   Tool: {step['tool_name']} | Permission: {policy}")
            if step.get("depends_on"):
                lines.append(f"   Depends on: {', '.join(step['depends_on'])}")
            if step.get("rationale"):
                lines.append(f"   Why: {step['rationale']}")
            if step.get("verification"):
                check = step["verification"]
                lines.append(
                    f"   Verification: {check.get('level', 'unknown')} — "
                    f"{check.get('message', '')}"
                )
            if step.get("error"):
                lines.append(f"   Error: {step['error']}")
            if step.get("result") is not None:
                lines.append(f"   Result: {step['result']}")
            lines.append("")
        if task.get("error"):
            lines.extend(["TASK ERROR", task["error"]])
        if task.get("events"):
            lines.extend(["EXECUTION HISTORY", ""])
            for event in task["events"][-25:]:
                lines.append(
                    f"{event['created_at']}  {event['event_type']}: {event['message']}"
                )
        self.task_detail.setPlainText("\n".join(lines))

    def run_selected_task(self):
        task_id = self._selected_task_id()
        if not task_id or self._task_busy:
            return
        self._task_busy = True
        self.run_task_button.setEnabled(False)
        self.global_status.setText("EXECUTING TASK")
        self._start_worker(
            self.brain.tasks.run,
            (task_id,),
            self._on_task_run,
            self._on_task_run_error,
        )

    def _on_task_run(self, outcome: Any):
        self._task_busy = False
        self.run_task_button.setEnabled(True)
        self.global_status.setText("TASK UPDATED")
        self.refresh_tasks()
        QMessageBox.information(
            self,
            "Task execution",
            str(outcome.get("message", "Task state updated.")),
        )

    def _on_task_run_error(self, error: str):
        self._task_busy = False
        self.run_task_button.setEnabled(True)
        self.global_status.setText("SYSTEM READY")
        QMessageBox.warning(self, "Task execution failed", error)

    def approve_selected_task(self):
        task_id = self._selected_task_id()
        if not task_id:
            return
        approved, message = self.brain.tasks.approve_next_step(task_id)
        self._set_status(message)
        self.refresh_tasks()
        self._select_task(task_id)

    def cancel_selected_task(self):
        task_id = self._selected_task_id()
        if not task_id:
            return
        if self.brain.tasks.cancel(task_id):
            self._set_status("Task cancelled.")
        else:
            self._set_status("This task cannot be cancelled in its current state.")
        self.refresh_tasks()
        self._select_task(task_id)

    # ------------------------------------------------------------------
    # Knowledge memory
    # ------------------------------------------------------------------

    def _build_memory(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 5, 0, 0)
        layout.setSpacing(12)

        intro = QLabel(
            "Search, inspect, and add durable local knowledge used by the JARVIS brain."
        )
        intro.setObjectName("Muted")
        layout.addWidget(intro)

        search_panel, search_layout = _panel("Search knowledge")
        search_row = QHBoxLayout()
        self.memory_query = QLineEdit()
        self.memory_query.setPlaceholderText("Search saved knowledge…")
        search_button = QPushButton("Search")
        search_button.setObjectName("Primary")
        search_row.addWidget(self.memory_query, 1)
        search_row.addWidget(search_button)
        search_layout.addLayout(search_row)
        layout.addWidget(search_panel)

        add_panel, add_layout = _panel("Add a memory")
        add_row = QHBoxLayout()
        self.memory_input = QLineEdit()
        self.memory_input.setPlaceholderText("Save a project fact, preference, or useful note…")
        save_button = QPushButton("Save memory")
        add_row.addWidget(self.memory_input, 1)
        add_row.addWidget(save_button)
        add_layout.addLayout(add_row)
        layout.addWidget(add_panel)

        results_panel, results_layout = _panel("Stored knowledge")
        self.memory_results = QTextEdit()
        self.memory_results.setReadOnly(True)
        results_layout.addWidget(self.memory_results, 1)
        layout.addWidget(results_panel, 1)

        search_button.clicked.connect(self.search_memory)
        self.memory_query.returnPressed.connect(self.search_memory)
        save_button.clicked.connect(self.add_memory)
        self.memory_input.returnPressed.connect(self.add_memory)
        self._add_page(page)

    def refresh_memory(self):
        if not hasattr(self, "memory_results"):
            return
        try:
            items = self.brain.knowledge.list_recent(limit=40)
            self._render_memories(items, "Recent local knowledge")
        except Exception as error:
            self.memory_results.setPlainText(f"Memory store unavailable: {error}")

    def search_memory(self):
        query = self.memory_query.text().strip()
        if not query:
            self.refresh_memory()
            return
        try:
            items = self.brain.knowledge.search(query, limit=30)
            self._render_memories(items, f"Search results for: {query}")
        except Exception as error:
            self.memory_results.setPlainText(f"Memory search failed: {error}")

    def add_memory(self):
        content = self.memory_input.text().strip()
        if not content:
            return
        try:
            memory_id = self.brain.knowledge.add_memory(
                content,
                category="general",
                source="user",
                importance=3,
            )
            self.memory_input.clear()
            self._set_status(f"Saved local memory #{memory_id}.")
            self.refresh_memory()
        except Exception as error:
            QMessageBox.warning(self, "Memory save failed", str(error))

    def _render_memories(self, items: list[dict[str, Any]], heading: str):
        lines = [heading, "=" * min(60, len(heading)), ""]
        if not items:
            lines.append("No matching memories found.")
        for item in items:
            lines.append(
                f"#{item['id']}  [{item.get('category', 'general')}]  "
                f"Importance {item.get('importance', 3)}"
            )
            if item.get("tags"):
                lines.append(f"Tags: {item['tags']}")
            lines.append(item.get("content", ""))
            lines.append("")
        self.memory_results.setPlainText("\n".join(lines))

    # ------------------------------------------------------------------
    # System settings / information
    # ------------------------------------------------------------------

    def _build_settings(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 5, 0, 0)
        layout.setSpacing(14)

        runtime, runtime_layout = _panel(
            "Runtime configuration",
            "Values are read from your local .env configuration.",
        )
        self.settings_provider = QLabel("--")
        self.settings_model = QLabel("--")
        self.settings_cloud = QLabel("--")
        self.settings_database = QLabel(str(self.brain.settings.database_path))
        for label in [self.settings_provider, self.settings_model, self.settings_cloud, self.settings_database]:
            label.setWordWrap(True)
            runtime_layout.addWidget(label)
        layout.addWidget(runtime)

        voice, voice_layout = _panel(
            "Local voice",
            "Voice recognition and speech output are optional adapters. Speech recognition uses a local Whisper model, not a cloud transcription API.",
        )
        voice_dependencies = QLabel(
            "Install optional voice components with: pip install -r requirements-voice.txt\n"
            "The first local Whisper model use may need a one-time model download. Once cached, transcription can run locally."
        )
        voice_dependencies.setWordWrap(True)
        voice_layout.addWidget(voice_dependencies)
        layout.addWidget(voice)

        privacy, privacy_layout = _panel(
            "Privacy and permissions",
            "JARVIS defaults to local Ollama inference. Cloud fallback remains opt-in. Sensitive task tools are gated by application permissions and explicit approval.",
        )
        privacy_layout.addWidget(QLabel(
            "Task plans, chat history, and saved knowledge are stored in your local SQLite database. Review your .env file before enabling cloud inference."
        ))
        layout.addWidget(privacy)
        layout.addStretch(1)
        self._add_page(page)

        try:
            status = self.brain.providers.status()
            self.settings_provider.setText(f"Provider: {status.get('configured', '--')}")
            self.settings_model.setText(f"Local model: {status.get('local_model', '--')}")
            self.settings_cloud.setText(
                f"Cloud fallback: {'Enabled' if status.get('cloud_fallback_enabled') else 'Disabled'}"
            )
        except Exception as error:
            self.settings_provider.setText(f"Provider status: {error}")

    # ------------------------------------------------------------------
    # Worker lifecycle and utilities
    # ------------------------------------------------------------------

    def _start_worker(self, function, args, on_success, on_error):
        worker = FunctionWorker(function, *args)
        self._workers.add(worker)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_error)
        worker.finished.connect(lambda current=worker: self._workers.discard(current))
        worker.start()
        return worker

    def _set_status(self, message: str):
        self.global_status.setText(str(message)[:100])

    def closeEvent(self, event):
        wake_worker = self._wake_worker
        if wake_worker is not None and wake_worker.isRunning():
            wake_worker.stop()
            if not wake_worker.wait(15000):
                QMessageBox.warning(
                    self,
                    "JARVIS microphone is active",
                    "The wake-word listener is still closing. Stop it from the Assistant page before exiting.",
                )
                event.ignore()
                return

        running = [worker for worker in self._workers if worker.isRunning()]
        if running:
            QMessageBox.information(
                self,
                "JARVIS is working",
                "A background operation is still running. Let it finish before closing JARVIS.",
            )
            event.ignore()
            return
        event.accept()
