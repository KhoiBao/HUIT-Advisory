import logging
import os
import re
import time
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, Filter, FieldCondition, MatchValue, MatchAny, Range
from services.vector_service import convert_to_vector, EMBEDDING_DIMENSION
from services.config_service import config
from services.gemini_service import GeminiLLM
from services.prompt_service import build_prompt_from_conversation
from services.answer_service import AnswerGuard

NO_DATA = "Xin lỗi, mình chưa tìm thấy tài liệu đủ căn cứ để trả lời đúng yêu cầu này."
PROGRAMS = {
    'công nghệ thông tin': 'CNTT',
    'an toàn thông tin': 'ATTT',
    'khoa học dữ liệu': 'KHDL',
    'trí tuệ nhân tạo': 'TTNT',
}


def extract_constraints(query):
    constraints = {}
    years = re.findall(r'\b(?:19|20)\d{2}\b', query)
    # Multiple years indicate comparison, not one exact filter.
    if len(set(years)) == 1:
        field = 'issued_year' if re.search(r'ban hành|ngày ký', query, re.I) else 'curriculum_year'
        constraints[field] = int(years[0])
    cohorts = re.findall(r'\bK\s*(\d{1,2})\b', query, re.I)
    if len(set(cohorts)) == 1:
        constraints['cohort'] = 'K' + cohorts[0]
    # A faculty question may cover several programs.
    if not re.search(r'\bkhoa\s', query, re.I):
        for name, code in PROGRAMS.items():
            if name in query.lower() or re.search(r'\b' + code + r'\b', query, re.I):
                constraints['program'] = code
                break
    return constraints


def resolve_query(message, conversation):
    """Resolve short natural follow-ups from prior user words only."""
    previous = next((m['content'] for m in reversed(conversation)
                     if m.get('role') == 'user' and m.get('content')), '')
    explicit_followup = re.search(
        r'ngành đó|chương trình đó|khóa đó|còn năm|còn khóa|'
        r'học kỳ (?:đó|tiếp)|tiếp theo', message, re.I)
    short_followup = len(message.strip()) <= 80 and re.search(
        r'^(?:vậy sao+|có mà|tìm đi|tìm giúp|tìm lại|nói rõ hơn|'
        r'một vài|một số|liệt kê|cho xem|còn gì|thế nào|đâu+|'
        r'chi tiết hơn)', message.strip(), re.I)
    if previous and (explicit_followup or short_followup):
        # New explicit year/cohort overrides the old one.
        if re.search(r'\b(?:19|20)\d{2}\b', message):
            previous = re.sub(r'\b(?:19|20)\d{2}\b', '', previous)
        if re.search(r'\bK\s*\d+\b', message, re.I):
            previous = re.sub(r'\bK\s*\d+\b', '', previous, flags=re.I)
        return (previous + '\n' + message).strip()
    return message


def compatible(payload, constraints):
    return all(payload.get(key) in (None, '') or str(payload[key]).casefold() == str(value).casefold()
               for key, value in constraints.items())


def display_title(payload):
    title = payload.get('document_title') or payload.get('title') or ''
    if not title or re.search(r'\.(docx?|pdf|xlsx?|txt)\b', title, re.I):
        program = payload.get('program')
        name = next((n.capitalize() for n, c in PROGRAMS.items() if c == program), '')
        title = 'Tài liệu ' + (name or 'tham khảo')
        if payload.get('curriculum_year'):
            title += ' — ' + str(payload['curriculum_year'])
    return title


