import os
import time
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from scamsentinel import demo_control as control
from scamsentinel.demo_scenarios import PROFILE, SCENARIOS


def test_console_prepares_and_notifies_without_auto_review(monkeypatch):
    app = QApplication.instance() or QApplication([])
    calls, notifications = [], []
    scenario = dict(id='bank_expected', profile=PROFILE, **SCENARIOS['bank_expected'])
    run = dict(session_id='a' * 32, scenario='bank_expected', profile=PROFILE, **SCENARIOS['bank_expected'])
    def fake_api(path, data=None):
        calls.append(path)
        if path == '/v1/demo/scenarios': return [scenario]
        if path.endswith('/start'): return run
        if path == '/v1/profile': return PROFILE
        raise AssertionError(path)
    monkeypatch.setattr(control, 'api', fake_api)
    monkeypatch.setattr(control, 'check_phone', lambda: None)
    monkeypatch.setattr(control, 'open_session', lambda sid: None)
    monkeypatch.setattr(control, 'notify', lambda row: notifications.append(row))
    window = control.Console()
    def until(predicate):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            app.processEvents()
            if predicate(): return
            time.sleep(.01)
        raise AssertionError(window.status.text())
    try:
        until(lambda: window.scenarios.count() == 1 and not window.worker.isRunning())
        window.start()
        until(lambda: len(notifications) == 1 and not window.worker.isRunning())
        assert window.current['session_id'] == run['session_id']
        assert notifications[0]['message'] == scenario['message']
        assert not any('/jobs' in path for path in calls)
    finally:
        window.worker.wait(5000)
        window.close()
