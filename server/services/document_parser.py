"""Structure-preserving parsing and token-bounded child records."""
import re
import uuid
from datetime import datetime, timezone


def detect_section_number(line):
    # Never interpret numbered table rows as headings.
    if '|' in line:
        return None
    match = re.match(r'^\s*(\d+(?:\.\d+)*)[.\s]+\s*([^\d\s].*)$', line)
    if match:
        return match[1], match[2].strip(), match[1].count('.') + 1
    return None


def parse_sections_from_inline_text(content):
    sections = []
    current = {'code': '', 'title': 'Thông tin đầu tài liệu', 'level': 0, 'lines': []}
    def flush():
        text = '\n'.join(current['lines']).strip()
        if text or current['code']:
            sections.append({
                'code': current['code'], 'title': current['title'],
                'level': current['level'], 'content': text,
                'section_id': str(uuid.uuid4()),
            })
    for line in content.splitlines():
        markdown_heading = re.match(r'^(#{1,6})\s+(.+)$', line)
        numbered = detect_section_number(line)
        if markdown_heading or numbered:
            flush()
            if markdown_heading:
                level, title = len(markdown_heading[1]), markdown_heading[2]
                code = str(len(sections) + 1)
            else:
                code, title, level = numbered
            current = {'code': code, 'title': title, 'level': level, 'lines': []}
        else:
            current['lines'].append(line)
    flush()
    return sections


def parse_document_structure(content):
    sections = parse_sections_from_inline_text(content)
    root = {'title': 'Document Root', 'section': '', 'level': -1, 'content': '', 'children': []}
    stack = [(-1, root, None)]
    flat = []
    for section in sections:
        while len(stack) > 1 and stack[-1][0] >= section['level']:
            stack.pop()
        parent = stack[-1]
        node = {'title': section['title'], 'section': section['code'],
                'level': section['level'], 'content': section['content'], 'children': []}
        parent[1]['children'].append(node)
        path = ' > '.join([entry[1]['title'] for entry in stack[1:]] + [section['title']])
        flat.append({
            'uuid': section['section_id'], 'title': section['title'],
            'section': section['code'], 'parent': parent[1]['section'] or None,
            'parent_section_id': parent[2], 'level': section['level'],
            'content': section['content'], 'path': path,
            'embedding_text': section['title'] + '\n' + section['content'],
        })
        stack.append((section['level'], node, section['section_id']))
    return root, flat


def create_hierarchical_points(flat_documents, filename, file_id, metadata=None, max_chars=5000):
    from services.vector_service import (
        convert_to_vectors_batch, split_embedding_text, MODEL_NAME,
        EMBEDDING_DIMENSION,
    )
    from services import vector_service
    passage_prefix = getattr(vector_service, 'PASSAGE_PREFIX', 'passage: ')
    metadata = metadata or {}
    document_title = metadata.get('title') or 'Tài liệu'
    # Technical filenames must not consume most of the embedding token window.
    if re.search(r'\.(docx?|pdf|xlsx?|txt)$', document_title, re.I):
        document_title = 'Tài liệu'
    records, embedding_texts = [], []
    for doc_index, doc in enumerate(flat_documents):
        # Bound heading overhead; full heading remains available in payload.
        prefix = (document_title[:32] + ' — ' + doc['title'][:48]).strip() + '\n'
        embedding_prefix = passage_prefix + prefix
        chunks = split_embedding_text(doc['content'] or doc['title'], embedding_prefix, max_chars)
        for index, text in enumerate(chunks):
            payload = dict(metadata)
            payload.update({
                'schema_version': 2, 'text': text, 'filename': filename,
                'file_id': file_id, 'document_id': file_id,
                'document_title': document_title, 'title': doc['title'],
                'section': doc['section'], 'section_id': doc['uuid'],
                'parent_section': doc['parent'], 'parent_section_id': doc.get('parent_section_id'),
                'path': doc['path'], 'level': doc['level'], 'doc_index': doc_index,
                'section_chunk_index': index, 'section_chunk_count': len(chunks),
                'total_docs': len(flat_documents), 'content_length': len(text),
                'created_at': datetime.now(timezone.utc).isoformat(),
                'embedding_model': MODEL_NAME, 'embedding_dimension': EMBEDDING_DIMENSION,
            })
            # Parent text stored once; searchable children reference section_id.
            if index == 0:
                payload['section_text'] = doc['content'] or doc['title']
            records.append({'id': str(uuid.uuid4()), 'payload': payload})
            embedding_texts.append(embedding_prefix + text)
    # The passage prefix is already included so token budgeting matches the
    # exact text sent to the E5 tokenizer.
    vectors = convert_to_vectors_batch(embedding_texts, batch_size=32, prefix='')
    for record, vector in zip(records, vectors):
        record['vector'] = vector
    return records


def parse_and_create_points(content, filename, file_id, metadata=None, max_chars=5000):
    tree, flat = parse_document_structure(content)
    points = create_hierarchical_points(flat, filename, file_id, metadata, max_chars)
    stats = {
        'content_length': len(content), 'num_sections': len(flat), 'num_points': len(points),
        'structure': 'hierarchical', 'max_level': max((d['level'] for d in flat), default=0),
        'file_id': file_id, 'schema_version': 2,
    }
    return points, tree, stats
