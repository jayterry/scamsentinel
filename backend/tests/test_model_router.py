from scamsentinel.model_router import ModelRouter, load_gemini_keys
from scamsentinel.models import Entry


class FakeClient:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    def with_structured_output(self, schema, **kwargs):
        self.include_raw = kwargs['include_raw']
        return self

    def invoke(self, messages):
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_key_order_sticks_to_working_key(tmp_path):
    router = ModelRouter(keys=['first', 'second'])
    first = FakeClient(RuntimeError('429'))
    second = FakeClient(Entry(action='answer', answer='完成'))
    local = FakeClient(Entry(action='answer', answer='本機'))
    router.clients, router.local = [first, second], local
    assert router.invoke(Entry, [('human', 'test')]).answer == '完成'
    assert router.invoke(Entry, [('human', 'again')]).answer == '完成'
    assert [first.calls, second.calls, local.calls] == [1, 2, 0]
    assert router.active_key == 1


def test_all_keys_fail_then_local_without_repeated_failed_calls():
    router = ModelRouter(keys=['first', 'second'])
    first, second = FakeClient(RuntimeError('429')), FakeClient(ConnectionError('offline'))
    local = FakeClient({'parsed': Entry(action='answer', answer='本機'), 'parsing_error': None})
    router.clients, router.local = [first, second], local
    assert router.invoke(Entry, [('human', 'test')], include_raw=True)['parsed'].answer == '本機'
    assert router.last_provider == 'ollama'
    router.invoke(Entry, [('human', 'again')], include_raw=True)
    assert [first.calls, second.calls, local.calls] == [1, 1, 2]


def test_invalid_gemini_structured_result_uses_next_key():
    router = ModelRouter(keys=['first', 'second'])
    router.clients = [FakeClient({'parsed': None, 'parsing_error': ValueError('bad json')}),
                      FakeClient({'parsed': Entry(action='answer', answer='有效'), 'parsing_error': None})]
    router.local = FakeClient(RuntimeError('should not call local'))
    assert router.invoke(Entry, [('human', 'test')], include_raw=True)['parsed'].answer == '有效'


def test_keys_file_skips_comments_blank_lines_and_duplicates(tmp_path):
    file = tmp_path / 'gemini_keys.txt'
    file.write_text('# demo\nkey-one\n\nkey-two\nkey-one\n', encoding='utf-8')
    assert load_gemini_keys(file) == ['key-one', 'key-two']
    assert load_gemini_keys(tmp_path / 'missing.txt') == []
