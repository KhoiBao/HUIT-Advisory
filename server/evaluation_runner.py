"""Shared CLI/reporting; imports model dependencies only when running a benchmark."""
import argparse
import csv
import json
from pathlib import Path
import time
from evaluation_metrics import describe


def summarize(retrieval_results, generation_results):
    retrieval = [r for r in retrieval_results if not r.get('is_error')]
    completed = [r for r in generation_results if not r.get('is_error')]
    contexts = [r['context'] for r in generation_results if r.get('context', {}).get('measured')]
    table_cases = [r['tables'] for r in completed if r.get('tables', {}).get('row_recall') is not None]
    expected_rows = sum(r['expected_rows'] for r in table_cases)
    facts = {}
    for field in ('years', 'cohorts', 'credits'):
        checks = [r['facts'][field]['passed'] for r in completed if r.get('facts')]
        facts[field] = describe(checks)
    return {
        'retrieval_cases': len(retrieval_results),
        'retrieval_errors': sum(bool(r.get('is_error')) for r in retrieval_results),
        'k_values': sorted({r['k'] for r in retrieval if 'k' in r}),
        'baseline_lexical_hit_rate': describe([r['contained_in_topk'] for r in retrieval]),
        'precision_at_k': describe([r.get('precision_at_k') for r in retrieval]),
        'recall_at_k': describe([r.get('recall_at_k') for r in retrieval]),
        'mrr_at_k': describe([r.get('mrr_at_k') for r in retrieval]),
        'context_lexical_hit_rate': describe([r['context_hit'] for r in contexts]),
        'truncated_contexts': sum(bool(r['truncated']) for r in contexts),
        'generation_cases': len(generation_results),
        'generation_errors': sum(bool(r.get('is_error')) for r in generation_results),
        'scoring_errors': sum(bool(r.get('scoring_error')) for r in completed),
        # A legitimate zero BERTScore remains in the denominator.
        'bert_f1': describe([r.get('bert_f1') for r in completed]),
        'latency_all_seconds': describe([r['latency'] for r in generation_results]),
        'latency_completed_seconds': describe([r['latency'] for r in completed]),
        'first_delta_completed_seconds': describe([r.get('first_delta_seconds') for r in completed]),
        'fact_checks': facts,
        'table_cases_measured': len(table_cases),
        'table_row_recall': sum(r['matched_rows'] for r in table_cases) / expected_rows if expected_rows else None,
        'output_leakage_cases': sum(bool(r.get('output_checks', {}).get('leakage_flags')) for r in completed),
        'unknown_citation_cases': sum(bool(r.get('output_checks', {}).get('unknown_citations')) for r in completed),
    }


def report(retrieval_results, generation_results):
    strata = sorted({r.get('stratum', 'unspecified') for r in retrieval_results + generation_results})
    return {
        'overall': summarize(retrieval_results, generation_results),
        'by_stratum': {
            s: summarize([r for r in retrieval_results if r.get('stratum', 'unspecified') == s],
                         [r for r in generation_results if r.get('stratum', 'unspecified') == s])
            for s in strata
        },
    }


def print_summary(retrieval_results, generation_results):
    summary = report(retrieval_results, generation_results)
    print(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))
    return summary


