"""Render the real live-test assessment in the desktop UI (offscreen, no fake scores)."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile
from pathlib import Path
from PySide6.QtWidgets import QApplication
from scamsentinel.desktop import Window, STYLE
from scamsentinel.storage import Store
from scamsentinel.models import Session
from scamsentinel.dai.models import Assessment


def main():
    report = Assessment.model_validate_json(Path('docs/dai-live-result.json').read_text(encoding='utf-8'))
    assert report.status == 'completed'
    qt = QApplication([])
    qt.setStyleSheet(STYLE)
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder) / 'scamsentinel.sqlite')
        session = Session(id=report.session_id)
        with store.connect() as db:
            db.execute("INSERT INTO sessions VALUES(?,?,?,datetime('now'))", (session.id,0,session.model_dump_json()))
            db.execute('INSERT INTO assessments VALUES(?,?,?,?)', (report.id, report.session_id, report.revision, report.model_dump_json()))
        window = Window(folder)
        window.review_text.setPlainText(report.text)
        window.source.setCurrentIndex(window.source.findData(report.source_package))
        window.tabs.setCurrentIndex(window.tabs.count()-1)
        window.chat.setPlainText('以下為真實本機模型測試的送審紀錄（使用模擬案例庫）：\n\n' + '\n'.join(report.trace))
        window.status.setText('真實測試報告重現；這是流程驗證，非真實詐騙偵測準確率驗證。')
        window.show()
        qt.processEvents()
        assert window.grab().save('docs/dai-desktop-demo.png')
        window.close()


if __name__ == '__main__':
    main()
