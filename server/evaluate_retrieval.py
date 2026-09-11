"""Original top-k lexical baseline, plus optional labelled retrieval metrics."""
import re
from evaluation_metrics import normalize_text, check_answer_in_chunks, labeled_retrieval_metrics


def evaluate_retrieval(rag_agent, query: str, ground_truth: str, k: int = 5,
                       annotations=None, embed=None) -> dict:
    if not isinstance(k, int) or not 1 <= k <= 20:
        raise ValueError('k must be between 1 and 20 for the 20-candidate baseline')
    if embed is None:
        from services.vector_service import convert_to_vector
        embed = convert_to_vector
    normalized_query = query.lower().strip()
    query_vector = embed(normalized_query)
    response = rag_agent.qdrant_client.query_points(
        collection_name=rag_agent.collection_name,
        query=query_vector.tolist(), limit=20)
    results = response.points if hasattr(response, 'points') else response
    ranked = []
    terms = set(re.findall(r'\w+', normalized_query))
    for doc in results:
        payload = doc.payload or {}
        dense = float(getattr(doc, 'score', 0) or 0)
        if dense < 0.15:
            continue
        # Freeze the old merged-text reranker instead of silently inheriting
        # future changes to production RAGAgent._rerank_results().
        text = (payload.get('merged_text') or payload.get('text') or payload.get('content')
                or payload.get('body') or payload.get('title') or '')
        words = set(re.findall(r'\w+', text.lower()))
        lexical = len(terms & words) / max(1, len(terms))
        ranked.append((0.75*dense + 0.25*lexical, dense, lexical, doc, text))
    ranked.sort(key=lambda row: row[0], reverse=True)
    selected = ranked[:k]
    chunks = []
    for i, (final, dense, lexical, doc, text) in enumerate(selected):
        payload = doc.payload or {}
        chunks.append({
            'rank': i+1, 'point_id': str(doc.id),
            'document_id': payload.get('document_id') or payload.get('file_id'),
            'title': payload.get('title') or payload.get('filename') or 'N/A',
            'text': text, 'preview': text[:150],
            'dense_score': dense, 'keyword_score': lexical, 'final_score': final,
        })
    hit, overlap, preview = check_answer_in_chunks(ground_truth, chunks)
    return {
        'baseline_version': 'legacy_dense20_merged_075_025_v1',
        'k': k, 'candidate_count': len(results),
        'contained_in_topk': hit, 'best_match_score': overlap,
        'matched_chunk_preview': preview, 'num_chunks_retrieved': len(chunks),
        'chunks_detail': chunks,
        **labeled_retrieval_metrics(chunks, k, annotations),
        'is_error': False, 'error': None,
    }


def main():
    from evaluation_runner import run
    run('retrieval')


if __name__ == '__main__':
    main()
