import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from scamsentinel.desktop import Window


def test_desktop_profile_and_session_restart(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(tmp_path)
    sid = window.sessions.currentData()
    window.profile_fields["primary_apps"].setText("LINE,SMS")
    window.save_profile()
    window.close()
    other = Window(tmp_path)
    assert other.sessions.currentData() == sid
    assert other.profile_fields["primary_apps"].text() == "LINE,SMS"
    other.new_session()
    assert other.sessions.count() == 2
    assert other.reports.count() == 0
    assert not other.resume_button.isVisible()
    other.close()
    app.processEvents()