def load_cases(path, annotations_path=None):
    with open(path, encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if not {'id', 'query', 'ground_truth'}.issubset(reader.fieldnames or []):
            raise ValueError('CSV requires id, query and ground_truth columns')
        rows = list(reader)
    labels = json.loads(Path(annotations_path).read_text()) if annotations_path else {}
    if not isinstance(labels, dict):
        raise ValueError('Annotations must be an object keyed by case id')
    ids = set()
    for row in rows:
        if not row['id'] or row['id'] in ids:
            raise ValueError('Case ids must be nonempty and unique')
        ids.add(row['id'])
        if not row['query'].strip() or not row['ground_truth'].strip():
            raise ValueError('Query and ground_truth must be nonempty')
        row['stratum'] = row.get('stratum') or 'unspecified'
        row['annotations'] = labels.get(row['id'], {})
        validate_annotations(row['annotations'])
    if set(labels) - ids:
        raise ValueError('Annotation ids must exist in the CSV')
    return rows


def validate_annotations(labels):
    import re
    if not isinstance(labels, dict):
        raise ValueError('Each annotation must be an object')
    allowed = {'relevant_point_ids', 'relevant_document_ids', 'expected_facts',
               'expected_tables', 'required_patterns', 'forbidden_patterns', 'conversation'}
    if set(labels) - allowed:
        raise ValueError('Unknown annotation fields: ' + ', '.join(sorted(set(labels) - allowed)))
    for key in allowed - {'expected_facts'}:
        if key in labels and not isinstance(labels[key], list):
            raise ValueError(key + ' must be a list')
    for pattern in labels.get('required_patterns', []) + labels.get('forbidden_patterns', []):
        re.compile(pattern)
    facts = labels.get('expected_facts', {})
    if not isinstance(facts, dict) or set(facts) - {'years', 'cohorts', 'credits'}:
        raise ValueError('expected_facts supports years, cohorts and credits')
    if any(not isinstance(value, list) for value in facts.values()):
        raise ValueError('Expected fact values must be lists')
    for table in labels.get('expected_tables', []):
        if not isinstance(table, dict) or not isinstance(table.get('headers'), list) or not isinstance(table.get('rows'), list):
            raise ValueError('Expected tables require headers and rows')
        if not table['headers'] or any(not isinstance(row, list) or len(row) != len(table['headers']) for row in table['rows']):
            raise ValueError('Expected table rows must match header width')
    for msg in labels.get('conversation', []):
        if not isinstance(msg, dict) or msg.get('role') not in ('user', 'assistant') or not isinstance(msg.get('content'), str):
            raise ValueError('Conversation entries require role and content')


def run(mode):
    parser = argparse.ArgumentParser(description='RAG evaluation: separate baseline, context and answer metrics')
    parser.add_argument('--dataset', default='evaluation_queries_50.csv')
    parser.add_argument('--annotations', help='Optional JSON labels keyed by CSV id')
    parser.add_argument('--k', type=int, default=5, choices=range(1, 21), metavar='1..20')
    parser.add_argument('--output', default=f'evaluation_{mode}_results.json')
    parser.add_argument('--skip-bertscore', action='store_true')
    parser.add_argument('--delay', type=float, default=2)
    args = parser.parse_args()
    try:
        cases = load_cases(args.dataset, args.annotations)
        if args.delay < 0:
            raise ValueError('delay must be nonnegative')
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    from evaluate_retrieval import evaluate_retrieval
    from evaluate_generation import evaluate_generation, default_scorer
    scorer = None if args.skip_bertscore else default_scorer
    if mode != 'retrieval' and scorer is not None:
        try:
            import bert_score  # Check before making any paid generation calls.
        except ImportError:
            parser.error('Install requirements-evaluation.txt or pass --skip-bertscore')
    retrieval_results, generation_results, combined = [], [], []
    metadata = {'schema_version': 2, 'mode': mode, 'k': args.k,
                'dataset': str(Path(args.dataset).resolve()),
                'annotations': args.annotations, 'bertscore_enabled': scorer is not None and mode != 'retrieval',
                'baseline_version': 'legacy_dense20_merged_075_025_v1'}
    if cases:
        from services.rag_agent_service import RAGAgent
        agent = RAGAgent()
        metadata['collection'] = agent.collection_name
        metadata['generation_model'] = getattr(agent.llm, 'model', None)
    for index, case in enumerate(cases):
        common = {k: case[k] for k in ('id', 'query', 'ground_truth', 'stratum')}
        annotations = case['annotations']
        merged = dict(common)
        if mode != 'generation':
            try:
                result = evaluate_retrieval(agent, case['query'], case['ground_truth'], k=args.k, annotations=annotations)
            except Exception as exc:
                result = {'k': args.k, 'is_error': True, 'error': str(exc)}
            result.update(common)
            retrieval_results.append(result)
            merged.update(result)
            merged['retrieval_error'] = result.get('error')
        if mode != 'retrieval':
            result = evaluate_generation(agent, case['query'], case['ground_truth'], annotations=annotations, scorer=scorer)
            result.update(common)
            generation_results.append(result)
            merged.update(result)
        combined.append(merged)
        print(f'[{index+1}/{len(cases)}] {case["id"]}: {case["query"][:70]}')
        # Save progress without overwriting the historical JSON list schema.
        Path(args.output).write_text(json.dumps(combined, ensure_ascii=False, indent=2, allow_nan=False))
        if args.delay and mode != 'retrieval' and index+1 < len(cases):
            time.sleep(args.delay)
    Path(args.output).write_text(json.dumps(combined, ensure_ascii=False, indent=2, allow_nan=False))
    metadata['summary'] = print_summary(retrieval_results, generation_results)
    Path(args.output).with_suffix('.summary.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False))

