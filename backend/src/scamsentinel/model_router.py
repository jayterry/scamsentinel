"""Structured model calls: Gemini keys in order, then the local Ollama model."""

import logging
import os
import time
from pathlib import Path

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama


log = logging.getLogger(__name__)
DEFAULT_KEYS_FILE = Path(__file__).resolve().parents[2] / "data" / "gemini_keys.txt"


def load_gemini_keys(path=None):
    """One key per line; the default file lives in the ignored data directory."""
    file = Path(path or os.getenv("SCAMSENTINEL_GEMINI_KEYS_FILE", DEFAULT_KEYS_FILE))
    if not file.exists():
        return []
    return list(dict.fromkeys(line.strip() for line in file.read_text(encoding="utf-8").splitlines()
                              if line.strip() and not line.lstrip().startswith("#")))


class ModelRouter:
    def __init__(self, ollama_url="http://localhost:11434", ollama_model="qwen2.5:7b",
                 gemini_model=None, keys=None):
        self.ollama_url = ollama_url
        self.ollama_model = ollama_model
        self.gemini_model = gemini_model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
        self.keys = list(keys if keys is not None else load_gemini_keys())
        self.local = ChatOllama(base_url=ollama_url, model=ollama_model, temperature=0,
                                num_ctx=16384, client_kwargs={"timeout": 120})
        self.clients = [ChatGoogleGenerativeAI(model=self.gemini_model, api_key=key,
                        temperature=0, timeout=25, max_retries=0) for key in self.keys]
        self.active_key = 0
        self.failed_until = {}
        self.last_provider = "ollama"

    @property
    def name(self):
        return (self.gemini_model + " → " + self.ollama_model) if self.keys else self.ollama_model

    def invoke(self, schema, messages, *, include_raw=False):
        count = len(self.clients)
        for offset in range(count):
            index = (self.active_key + offset) % count
            if time.monotonic() < self.failed_until.get(index, 0):
                continue
            try:
                result = self.clients[index].with_structured_output(
                    schema, method="json_schema", include_raw=include_raw).invoke(messages)
                if result is None or (include_raw and
                                      (result.get("parsing_error") or result.get("parsed") is None)):
                    raise ValueError("Gemini 沒有回傳有效的結構化內容")
                if self.last_provider != "gemini" or self.active_key != index:
                    log.info("Gemini key #%d selected", index + 1)
                self.active_key = index
                self.last_provider = "gemini"
                return result
            except Exception as error:
                # Never print provider exceptions: some SDKs include request details.
                self.failed_until[index] = time.monotonic() + 60
                log.warning("Gemini key #%d unavailable (%s); trying the next provider",
                            index + 1, type(error).__name__)
        self.last_provider = "ollama"
        if count:
            log.warning("All Gemini keys unavailable; using local Ollama")
        return self.local.with_structured_output(
            schema, method="json_schema", include_raw=include_raw).invoke(messages)
