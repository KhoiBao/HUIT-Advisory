import contextlib
import io
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock

from evaluate import evaluate_retrieval as full_retrieval
from evaluate_retrieval import evaluate_retrieval
from evaluate_generation import evaluate_generation
from evaluation_metrics import fact_checks, table_checks, output_checks, context_checks
from evaluation_runner import summarize, load_cases, print_summary


def fake_agent():
    docs = [types.SimpleNamespace(id=i, score=.8, payload={
        'text': 'unrelated', 'merged_text': 'alpha beta', 'file_id': 'file-a', 'title': 'Document A',
    }) for i in range(1, 4)]
    client = types.SimpleNamespace(query_points=Mock(return_value=types.SimpleNamespace(points=docs)))
    return types.SimpleNamespace(collection_name='test', qdrant_client=client)


def embed(query):
    return types.SimpleNamespace(tolist=lambda: [1.0])


class RetrievalBaselineTests(unittest.TestCase):
    def test_k_restored_and_all_scores_preserved(self):
        result = evaluate_retrieval(fake_agent(), 'alpha beta', 'alpha beta', k=2, embed=embed)
        self.assertEqual(result['num_chunks_retrieved'], 2)
        self.assertEqual(result['k'], 2)
        detail = result['chunks_detail'][0]
        self.assertEqual(detail['keyword_score'], 1)
        self.assertAlmostEqual(detail['final_score'], .75*.8 + .25)
        self.assertEqual(detail['dense_score'], .8)
        self.assertEqual(detail['title'], 'Document A')
        self.assertEqual(detail['text'], 'alpha beta')
        self.assertTrue(result['contained_in_topk'])
        self.assertIsNone(result['precision_at_k'])

    def test_full_script_preserves_original_default_k(self):
        result = full_retrieval(fake_agent(), 'alpha', 'alpha', embed=embed)
        self.assertEqual(result['k'], 8)

    def test_precision_recall_mrr_require_labels(self):
        result = evaluate_retrieval(fake_agent(), 'alpha', 'alpha', k=2, embed=embed,
                                    annotations={'relevant_point_ids': ['2', '3']})
        self.assertEqual(result['precision_at_k'], .5)
        self.assertEqual(result['recall_at_k'], .5)
        self.assertEqual(result['mrr_at_k'], .5)

    def test_bad_k_rejected(self):
        for k in (0, 21):
            with self.assertRaises(ValueError):
                evaluate_retrieval(fake_agent(), 'a', 'a', k=k, embed=embed)

    def test_topk_hit_does_not_imply_context_hit(self):
        baseline = evaluate_retrieval(fake_agent(), 'alpha beta', 'alpha beta', k=1, embed=embed)
        context = context_checks({'context': [{'text': 'unrelated'}], 'top_dense_score': .9,
                                  'truncated': True}, 'alpha beta')
        self.assertTrue(baseline['contained_in_topk'])
        self.assertFalse(context['context_hit'])
        self.assertTrue(context['truncated'])


