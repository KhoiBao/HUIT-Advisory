"""Generation, evidence and streaming timing are measured independently."""
import time
from evaluation_metrics import fact_checks, table_checks, output_checks, context_checks


def default_scorer(response, ground_truth):
    from bert_score import score
    _, _, f1 = score([response], [ground_truth], lang='vi')
    return f1[0].item()


def evaluate_generation(rag_agent, query: str, ground_truth: str, annotations=None,
                        scorer=default_scorer, clock=time.perf_counter) -> dict:
    annotations = annotations or {}
    # Supplied history is part of the labelled case; do not infer it from an
    # unrelated preceding CSV row.
    conversation = annotations.get('conversation', [])
    started = clock()
    first_delta = None
    parts, sources, observations = [], [], []
    error = None
    try:
        for event in rag_agent.stream_response(query, conversation, on_retrieval=observations.append):
            if event['type'] == 'error':
                raise RuntimeError(event.get('message') or 'Generation error')
            if event['type'] == 'sources':
                sources = event.get('sources', [])
            if event['type'] == 'delta' and event.get('text'):
                if first_delta is None:
                    first_delta = clock()-started
                parts.append(event['text'])
        if not ''.join(parts).strip():
            raise RuntimeError('Empty response')
    except Exception as exc:
        error = str(exc)
    latency = clock()-started
    response = ''.join(parts)
    bert_f1, scoring_error = None, None
    if error is None and scorer is not None:
        try:
            bert_f1 = float(scorer(response, ground_truth))
        except Exception as exc:
            scoring_error = str(exc)
    return {
        'response': response, 'latency': latency, 'first_delta_seconds': first_delta,
        'bert_f1': bert_f1, 'scoring_error': scoring_error,
        'is_error': error is not None, 'error': error, 'sources': sources,
        'facts': fact_checks(response, ground_truth, annotations) if error is None else None,
        'tables': table_checks(response, ground_truth, annotations) if error is None else None,
        'output_checks': output_checks(response, sources, annotations) if error is None else None,
        'context': context_checks(observations[-1] if observations else None, ground_truth, annotations),
    }


def main():
    from evaluation_runner import run
    run('generation')


if __name__ == '__main__':
    main()
