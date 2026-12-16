import json
import os
import sys
from pathlib import Path
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QFontDatabase, QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QComboBox, QTextEdit, QPlainTextEdit, QLineEdit,
    QFormLayout, QTabWidget, QSplitter, QMessageBox)
from .app import App
from .llm import CaiModel
from .storage import Store
from .dai.agent import DaiAgent, format_report
from .dai.llm import DaiModel
from .dai.retrieval import CaseSearch


class ReviewWorker(QThread):
    progress = Signal(str)
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, agent, sid, text='', package='', aid=None):
        super().__init__()
        self.agent, self.sid, self.text, self.package, self.aid = agent, sid, text, package, aid

    def run(self):
        try:
            result = self.agent.resume(self.sid, self.aid, self.text, self.progress.emit) if self.aid else self.agent.assess(self.sid, self.text, self.package, self.progress.emit)
            self.ready.emit(result)
        except Exception as error:
            self.failed.emit(str(error))


class ChatWorker(QThread):
    progress = Signal(str)
    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, app, sid, text):
        super().__init__()
        self.app, self.sid, self.text = app, sid, text

    def run(self):
        try:
            self.ready.emit(self.app.chat(self.sid, self.text, self.progress.emit))
        except Exception as error:
            self.failed.emit(str(error))


STYLE = """
QMainWindow, QWidget {background:#101827;color:#e5edf8;font-family:'Microsoft JhengHei UI';font-size:14px;}
QLineEdit,QTextEdit,QPlainTextEdit,QComboBox {background:#1b293e;border:1px solid #34445b;border-radius:6px;padding:8px;selection-background-color:#246c84;}
QPushButton {background:#237d91;border:0;border-radius:6px;padding:10px 16px;font-weight:bold;}
QPushButton:disabled {background:#34445b;color:#8896a9;}
QTabBar::tab {padding:10px;background:#1b293e;} QTabBar::tab:selected {background:#237d91;}
QLabel#title {font-size:25px;font-weight:bold;} QLabel#subtitle {color:#a6b7cd;}
"""