class GenerationTests(unittest.TestCase):
    def agent(self, fails=False):
        self.evidence = {'context': [{'text': 'Áp dụng năm 2024'}], 'top_dense_score': .9}
        def stream(query, history, on_retrieval=None):
            on_retrieval(self.evidence)
            yield {'type': 'status', 'message': 'Searching'}
            yield {'type': 'delta', 'text': ''}
            yield {'type': 'sources', 'sources': [{'id': 'S1', 'document_id': 'doc-a'}]}
            yield {'type': 'delta', 'text': 'Áp dụng năm 2024 [S1]'}
            if fails:
                raise RuntimeError('provider unavailable')
        return types.SimpleNamespace(stream_response=stream)

    def test_first_delta_clock_and_exact_context_capture(self):
        clock = iter([0, 2, 5]).__next__
        result = evaluate_generation(self.agent(), 'query', 'Áp dụng năm 2024', scorer=lambda *a: 0.0, clock=clock)
        self.assertEqual(result['first_delta_seconds'], 2)
        self.assertEqual(result['latency'], 5)
        self.assertEqual(result['bert_f1'], 0.0)
        self.assertIs(result['context']['chunks'], self.evidence['context'])
        self.assertTrue(result['context']['context_hit'])
        self.assertTrue(result['output_checks']['citation_ids_valid'])

    def test_provider_error_never_scored_and_partial_kept(self):
        scorer = Mock()
        result = evaluate_generation(self.agent(fails=True), 'q', 'g', scorer=scorer)
        scorer.assert_not_called()
        self.assertTrue(result['is_error'])
        self.assertIsNone(result['bert_f1'])
        self.assertIn('2024', result['response'])
        self.assertIsNone(result['facts'])

    def test_scoring_failure_is_separate_from_generation(self):
        result = evaluate_generation(self.agent(), 'q', 'g', scorer=Mock(side_effect=RuntimeError('missing weights')))
        self.assertFalse(result['is_error'])
        self.assertIsNone(result['bert_f1'])
        self.assertEqual(result['scoring_error'], 'missing weights')

    def test_zero_score_in_summary_denominator(self):
        first = evaluate_generation(self.agent(), 'q', 'g', scorer=lambda *a: 0.0)
        second = evaluate_generation(self.agent(), 'q', 'g', scorer=lambda *a: 1.0)
        failed = evaluate_generation(self.agent(True), 'q', 'g', scorer=Mock())
        result = summarize([], [first, second, failed])
        self.assertEqual(result['bert_f1']['mean'], .5)
        self.assertEqual(result['bert_f1']['count'], 2)
        self.assertEqual(result['generation_errors'], 1)


class AccuracyDiagnosticsTests(unittest.TestCase):
    def test_year_cohort_credit_changes_are_visible(self):
        checks = fact_checks('Năm 2025, K16, 4 tín chỉ', 'Năm 2024, K15, 3 tín chỉ')
        for kind in ('years', 'cohorts', 'credits'):
            self.assertFalse(checks[kind]['passed'])
            self.assertTrue(checks[kind]['missing'])
            self.assertTrue(checks[kind]['unexpected'])

    def test_unlabelled_facts_are_unmeasured(self):
        self.assertIsNone(fact_checks('K16', 'Thông tin chung')['cohorts']['passed'])
        self.assertFalse(fact_checks('K16', 'Thông tin chung', {'expected_facts': {'cohorts': []}})['cohorts']['passed'])

    def test_credits_normalized_without_merging_decimal_digits(self):
        self.assertTrue(fact_checks('100 TC, 3,5 tín chỉ', '100 tín chỉ, 3.5 tín chỉ')['credits']['passed'])
        self.assertFalse(fact_checks('35 tín chỉ', '3.5 tín chỉ')['credits']['passed'])

    def test_table_rows_match_course_to_credit_even_when_columns_reordered(self):
        truth = '| Môn | TC |\n| --- | --- |\n| A | 3 |\n| B | 4 |'
        reordered = '| TC | Môn |\n| --- | --- |\n| 4 | B |\n| 3 | A |'
        self.assertEqual(table_checks(reordered, truth)['row_recall'], 1)
        swapped = '| Môn | TC |\n| --- | --- |\n| A | 4 |\n| B | 3 |'
        self.assertEqual(table_checks(swapped, truth)['row_recall'], 0)
        self.assertEqual(table_checks(reordered.replace('| 3 | A |', ''), truth)['row_recall'], .5)

    def test_leakage_and_unknown_citations(self):
        checks = output_checks('but wait, from previous turn file_K16.docx [S9]', [{'id': 'S1'}])
        self.assertEqual(set(checks['leakage_flags']), {'internal_commentary', 'technical_filename'})
        self.assertEqual(checks['unknown_citations'], ['S9'])

    def test_empty_summary_is_valid(self):
        with contextlib.redirect_stdout(io.StringIO()):
            summary = print_summary([], [])
        self.assertIsNone(summary['overall']['bert_f1']['mean'])
        self.assertIsNone(summary['overall']['table_row_recall'])

    def test_old_csv_without_annotations_still_loads(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cases.csv'
            path.write_text('id,stratum,query,ground_truth\n1,test,question,answer\n')
            rows = load_cases(path)
            self.assertEqual(rows[0]['annotations'], {})
            path.write_text('id,query,ground_truth\n1,q,a\n1,q,a\n')
            with self.assertRaises(ValueError):
                load_cases(path)


if __name__ == '__main__':
    unittest.main()
