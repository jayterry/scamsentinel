"""Operator console; real Android notifications, real agent responses."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
import xml.etree.ElementTree as ET

from PySide6.QtCore import QThread
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel, QMainWindow,
    QPushButton, QTextEdit, QVBoxLayout, QWidget)

BASE = 'http://127.0.0.1:8787'
ADB = Path(os.environ.get('ANDROID_HOME', str(Path.home() / 'AppData/Local/Android/Sdk'))) / 'platform-tools/adb.exe'


def api(path, data=None):
    body = None if data is None else json.dumps(data).encode()
    request = Request(BASE + path, data=body, headers={'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=20) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(json.loads(error.read()).get('detail', str(error))) from error


def adb(*args):
    result = subprocess.run([str(ADB), *args], capture_output=True, text=True, encoding='utf-8',
                            errors='replace', timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or 'Error:' in result.stdout:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def check_phone():
    devices = [line for line in adb('devices').splitlines()[1:] if line.endswith('\tdevice')]
    if len(devices) != 1:
        raise RuntimeError('請連接且授權一支手機（USB 或無線 ADB），避免選錯裝置。')
    for package in ('com.example.smsagent', 'com.scamsentinel.demonotifier'):
        if not adb('shell', 'pm', 'path', package).startswith('package:'):
            raise RuntimeError('請先安裝新版 ScamSentinel 與 Demo 通知產生器。')
    adb('reverse', 'tcp:8787', 'tcp:8787')


def open_session(sid):
    token = uuid4().hex
    adb('shell', 'am', 'start', '-W', '-f', '0x10008000', '-n', 'com.example.smsagent/.DemoSessionActivity',
        '--es', 'session_id', sid, '--es', 'request_token', token)
    for _ in range(50):
        try:
            raw = adb('shell', 'run-as', 'com.example.smsagent', 'cat', 'shared_prefs/demo_control.xml')
        except RuntimeError:
            time.sleep(.2)
            continue
        try:
            state = {e.attrib['name']: e.text for e in ET.fromstring(raw)}
            if state.get('request_token') == token:
                if state.get('error'):
                    raise RuntimeError(state['error'])
                if state.get('session_id') == sid:
                    return
        except ET.ParseError:
            pass
        time.sleep(.2)
    raise RuntimeError('手機尚未確認切換完成，請解鎖並查看手機。可按「開啟所選紀錄」重試。')


def notify(run):
    payload = base64.b64encode(json.dumps({'title': '包裹配送' if run['scenario'].startswith('parcel') else '銀行交易通知',
                                         'message': run['message']}, ensure_ascii=False).encode()).decode()
    adb('shell', 'am', 'start', '-W', '-f', '0x10008000', '-n', 'com.scamsentinel.demonotifier/.MainActivity', '--es', 'payload', payload)


class Worker(QThread):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.value = None
        self.error = ''
    def run(self):
        try:
            self.value = self.action()
        except Exception as error:
            self.error = str(error)


class Console(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('ScamSentinel Demo 控制台')
        self.resize(900, 800)
        self.current = None
        self.worker = None
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.addWidget(QLabel('四組固定案例｜分數由系統現場評估；通知來源為 Demo 通知產生器'))
        self.scenarios = QComboBox()
        layout.addWidget(self.scenarios)
        self.preview = QTextEdit(readOnly=True)
        self.preview.setMaximumHeight(210)
        layout.addWidget(self.preview)
        self.buttons = []
        row = QHBoxLayout()
        layout.addLayout(row)
        self.button(row, '套用人設＋新對話＋發通知', self.start)
        self.button(row, '重送目前案例通知', self.resend)
        self.button(row, '送出預設補充', self.answer)
        layout.addWidget(QLabel('已建立的展示紀錄（切換查看不會改寫既有評估）'))
        self.runs = QComboBox()
        self.active = QLabel('尚未選取展示紀錄')
        self.active.setWordWrap(True)
        self.runs.currentIndexChanged.connect(self.select_run)
        layout.addWidget(self.runs)
        layout.addWidget(self.active)
        row2 = QHBoxLayout()
        layout.addLayout(row2)
        self.button(row2, '開啟所選紀錄', self.open_saved)
        self.button(row2, '更新結果與紀錄', self.refresh)
        self.button(row2, '結束展示／還原原本人設', self.restore)
        self.result = QTextEdit(readOnly=True)
        layout.addWidget(self.result)
        self.status = QLabel('請先啟動手機後端，解鎖手機，並允許通知存取權限。')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.scenarios.currentIndexChanged.connect(self.show_preview)
        self.work(lambda: api('/v1/demo/scenarios'), self.loaded)

    def button(self, row, title, action):
        b = QPushButton(title)
        b.clicked.connect(action)
        row.addWidget(b)
        self.buttons.append(b)

    def work(self, action, finished):
        if self.worker and self.worker.isRunning():
            return
        for b in self.buttons:
            b.setEnabled(False)
        self.status.setText('處理中…')
        self.worker = Worker(action)
        worker = self.worker
        def completed():
            for b in self.buttons:
                b.setEnabled(True)
            if worker.error:
                self.status.setText('未完成：' + worker.error)
            else:
                finished(worker.value)
        worker.finished.connect(completed)
        worker.start()

    def loaded(self, rows):
        for row in rows:
            self.scenarios.addItem(row['title'], row)
        self.status.setText('已連線。先選案例，再按「套用人設＋新對話＋發通知」。')

    def show_preview(self):
        s = self.scenarios.currentData()
        if s:
            self.preview.setPlainText('人設：小林，25–39 歲，上班族，常用 SMS／LINE，無投資經驗。\n\n'
                + s['message'] + '\n\n本次補充（不寫入長期人設）：' + s['supplement'])

    def select_run(self):
        self.current = self.runs.currentData()
        self.active.setText(('目前操作：' + self.current['title'] + '\n將送出的補充：' + self.current['supplement'])
                            if self.current else '尚未選取展示紀錄')

    def start(self):
        scenario = self.scenarios.currentData()
        if not scenario:
            self.work(lambda: api('/v1/demo/scenarios'), self.loaded)
            return
        def action():
            check_phone()
            return api('/v1/demo/scenarios/' + scenario['id'] + '/start', {})
        def prepared(run):
            self.current = run
            self.runs.insertItem(0, run['title'] + '｜' + run['session_id'][:8], run)
            self.runs.setCurrentIndex(0)
            self.status.setText('人設與新對話已保存。請按「重送目前案例通知」開啟手機並發送通知。')
            self.resend()
        self.work(action, prepared)

    def resend(self):
        if not self.current:
            self.status.setText('請先套用案例，或選取既有展示紀錄。')
            return
        run = self.current.copy()
        def action():
            check_phone()
            if api('/v1/profile') != run['profile']:
                raise RuntimeError('目前人設與此紀錄不同，請重新套用案例建立新對話。')
            open_session(run['session_id'])
            notify(run)
        self.work(action,
                  lambda _: self.status.setText('已請求手機發送通知。首次使用請允許通知權限；回 ScamSentinel 選「通知」後手動送審。'))

    def open_saved(self):
        run = self.runs.currentData()
        if run:
            self.current = run
            self.work(lambda: (check_phone(), open_session(run['session_id'])),
                      lambda _: self.status.setText('手機已開啟所選歷史對話。'))

    def answer(self):
        if not self.current:
            self.status.setText('請先選取展示紀錄。')
            return
        run = self.current.copy()
        def action():
            detail = api('/v1/sessions/' + run['session_id'])
            waiting = [a for a in detail['assessments'] if a['status'] == 'needs_input']
            if len(waiting) != 1:
                raise RuntimeError('此對話沒有唯一一筆等待補充的評估。若模型未追問，不會強制改分；可在手機對話補充說明。')
            return api('/v1/sessions/' + run['session_id'] + '/jobs', dict(request_id=uuid4().hex,
                kind='answer', text=run['supplement'], assessment_id=waiting[0]['id']))
        self.work(action, lambda _: self.status.setText('已送出本次情境補充，請等待評估完成後更新結果。'))

    def refresh(self):
        def action():
            runs = api('/v1/demo/runs')
            latest = {}
            for run in runs:
                if run['scenario'] not in latest:
                    latest[run['scenario']] = (run, api('/v1/sessions/' + run['session_id']))
            return runs, latest
        def finished(data):
            runs, latest = data
            self.runs.clear()
            for run in runs:
                self.runs.addItem(run['title'] + '｜' + run['session_id'][:8], run)
            texts = []
            for run, detail in latest.values():
                a = next(iter(detail['assessments']), None)
                text = run['title'] + '\n'
                if not a:
                    text += '尚未送審'
                else:
                    text += f"狀態：{a['status']}｜風險：{a.get('risk') or '尚未確定'}\n"
                    for field, label in [('threat', '訊息威脅'), ('context', '個人情境')]:
                        axis = a.get(field) or {}
                        text += f"{label}：{axis.get('score', '—')}／10　{axis.get('reason', '')}\n"
                    if a.get('question'):
                        text += '待補充：' + a['question']['text'] + '\n'
                    text += '已送補充：' + (a.get('supplement') or '尚未提供')
                texts.append(text)
            self.result.setPlainText('\n\n'.join(texts) or '目前沒有展示紀錄。')
            self.status.setText('已更新各案例最近一次結果。兩組銀行訊息相同，不保證分數必定不同。')
        self.work(action, finished)

    def restore(self):
        def action():
            check_phone()
            api('/v1/demo/restore-profile', {})
            sid = api('/v1/sessions', {})['id']
            open_session(sid)
        self.work(action, lambda _: self.status.setText('已還原展示前的人設並開啟新對話；展示紀錄仍保留。'))

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.status.setText('目前操作尚未結束，請稍候再關閉。')
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    window = Console()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
