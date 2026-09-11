"""Deterministic diagnostics. Lexical checks are not semantic faithfulness."""
import re
import unicodedata
from decimal import Decimal
from statistics import mean


def normalize_text(text):
    text = unicodedata.normalize('NFC', text or '').lower().strip()
    text = re.sub(r'\s+', ' ', text)
    return re.sub(r'[^\w\s]', '', text)


def check_answer_in_chunks(ground_truth, chunks, threshold=0.6):
    """Keep the old lexical-overlap formula for historical comparisons."""
    expected = set(normalize_text(ground_truth).split())
    if not expected:
        return False, 0.0, ''
    best, preview = 0.0, ''
    for chunk in chunks:
        text = chunk.get('text') or chunk.get('content') or chunk.get('body') or ''
        overlap = len(expected & set(normalize_text(text).split())) / len(expected)
        if overlap > best:
            best, preview = overlap, text[:200]
    return best >= threshold, best, preview


def labeled_retrieval_metrics(chunks, k, annotations=None):
    annotations = annotations or {}
    # Missing labels mean unmeasured, not a perfect or zero score.
    field = next((key for key in ('relevant_point_ids', 'relevant_document_ids') if key in annotations), None)
    if field is None:
        return {'precision_at_k': None, 'recall_at_k': None, 'mrr_at_k': None, 'label_type': None}
    expected = {str(value) for value in annotations[field]}
    key = 'point_id' if field == 'relevant_point_ids' else 'document_id'
    actual = [str(chunk.get(key)) for chunk in chunks[:k]]
    hits = [value in expected for value in actual]
    return {
        'label_type': field,
        'precision_at_k': sum(hits) / k,
        'recall_at_k': len(set(actual) & expected) / len(expected) if expected else None,
        'mrr_at_k': next((1 / (i+1) for i, hit in enumerate(hits) if hit), 0.0),
    }


def extract_facts(text):
    text = unicodedata.normalize('NFC', text or '')
    return {
        'years': sorted(set(re.findall(r'\b(?:19|20)\d{2}\b', text))),
        'cohorts': sorted({'K' + n for n in re.findall(r'\bK\s*(\d+)\b', text, re.I)}),
        'credits': sorted({format(Decimal(n.replace(',', '.')).normalize(), 'f')
                           for n in re.findall(r'\b(\d+(?:[.,]\d+)?)\s*(?:tín\s*chỉ|TC\b)', text, re.I)}),
    }


def fact_checks(response, ground_truth, annotations=None):
    expected = extract_facts(ground_truth)
    actual = extract_facts(response)
    overrides = (annotations or {}).get('expected_facts', {})
    result = {}
    for field in expected:
        values = {str(v) for v in overrides.get(field, expected[field])}
        if field == 'credits':
            values = {format(Decimal(v.replace(',', '.')).normalize(), 'f') for v in values}
        if field == 'cohorts':
            values = {v.upper().replace(' ', '') for v in values}
        measured = bool(values) or field in overrides
        found = set(actual[field])
        result[field] = {
            'expected': sorted(values), 'actual': sorted(found),
            'missing': sorted(values - found) if measured else [],
            'unexpected': sorted(found - values) if measured else [],
            'passed': values == found if measured else None,
        }
    return result


def cell_text(value):
    # Preserve numbers and punctuation; removing punctuation would turn 3.5 into 35.
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', str(value)).casefold()
                  .replace('**', '').replace('\\|', '|')).strip()


def markdown_tables(text):
    tables, current = [], None
    for line in text.splitlines():
        if '|' not in line:
            current = None
            continue
        row = [cell_text(cell) for cell in re.split(r'(?<!\\)\|', line.strip().strip('|'))]
        if row and all(re.fullmatch(r':?-{3,}:?', cell.replace(' ', '')) for cell in row):
            if current and len(current['headers']) == len(row):
                tables.append(current)
            continue
        if current is None or current not in tables:
            current = {'headers': row, 'rows': []}
        else:
            current['rows'].append(row)
    return tables


