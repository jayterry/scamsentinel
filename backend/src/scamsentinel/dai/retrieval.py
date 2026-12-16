import hashlib
import json
import math
from pathlib import Path
from langchain_ollama import OllamaEmbeddings


def cosine(a, b):
    if len(a) != len(b) or not a or any(not math.isfinite(x) for x in a + b):
        raise ValueError('向量維度或數值無效')
    denominator = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    if not denominator:
        raise ValueError('零向量不可比對')
    return max(-1.0, min(1.0, sum(x*y for x, y in zip(a, b)) / denominator))


class CaseSearch:
    def __init__(self, store, url='http://localhost:11434', model='nomic-embed-text:latest', embedding=None):
        self.store = store
        self.model = model
        self.namespace = url + '|' + model
        self.embedding = embedding or OllamaEmbeddings(base_url=url, model=model, client_kwargs={'timeout':120})
        self.cases = json.loads(Path(__file__).with_name('cases.json').read_text(encoding='utf-8'))
        self.digest = hashlib.sha256(json.dumps(self.cases, sort_keys=True).encode()).hexdigest()

    def search(self, text):
        key = self.namespace + '|' + self.digest
        with self.store.connect() as db:
            row = db.execute('SELECT body FROM embedding_cache WHERE id=?', (key,)).fetchone()
        if row:
            vectors = json.loads(row[0])
        else:
            vectors = self.embedding.embed_documents(['search_document: ' + c['text'] for c in self.cases])
            if len(vectors) != len(self.cases):
                raise ValueError('案例向量數量不符')
            with self.store.connect() as db:
                db.execute('INSERT OR REPLACE INTO embedding_cache VALUES(?,?)', (key, json.dumps(vectors)))
        query = self.embedding.embed_query('search_query: ' + text)
        matches = [dict(case, similarity=cosine(query, vector)) for case, vector in zip(self.cases, vectors)]
        return sorted(matches, key=lambda c: c['similarity'], reverse=True)[:3]
