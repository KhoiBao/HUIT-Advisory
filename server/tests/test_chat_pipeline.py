"""Offline regressions: no model download, cloud calls or production writes."""
import ast
import contextlib
import importlib
import json
import logging
from pathlib import Path
import re
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import Mock, patch

# Embedding inference is a boundary in these tests, not a network dependency.
vector = types.ModuleType('services.vector_service')
vector.MODEL_NAME = 'test-model'
vector.EMBEDDING_DIMENSION = 4
vector.convert_to_vector = Mock(return_value=types.SimpleNamespace(tolist=lambda: [1., 0., 0., 0.]))
vector.convert_to_vectors_batch = lambda texts, **kw: [[1., 0., 0., 0.] for _ in texts]
vector.split_embedding_text = lambda text, prefix='', max_chars=5000: [text[i:i+max_chars] for i in range(0, len(text), max_chars)]
sys.modules['services.vector_service'] = vector

from services.answer_service import AnswerGuard
from services.chat_state_service import ChatStateStore, ChatBusy, TurnCancelled
from services.document_parser import parse_document_structure, create_hierarchical_points
from services.rag_agent_service import RAGAgent, extract_constraints, resolve_query
from services.file_service import read_docx_file, chunk_text
from services.gemini_service import GeminiLLM
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct


class MemoryRedis:
    def __init__(self):
        self.data = {}
        self.mutex = threading.RLock()

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, **kwargs):
        self.data[key] = value

    def lock(self, *args, **kwargs):
        return self.mutex


class ParserTests(unittest.TestCase):
    def test_token_split_preserves_text_and_respects_prefix_budget(self):
        # Execute the production splitter with a deterministic character tokenizer.
        # This checks boundaries without downloading the embedding model.
        from typing import List
        class Tokenizer:
            def num_special_tokens_to_add(self, pair=False):
                return 2
            def encode(self, text, add_special_tokens=False):
                return list(text) + ([0, 0] if add_special_tokens else [])
            def __call__(self, text, **kw):
                return {'offset_mapping': [(i, i+1) for i in range(len(text))]}
        tree = ast.parse(Path('services/vector_service.py').read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'split_embedding_text')
        model = types.SimpleNamespace(tokenizer=Tokenizer(), max_seq_length=64)
        scope = {'model': model, 'List': List}
        exec(compile(ast.Module(body=[function], type_ignores=[]), '<token-split>', 'exec'), scope)
        text = '| Môn | TC |\n' + '| Lập trình | 3 |\n' * 30
        chunks = scope['split_embedding_text'](text, prefix='Title\n')
        self.assertEqual(''.join(chunks), text)
        self.assertTrue(all(len(model.tokenizer.encode('Title\n' + c, True)) <= 64 for c in chunks))

    def test_preamble_tables_and_duplicate_numbers(self):
        text = 'Áp dụng năm 2024\n1. Tổng quan\n| STT | Môn | TC |\n| 1 | A | 3 |\n1. Phụ lục\nB'
        tree, docs = parse_document_structure(text)
        self.assertIn('2024', docs[0]['content'])
        self.assertEqual(len(docs), 3)
        self.assertIn('| 1 | A | 3 |', docs[1]['content'])
        self.assertEqual(len({d['uuid'] for d in docs}), 3)

    def test_docx_heading_and_empty_cell(self):
        from docx import Document
        doc = Document()
        doc.add_heading('Nội dung', level=1)
        table = doc.add_table(rows=2, cols=3)
        for cell, value in zip(table.rows[0].cells, ['Môn', 'LT', 'TH']):
            cell.text = value
        table.rows[1].cells[0].text = 'Lập trình'
        table.rows[1].cells[2].text = '3'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.docx'
            doc.save(path)
            text = read_docx_file(str(path))
        self.assertIn('# Nội dung', text)
        self.assertIn('| Lập trình |  | 3 |', text)

    def test_minimum_chunk_size_makes_progress(self):
        chunks = chunk_text('x' * 350, chunk_size=100, overlap=100)
        self.assertLess(len(chunks), 400)
        self.assertEqual(chunks[-1], 'x' * 100)

    def test_parent_stored_once(self):
        _, docs = parse_document_structure('1. Nội dung\n' + 'x' * 800)
        points = create_hierarchical_points(docs, 'file.docx', 'file-id', {'curriculum_year': 2024}, max_chars=100)
        self.assertEqual(sum('section_text' in p['payload'] for p in points), 1)
        self.assertEqual(''.join(p['payload']['text'] for p in points), 'x' * 800)


