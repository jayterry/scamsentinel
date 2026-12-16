"""Deterministic backend for Android instrumentation ONLY; never imports production data."""
from pathlib import Path
import uvicorn
from scamsentinel.app import App
from scamsentinel.storage import Store
from scamsentinel.dai.agent import DaiAgent
from scamsentinel.dai.retrieval import CaseSearch
from scamsentinel.mobile_api import create_api


class FixtureModel:
    name = 'ui-test-fixture'
    def generate(self, role, schema, data, **kwargs):
        if role == 'react':
            allowed = data['allowed_actions']
            return schema.model_validate({'action': 'request_input' if 'request_input' in allowed else allowed[0], 'reason': 'UI fixture'})
        if role == 'threat':
            return schema.model_validate(dict(requested_actions=['credential_submission'], status='completed', score=8,
                reason='測試資料：要求驗證碼', evidence_ids=['s1'], case_ids=['sim-001']))
        if role == 'context':
            # Actual skill passes confirmed answers inside facts.
            if 'supplement' in data.get('facts', {}):
                return schema.model_validate(dict(status='completed', score=2, reason='測試資料：已確認背景', evidence=['supplement']))
            return schema.model_validate(dict(status='insufficient_context', score=None, reason='測試資料：尚缺背景',
                question={'text':'這是你主動要求的驗證嗎？', 'options':['是，我主動要求','不是，我沒有要求']}))
        return schema.model_validate(dict(action='answer', answer='這是手機介面測試回覆。'))


class Embedding:
    def embed_documents(self, texts):
        return [[1., float(i)] for i, _ in enumerate(texts)]
    def embed_query(self, text):
        return [1., 0.]


if __name__ == '__main__':
    store = Store(Path('runs/mobile-ui-test/state.sqlite'))
    model = FixtureModel()
    dai = DaiAgent(store, model, CaseSearch(store, embedding=Embedding()))
    uvicorn.run(create_api(App(store, model, dai)), host='127.0.0.1', port=8787)