def table_checks(response, ground_truth, annotations=None):
    expected = (annotations or {}).get('expected_tables')
    if expected is None:
        expected = markdown_tables(ground_truth)
    if not expected:
        return {'row_recall': None, 'expected_rows': 0, 'matched_rows': 0, 'missing_rows': []}
    actual = markdown_tables(response)
    missing, matched, total = [], 0, 0
    for table in expected:
        headers = [cell_text(h) for h in table['headers']]
        # Columns may be reordered, but a credit must stay attached to its course.
        candidates = []
        for found in actual:
            if len(set(found['headers'])) != len(found['headers']):
                continue
            if all(h in found['headers'] for h in headers):
                indexes = [found['headers'].index(h) for h in headers]
                candidates.extend(tuple(row[i] for i in indexes) for row in found['rows']
                                  if len(row) == len(found['headers']))
        for row in table['rows']:
            total += 1
            normalized = tuple(cell_text(c) for c in row)
            if normalized in candidates:
                candidates.remove(normalized)
                matched += 1
            else:
                missing.append({'headers': headers, 'row': list(row)})
    return {'row_recall': matched / total if total else None,
            'expected_rows': total, 'matched_rows': matched, 'missing_rows': missing}


def output_checks(response, sources, annotations=None):
    citations = set(re.findall(r'\[(S\d+)\]', response))
    known = {source['id'] for source in sources}
    patterns = {
        'internal_commentary': r'\b(?:Action(?: Input)?\s*:|Thought\s*:|Final Answer\s*:|SECTION [A-F]\b|previous turn|but wait|the history shows|can I use)',
        'technical_filename': r'\S+\.(?:docx?|pdf|xlsx?|txt)\b|\b\w+(?:_\w+){2,}\b',
    }
    return {
        'leakage_flags': [name for name, pattern in patterns.items() if re.search(pattern, response, re.I)],
        'unknown_citations': sorted(citations - known),
        'citation_ids_valid': not (citations - known) if citations else None,
        'has_citations': bool(citations),
        'required_patterns': {p: bool(re.search(p, response, re.I)) for p in (annotations or {}).get('required_patterns', [])},
        'forbidden_patterns': {p: bool(re.search(p, response, re.I)) for p in (annotations or {}).get('forbidden_patterns', [])},
    }


def context_checks(retrieved, ground_truth, annotations=None):
    if retrieved is None:
        return {'measured': False, 'context_hit': None}
    eligible = bool(retrieved.get('context')) and retrieved.get('top_dense_score', 0) >= 0.35
    chunks = retrieved.get('context', []) if eligible else []
    hit, overlap, preview = check_answer_in_chunks(ground_truth, chunks)
    text = '\n\n'.join(chunk['text'] for chunk in chunks)
    return {
        'measured': True, 'used_for_generation': eligible,
        'context_hit': hit, 'best_match_score': overlap, 'matched_chunk_preview': preview,
        'truncated': retrieved.get('truncated', False), 'context_chars': len(text),
        'constraints': retrieved.get('constraints', {}),
        'unverified_constraints': sorted({k for c in chunks for k in c.get('unverified_constraints', [])}),
        'facts': fact_checks(text, ground_truth, annotations),
        'tables': table_checks(text, ground_truth, annotations),
        # Retain exactly what was supplied so a failed case is reviewable.
        'chunks': chunks,
    }


def describe(values):
    values = sorted(value for value in values if value is not None)
    if not values:
        return {'count': 0, 'mean': None, 'p50': None, 'p95': None}
    def percentile(p):
        at = (len(values)-1)*p
        low = int(at)
        return values[low] + (values[min(low+1, len(values)-1)]-values[low])*(at-low)
    return {'count': len(values), 'mean': mean(values), 'p50': percentile(.5), 'p95': percentile(.95)}