class AnswerTests(unittest.TestCase):
    def test_latency_repro_single_sentence_is_held_until_end(self):
        guard = AnswerGuard(['S1'], show_citations=False)
        for part in ['Môn học ', 'này có ', '3 tín chỉ.']:
            self.assertEqual(guard.feed(part), '')
        self.assertEqual(guard.feed('', final=True), 'Môn học này có 3 tín chỉ.')

    def test_split_internal_commentary_never_emitted(self):
        guard = AnswerGuard(['S1'])
        output = ''.join(guard.feed(part) for part in [
            'Final Answer: Chương trình 2024 [S1].\n',
            '(from the pre', 'vious turn table, but wait, can I use it?)\n',
            '_K16-10.12.2024.doc', 'x\n', 'Có 3 tín chỉ [S99].'])
        output += guard.feed('', final=True)
        self.assertNotIn('previous', output)
        self.assertNotIn('docx', output)
        self.assertNotIn('Final Answer', output)
        self.assertNotIn('[S99]', output)
        self.assertIn('3 tín chỉ', output)
        self.assertIn('[S1]', output)

    def test_explicit_constraints_no_year_cohort_inference(self):
        self.assertEqual(extract_constraints('chương trình khoa công nghệ thông tin 2024'), {'curriculum_year': 2024})
        self.assertEqual(extract_constraints('ngành ATTT K16'), {'program': 'ATTT', 'cohort': 'K16'})

    def test_followup_uses_user_only_and_overrides_year(self):
        history = [{'role': 'user', 'content': 'ngành ATTT năm 2024'},
                   {'role': 'assistant', 'content': 'K16 năm 2025'}]
        query = resolve_query('còn năm 2023?', history)
        self.assertIn('ATTT', query)
        self.assertNotIn('2024', query)
        self.assertNotIn('K16', query)

    def test_natural_short_followup_reuses_latest_user_question(self):
        history = [{'role': 'user', 'content': 'ngành công nghệ thông tin có môn học tiên quyết nào'},
                   {'role': 'assistant', 'content': 'Chưa đủ thông tin.'}]
        query = resolve_query('có mà tìm đi', history)
        self.assertIn('môn học tiên quyết', query)
        self.assertIn('có mà tìm đi', query)

    def test_provider_thought_parts_are_not_answer(self):
        llm = GeminiLLM.__new__(GeminiLLM)
        llm.model = 'test'
        thought = types.SimpleNamespace(text='secret thought', thought=True)
        answer = types.SimpleNamespace(text='Câu trả lời', thought=False)
        chunk = types.SimpleNamespace(candidates=[types.SimpleNamespace(
            finish_reason='STOP', content=types.SimpleNamespace(parts=[thought, answer]))], usage_metadata=None)
        llm.client = types.SimpleNamespace(models=types.SimpleNamespace(generate_content_stream=lambda **kw: iter([chunk])))
        self.assertEqual(''.join(llm.stream_answer('context')), 'Câu trả lời')

    def test_gemini3_uses_low_thinking_and_allows_provider_default(self):
        llm = GeminiLLM.__new__(GeminiLLM)
        llm.model = 'gemini-3.5-flash'
        generate = Mock(side_effect=lambda **kw: iter([]))
        llm.client = types.SimpleNamespace(models=types.SimpleNamespace(generate_content_stream=generate))
        with patch.dict('os.environ', {'GEMINI_THINKING_LEVEL': 'low'}):
            list(llm.stream_answer('context'))
        self.assertEqual(generate.call_args.kwargs['config'].thinking_config.thinking_level.value, 'LOW')
        with patch.dict('os.environ', {'GEMINI_THINKING_LEVEL': 'default'}):
            list(llm.stream_answer('context'))
        self.assertIsNone(generate.call_args.kwargs['config'].thinking_config)