class RAGAgent:
    logger = logging.getLogger(__name__)

    def __init__(self, llm=None):
        self.qdrant_client = QdrantClient(url=config['url'], api_key=config['api_key'], timeout=30)
        self.collection_name = config['collection_name']
        if not self.qdrant_client.collection_exists(self.collection_name):
            self.qdrant_client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=EMBEDDING_DIMENSION, distance=Distance.COSINE))
        self.llm = llm or GeminiLLM()

    @staticmethod
    def _extract_payload_text(payload):
        # Ranking must use the matched chunk, not the preceding neighbor.
        return payload.get('text') or payload.get('content') or payload.get('body') or payload.get('merged_text') or payload.get('title') or ''

    @staticmethod
    def _tokenize(text):
        return set(re.findall(r'\w+', (text or '').lower()))

    def _keyword_overlap_score(self, query, text):
        terms = self._tokenize(query)
        return len(terms & self._tokenize(text)) / max(1, len(terms))

    def _rerank_results(self, query, results, top_k=8):
        ranked = []
        for doc in results:
            text = self._extract_payload_text(doc.payload or {})
            dense = float(doc.score or 0)
            lexical = self._keyword_overlap_score(query, text)
            ranked.append((0.75 * dense + 0.25 * lexical, dense, lexical, doc))
        return sorted(ranked, key=lambda item: item[0], reverse=True)[:top_k]

    def _expand_context(self, payload, window_size=1):
        text = self._extract_payload_text(payload)
        merged = payload.get('merged_text', '')
        if merged and merged != text:
            return text + '\n\nNội dung lân cận:\n' + merged
        return text

    def _related(self, payload, whole_document=False):
        file_id = payload.get('file_id')
        if not file_id:
            return [], False
        conditions = [FieldCondition(key='file_id', match=MatchValue(value=file_id))]
        if not whole_document:
            parent_id = payload.get('section_id')
            if parent_id:
                ids = [parent_id]
                if payload.get('parent_section_id'):
                    ids.append(payload['parent_section_id'])
                conditions.append(FieldCondition(key='section_id', match=MatchAny(any=ids)))
            elif payload.get('section'):
                codes = [payload['section']]
                if payload.get('parent_section'):
                    codes.append(payload['parent_section'])
                conditions.append(FieldCondition(key='section', match=MatchAny(any=codes)))
            elif 'chunk_index' in payload:
                idx = payload['chunk_index']
                conditions.append(FieldCondition(key='chunk_index', range=Range(gte=max(0, idx-1), lte=idx+1)))
            else:
                return [], False
        records, offset = [], None
        while len(records) < 256:
            page, offset = self.qdrant_client.scroll(
                collection_name=self.collection_name,
                scroll_filter=Filter(must=conditions), limit=64, offset=offset,
                with_payload=True, with_vectors=False)
            records.extend(page)
            if offset is None:
                break
        records.sort(key=lambda d: (d.payload.get('doc_index', d.payload.get('chunk_index', 0)),
                                    d.payload.get('section_chunk_index', 0)))
        return records, offset is not None

    def retrieve(self, query):
        started = time.monotonic()
        vector = convert_to_vector(query.lower().strip()).tolist()
        constraints = extract_constraints(query)
        response = self.qdrant_client.query_points(
            collection_name=self.collection_name, query=vector, limit=40)
        results = list(response.points)
        if constraints:
            # One embedding; additional targeted retrieval prevents known metadata
            # matches from being crowded out by older, unlabelled documents.
            try:
                filtered = self.qdrant_client.query_points(
                    collection_name=self.collection_name, query=vector, limit=20,
                    query_filter=Filter(must=[
                        FieldCondition(key=k, match=MatchValue(value=v))
                        for k, v in constraints.items()]))
                by_id = {str(doc.id): doc for doc in results}
                by_id.update({str(doc.id): doc for doc in filtered.points})
                results = list(by_id.values())
            except Exception:
                self.logger.warning('Metadata query unavailable; using compatible dense candidates', exc_info=True)
        results = [doc for doc in results if float(doc.score or 0) >= 0.15
                   and compatible(doc.payload or {}, constraints)]
        ranked = self._rerank_results(query, results, top_k=20)
        # Prefer verified metadata over equally relevant unlabelled legacy data.
        ranked.sort(key=lambda row: (
            all(str(row[3].payload.get(k, '')).casefold() == str(v).casefold() for k, v in constraints.items()),
            row[0]), reverse=True)
        top_score = max((row[1] for row in ranked), default=0)
        sources, contexts, seen, expanded = [], [], set(), set()
        covered_sections = set()
        truncated = False
        whole = bool(re.search(r'toàn bộ|đầy đủ|chương trình khung|danh sách.*môn', query, re.I))
        comparing = bool(re.search(r'so sánh|khác nhau|đối chiếu', query, re.I))
        budget = int(os.getenv('CHAT_CONTEXT_MAX_CHARS', '24000' if whole or comparing else '12000'))
        selected = ranked[:8]
        # Whole curriculum retrieval must not blend different document versions.
        if whole and selected and not comparing:
            first_file = selected[0][3].payload.get('file_id')
            if first_file:
                selected = [row for row in selected if row[3].payload.get('file_id') == first_file]
        for _, _, _, doc in selected:
            if budget <= 0:
                truncated = True
                break
            payload = doc.payload or {}
            file_key = payload.get('file_id') or payload.get('url') or str(doc.id)
            if (file_key, payload.get('section_id')) in covered_sections:
                continue
            section_key = (file_key, None if whole else payload.get('section_id', payload.get('section', payload.get('chunk_index'))))
            blocks = [(str(doc.id), self._extract_payload_text(payload))]
            if section_key not in expanded:
                try:
                    related, capped = self._related(payload, whole)
                    truncated |= capped
                    related = [r for r in related if compatible(r.payload or {}, constraints)]
                    # New records keep complete section text once. Prefer these
                    # ordered units so table rows remain in their original order.
                    parents = list(dict.fromkeys(
                        ("section:" + r.payload['section_id'], r.payload['section_text'])
                        for r in related if r.payload.get('section_text')))
                    if parents and sum(len(t) for _, t in parents) <= budget:
                        blocks = parents
                    else:
                        blocks.extend((str(r.id), self._extract_payload_text(r.payload or {})) for r in related)
                except Exception:
                    self.logger.warning('Context expansion unavailable', exc_info=True)
                    truncated = True
                expanded.add(section_key)
            if len(blocks) == 1 and payload.get('merged_text') and blocks[0][0] == str(doc.id):
                blocks.append(('merged:' + str(doc.id), payload['merged_text']))
            accepted = []
            for block_id, text in blocks:
                if not text or block_id in seen or text in seen:
                    continue
                if budget <= 0:
                    truncated = True
                    break
                if len(text) > budget:
                    # Preserve matched text first. Explicitly mark incomplete evidence.
                    text = text[:budget]
                    truncated = True
                seen.update((block_id, text))
                if block_id.startswith('section:'):
                    covered_sections.add((file_key, block_id.removeprefix('section:')))
                accepted.append(text)
                budget -= len(text)
            if not accepted:
                continue
            source = next((s for s in sources if s['document_id'] == file_key), None)
            if source is None:
                source = {'id': 'S' + str(len(sources)+1), 'title': display_title(payload),
                          'document_id': file_key}
                sources.append(source)
            contexts.append({
                'source': source['id'],
                'section': payload.get('section', ''),
                'metadata': {k: payload[k] for k in ('program', 'curriculum_year', 'cohort', 'issued_date', 'version') if payload.get(k)},
                'unverified_constraints': [k for k in constraints if not payload.get(k)],
                'text': '\n\n'.join(accepted),
            })
        result = {'context': contexts, 'sources': sources, 'truncated': truncated,
                  'constraints': constraints, 'top_dense_score': top_score}
        self.logger.info('retrieval seconds=%.3f candidates=%s sources=%s context_chars=%s truncated=%s',
                         time.monotonic()-started, len(results), len(sources),
                         sum(len(c['text']) for c in contexts), truncated)
        return result

    def query_qdrant(self, query):
        result = self.retrieve(query)
        return result['context'] or None

    def _log_unanswered(self, message):
        if not self.llm.is_meaningful(message):
            return
        from database import SessionLocal, UnansweredQuestion
        db = SessionLocal()
        try:
            if not db.query(UnansweredQuestion).filter(UnansweredQuestion.question == message).first():
                db.add(UnansweredQuestion(question=message))
                db.commit()
        except Exception:
            db.rollback()
            self.logger.exception('Could not log unanswered question')
        finally:
            db.close()

    def stream_response(self, user_message, conversation, *, on_retrieval=None):
        started = time.monotonic()
        yield {'type': 'status', 'message': 'Đang suy nghĩ…'}
        query = resolve_query(user_message, conversation)
        retrieved = self.retrieve(query)
        if on_retrieval is not None:
            on_retrieval(retrieved)
        if not retrieved['context'] or retrieved['top_dense_score'] < 0.35:
            yield {'type': 'delta', 'text': NO_DATA}
            try:
                self._log_unanswered(user_message)
            except Exception:
                self.logger.exception('Unanswered logging unavailable')
            return
        yield {'type': 'sources', 'sources': retrieved['sources']}
        yield {'type': 'status', 'message': 'Đang suy nghĩ…'}
        prompt = self.build_prompt(conversation, user_message, retrieved)
        guard = AnswerGuard((s['id'] for s in retrieved['sources']), show_citations=False)
        emitted = False
        stream = self.llm.stream_answer(prompt, conversation)
        try:
            for part in stream:
                text = guard.feed(part)
                if text:
                    if not emitted:
                        self.logger.info('answer_first_delta_seconds=%.3f', time.monotonic()-started)
                    emitted = True
                    yield {'type': 'delta', 'text': text}
            tail = guard.feed('', final=True)
            if tail:
                emitted = True
                yield {'type': 'delta', 'text': tail}
            if not emitted:
                yield {'type': 'delta', 'text': NO_DATA}
            if guard.filtered:
                self.logger.warning('Internal commentary removed from model answer')
        finally:
            close = getattr(stream, 'close', None)
            if close:
                close()

    def generate_response(self, user_message, conversation):
        return ''.join(event['text'] for event in self.stream_response(user_message, conversation)
                       if event['type'] == 'delta')

    def build_prompt(self, conversation, user_message, retrieved_text=''):
        return build_prompt_from_conversation(conversation, retrieved_text, user_message)