class Window(QMainWindow):
    def __init__(self, data_dir=None):
        super().__init__()
        # Explicitly load the system CJK font, also available to Qt's offscreen renderer.
        font_path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msjh.ttc"
        if font_path.exists():
            font_id = QFontDatabase.addApplicationFont(str(font_path))
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                QApplication.instance().setFont(QFont(families[0], 10))
        self.setWindowTitle("ScamSentinel · CAI / DAI Demo")
        self.resize(1240, 840)
        self.store = Store(Path(data_dir or os.getenv("SCAMSENTINEL_DATA", str(Path(__file__).resolve().parents[2] / "data"))) / "scamsentinel.sqlite")
        self.worker = None
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        title = QLabel("ScamSentinel  /  對話工作台")
        title.setObjectName("title")
        layout.addWidget(title)
        sub = QLabel("CAI 對話 · DAI 雙軸評估 · 共用記憶　｜　目前案例庫為模擬資料")
        sub.setObjectName("subtitle")
        layout.addWidget(sub)
        connection = QHBoxLayout()
        self.url = QLineEdit(os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
        self.model_name = QLineEdit(os.getenv("OLLAMA_MODEL", "qwen2.5:7b"))
        connection.addWidget(QLabel("Ollama 備援"))
        connection.addWidget(self.url, 2)
        connection.addWidget(QLabel("模型"))
        connection.addWidget(self.model_name, 1)
        layout.addLayout(connection)
        sessions = QHBoxLayout()
        self.sessions = QComboBox()
        self.sessions.currentIndexChanged.connect(self.select_session)
        self.new_button = QPushButton("＋ 新對話")
        self.new_button.clicked.connect(self.new_session)
        sessions.addWidget(QLabel("Session"))
        sessions.addWidget(self.sessions, 1)
        sessions.addWidget(self.new_button)
        layout.addLayout(sessions)
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        chat_layout = QVBoxLayout(left)
        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        chat_layout.addWidget(self.chat, 1)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("例如：幫我檢查一則簡訊 → 插問能力 → 補上正文；或詢問已保存的常用 APP。")
        self.input.setMaximumHeight(110)
        chat_layout.addWidget(self.input)
        self.send = QPushButton("傳送")
        self.send.clicked.connect(self.submit)
        chat_layout.addWidget(self.send)
        split.addWidget(left)
        self.tabs = QTabWidget()
        self.task_view = QPlainTextEdit()
        self.task_view.setReadOnly(True)
        self.trace = QPlainTextEdit()
        self.trace.setReadOnly(True)
        self.memory = QPlainTextEdit()
        self.memory.setReadOnly(True)
        self.tabs.addTab(self.task_view, "工作狀態")
        self.tabs.addTab(self.trace, "執行紀錄")
        self.tabs.addTab(self.memory, "記憶")
        profile_widget = QWidget()
        form = QFormLayout(profile_widget)
        self.profile_fields = {}
        labels = {"display_name":"稱呼", "primary_apps":"常用管道（逗號分隔）", "occupation":"職業", "invest_exp":"投資經驗"}
        facts = self.store.profile()["facts"]
        for key, label in labels.items():
            field = QLineEdit(facts.get(key, ""))
            field.setPlaceholderText("未提供／未知")
            self.profile_fields[key] = field
            form.addRow(label, field)
        self.save_profile_button = QPushButton("保存我確認的資料")
        self.save_profile_button.clicked.connect(self.save_profile)
        form.addRow(self.save_profile_button)
        form.addRow(QLabel("留白表示未知；資料跨 Session 共用。"))
        self.tabs.addTab(profile_widget, "個人資料")
        review_widget = QWidget()
        review_layout = QVBoxLayout(review_widget)
        review_layout.addWidget(QLabel('手動送審，不經 CAI 規劃；不改變目前 CAI 工作。'))
        self.review_text = QPlainTextEdit()
        self.review_text.setPlaceholderText('貼上待審訊息正文')
        self.review_text.setMaximumHeight(110)
        review_layout.addWidget(self.review_text)
        self.source = QComboBox()
        for label, package in [('來源未知／手動貼上',''), ('LINE','jp.naver.line.android'), ('Telegram','org.telegram.messenger'), ('SMS','com.google.android.apps.messaging'), ('Email','com.google.android.gm')]:
            self.source.addItem(label, package)
        review_layout.addWidget(QLabel('Demo 通知來源（模擬手機 packageName）'))
        review_layout.addWidget(self.source)
        self.review_button = QPushButton('送交 DAI 評估')
        self.review_button.clicked.connect(self.start_review)
        review_layout.addWidget(self.review_button)
        self.reports = QComboBox()
        self.reports.currentIndexChanged.connect(self.show_report)
        review_layout.addWidget(self.reports)
        self.report_view = QPlainTextEdit()
        self.report_view.setReadOnly(True)
        review_layout.addWidget(self.report_view, 1)
        self.question_label = QLabel('')
        self.question_label.setWordWrap(True)
        review_layout.addWidget(self.question_label)
        self.answer_options = QComboBox()
        review_layout.addWidget(self.answer_options)
        self.supplement = QLineEdit()
        self.supplement.setPlaceholderText('選擇選項，或輸入自己的回答（優先採用文字）')
        review_layout.addWidget(self.supplement)
        self.resume_button = QPushButton('提交補充並接續評估')
        self.resume_button.clicked.connect(self.resume_review)
        review_layout.addWidget(self.resume_button)
        self.tabs.addTab(review_widget, 'DAI 送審')
        split.addWidget(self.tabs)
        split.setSizes([700, 500])
        layout.addWidget(split, 1)
        self.status = QLabel("就緒。模型未連線時會明確顯示錯誤，不使用假對話。")
        layout.addWidget(self.status)
        if not self.store.list_sessions():
            self.store.create()
        self.refresh_sessions()

    def refresh_sessions(self, selected=None):
        self.sessions.blockSignals(True)
        self.sessions.clear()
        for s in self.store.list_sessions():
            label = s.messages[0].content[:22] if s.messages else "新對話"
            self.sessions.addItem(f"{label}  ·  {s.id[:8]}", s.id)
        if selected:
            self.sessions.setCurrentIndex(self.sessions.findData(selected))
        self.sessions.blockSignals(False)
        self.select_session()

    def select_session(self, *_):
        sid = self.sessions.currentData()
        if sid:
            self.render(self.store.load(sid))
            self.refresh_reports()

    def refresh_reports(self, selected=None):
        self.reports.blockSignals(True)
        self.reports.clear()
        for a in self.store.assessments(self.sessions.currentData()):
            self.reports.addItem(f'{a.text[:15]} · {a.status} · {a.id[:6]}', a.id)
        if selected:
            self.reports.setCurrentIndex(self.reports.findData(selected))
        self.reports.blockSignals(False)
        self.show_report()

    def show_report(self, *_):
        aid = self.reports.currentData()
        a = self.store.load_assessment(self.sessions.currentData(), aid) if aid else None
        self.report_view.setPlainText(format_report(a) + '\n\n評估依據與紀錄\n' + json.dumps(a.model_dump(), ensure_ascii=False, indent=2) if a else '尚無評估。案例為模擬資料，不代表評分品質已驗證。')
        self.answer_options.clear()
        self.question_label.setText(a.question.text if a and a.status == 'needs_input' and a.question else '')
        pending = bool(a and a.status == 'needs_input')
        if pending:
            self.answer_options.addItems(a.question.options)
        for widget in [self.answer_options, self.supplement, self.resume_button]:
            widget.setVisible(pending)

    def start_review(self):
        self.run_review(self.review_text.toPlainText(), self.source.currentData())

    def resume_review(self):
        self.run_review(self.supplement.text().strip() or self.answer_options.currentText(), aid=self.reports.currentData())

    def run_review(self, text, package='', aid=None):
        if not text.strip():
            self.status.setText('請填寫正文或補充回答。')
            return
        url, model = self.url.text().strip(), self.model_name.text().strip()
        agent = DaiAgent(self.store, DaiModel(url, model), CaseSearch(self.store, url))
        self.worker = ReviewWorker(agent, self.sessions.currentData(), text, package, aid)
        self.worker.progress.connect(self.trace.appendPlainText)
        self.worker.ready.connect(self.review_completed)
        self.worker.failed.connect(self.failed)
        self.worker.finished.connect(lambda: self.busy(False))
        self.busy(True)
        self.trace.clear()
        self.status.setText('DAI 評估中；首次會建立模擬案例向量快取。')
        self.worker.start()

    def review_completed(self, assessment):
        self.refresh_reports(assessment.id)
        self.supplement.clear()
        self.status.setText('評估已保存：' + assessment.status)

    def new_session(self):
        self.refresh_sessions(self.store.create().id)

    def render(self, session):
        self.chat.setPlainText("\n\n".join(("你" if m.role == "user" else "CAI") + "\n" + m.content for m in session.messages))
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())
        self.task_view.setPlainText(json.dumps(session.task.model_dump(), ensure_ascii=False, indent=2))
        self.trace.setPlainText("\n".join(session.trace))
        self.memory.setPlainText(f"Session：{session.id}\n版本：{session.revision}\n原文訊息數：{len(session.messages)}\n已摘要：{session.summarized_through}\nProfile 版本：{self.store.profile()['version']}\n\n摘要\n{session.summary or '尚未產生（每 10 則訊息更新）'}\n\n歷史工作快照：{len(session.assessment_history)}")

    def busy(self, value):
        for widget in [self.send, self.sessions, self.new_button, self.save_profile_button, self.url, self.model_name, self.review_button, self.resume_button, self.reports]:
            widget.setEnabled(not value)

    def submit(self):
        text = self.input.toPlainText().strip()
        if not text:
            return
        app = App(self.store, CaiModel(self.url.text().strip(), self.model_name.text().strip()))
        self.worker = ChatWorker(app, self.sessions.currentData(), text)
        self.worker.progress.connect(self.trace.appendPlainText)
        self.worker.ready.connect(self.completed)
        self.worker.failed.connect(self.failed)
        self.worker.finished.connect(lambda: self.busy(False))
        self.busy(True)
        self.input.clear()
        self.trace.clear()
        self.status.setText("處理中… 正在呼叫模型；可在執行紀錄查看節點進度。")
        self.worker.start()

    def completed(self, session):
        self.render(session)
        self.refresh_reports()
        self.status.setText("本輪已保存。" if not session.messages[-1].content.startswith("本輪未完成") else "本輪發生錯誤，請查看回覆；已保存記憶。")

    def failed(self, message):
        self.status.setText(message)
        self.select_session()

    def save_profile(self):
        self.store.save_profile({k: v.text() for k, v in self.profile_fields.items()})
        self.status.setText("已保存 Profile；後續回合會使用新資料。")
        self.select_session()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "正在處理", "請等本輪完成或連線逾時後再關閉，以保留執行結果。")
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