class RetrievalTests(unittest.TestCase):
    def test_expansion_stops_after_budget_exhausted(self):
        self.add(1, text='TARGET', file_id='a', section_id='one')
        self.add(2, text='TARGET', file_id='b', section_id='two')
        with patch.dict('os.environ', {'CHAT_CONTEXT_MAX_CHARS': '6'}), \
                patch.object(self.agent, '_related', return_value=([], False)) as related:
            result = self.agent.retrieve('TARGET')
        self.assertEqual(sum(len(c['text']) for c in result['context']), 6)
        self.assertEqual(related.call_count, 1)
        self.assertTrue(result['truncated'])

    def setUp(self):
        self.agent = RAGAgent.__new__(RAGAgent)
        self.agent.collection_name = 'test'
        self.agent.qdrant_client = QdrantClient(':memory:')
        self.agent.qdrant_client.create_collection('test', vectors_config=VectorParams(size=4, distance=Distance.COSINE))
        vector.convert_to_vector.reset_mock()

    def tearDown(self):
        self.agent.qdrant_client.close()

    def add(self, id, **payload):
        self.agent.qdrant_client.upsert('test', [PointStruct(id=id, vector=[1., 0., 0., 0.], payload=payload)])

    def test_answer_after_500_chars_and_table_preserved(self):
        self.add(1, text='TARGET\n| Môn | TC |\n| A | 3 |',
                 merged_text='x' * 500 + '\nTARGET', file_id='a', chunk_index=1)
        result = self.agent.retrieve('TARGET')
        text = '\n'.join(c['text'] for c in result['context'])
        self.assertIn('TARGET\n| Môn | TC |', text)
        self.assertEqual(vector.convert_to_vector.call_count, 1)

    def test_wrong_year_excluded_legacy_retained_as_unverified(self):
        self.add(1, text='program 2024', curriculum_year=2024, file_id='a')
        self.add(2, text='program 2025', curriculum_year=2025, file_id='b')
        self.add(3, text='legacy', file_id='c')
        result = self.agent.retrieve('program 2024')
        self.assertEqual(vector.convert_to_vector.call_count, 1)
        self.assertEqual({s['document_id'] for s in result['sources']}, {'a', 'c'})
        self.assertTrue(any(c['unverified_constraints'] for c in result['context']))

    def test_related_section_and_parent(self):
        self.add(1, text='TARGET', file_id='a', section_id='child', parent_section_id='parent', doc_index=1)
        self.add(2, text='parent table header', file_id='a', section_id='parent', doc_index=0)
        self.add(3, text='unrelated', file_id='b', section_id='child')
        records, capped = self.agent._related({'file_id': 'a', 'section_id': 'child', 'parent_section_id': 'parent'})
        self.assertEqual([r.id for r in records], [2, 1])
        self.assertFalse(capped)

    def test_table_parent_keeps_row_order(self):
        table = '| Môn | TC |\n| FIRST | 1 |\n| TARGET | 3 |'
        self.add(1, text='TARGET', file_id='a', section_id='s', section_chunk_index=1)
        self.add(2, text='FIRST', file_id='a', section_id='s', section_chunk_index=0, section_text=table)
        result = self.agent.retrieve('TARGET')
        text = result['context'][0]['text']
        self.assertEqual(text, table)
        self.assertEqual(len(result['context']), 1)


class StreamRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Route tests use the real generator and Redis-state logic, fake provider.
        with patch.object(RAGAgent, '__init__', return_value=None), patch('qdrant_client.QdrantClient'):
            cls.route = importlib.import_module('routes.chat')
        from flask import Flask
        cls.app = Flask(__name__)
        cls.app.secret_key = 'offline-tests'
        cls.app.register_blueprint(cls.route.chat_bp, url_prefix='/api')

    def setUp(self):
        self.redis = MemoryRedis()
        self.app.config['SESSION_REDIS'] = self.redis
        self.client = self.app.test_client()

    def events(self):
        yield {'type': 'delta', 'text': 'Câu '}
        yield {'type': 'delta', 'text': 'trả lời'}

    def test_stream_first_event_before_model_finishes_and_history_commits(self):
        with patch.object(self.route.rag_agent, 'stream_response', side_effect=lambda *a: self.events()):
            response = self.client.post('/api/chat/stream', json={'message': 'test'}, buffered=False)
            first = next(response.response).decode()
            self.assertIn('status', first)
            self.assertIn('Set-Cookie', response.headers)
            data = b''.join(response.response).decode()
            response.close()
        self.assertIn('done', data)
        status = self.client.get('/api/feedback/status').json
        self.assertEqual(status['assistant_response_count'], 1)
        state = json.loads(next(iter(self.redis.data.values())))
        self.assertEqual(state['conversation'][-1]['content'], 'Câu trả lời')

    def test_disconnect_does_not_count_or_save_assistant(self):
        with patch.object(self.route.rag_agent, 'stream_response', side_effect=lambda *a: self.events()):
            response = self.client.post('/api/chat/stream', json={'message': 'test'}, buffered=False)
            next(response.response)
            response.close()
        self.assertEqual(self.client.get('/api/feedback/status').json['assistant_response_count'], 0)

    def test_provider_error_has_no_done(self):
        def failed(*args):
            yield {'type': 'delta', 'text': 'partial'}
            raise RuntimeError('provider failure')
        with patch.object(self.route.rag_agent, 'stream_response', side_effect=failed):
            response = self.client.post('/api/chat/stream', json={'message': 'test'})
            body = response.get_data(as_text=True)
        self.assertIn('"type": "error"', body)
        self.assertNotIn('"type": "done"', body)
        self.assertEqual(self.client.get('/api/feedback/status').json['assistant_response_count'], 0)

    def test_reset_invalidates_inflight_turn(self):
        store = ChatStateStore(self.redis, 'fixture')
        turn_id, _ = store.begin('test')
        with self.assertRaises(ChatBusy):
            store.begin('duplicate')
        with store.edit() as state:
            state.clear()
        with self.assertRaises(TurnCancelled):
            store.complete(turn_id, 'stale answer', self.route.feedback_service)


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    unittest.main()
