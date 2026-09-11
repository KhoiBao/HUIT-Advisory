# RAG evaluation

Run from `server/` with the server Python environment active:

```sh
python -m pip install -r requirements-evaluation.txt
python evaluate.py --dataset evaluation_queries_50.csv --k 5
python evaluate_retrieval.py --dataset evaluation_queries_50.csv --k 8
python evaluate_generation.py --dataset evaluation_queries_50.csv --skip-bertscore
```

Generation commands call the configured provider and collection. BERTScore may
download model weights. `--skip-bertscore` skips that scorer while retaining other
checks. Offline regression tests require no provider calls:

```sh
python3 -m unittest discover -s tests -p test_evaluation.py -v
# Equivalent Make target:
make test-evaluation
```

The server `Makefile` also provides `eval-retrieval`, `eval-generation` and
`eval-full`. Override the dataset, labels, output and k without editing files:

```sh
make eval-retrieval EVAL_DATASET=cases.csv EVAL_ANNOTATIONS=labels.json EVAL_K=8
make eval-full EVAL_DATASET=cases.csv EVAL_OUTPUT=run.json EVAL_DELAY=0
```

Generation targets skip BERTScore by default. Install
`requirements-evaluation.txt` and set `EVAL_BERTSCORE=` to enable it:

```sh
make eval-full EVAL_BERTSCORE=
```

## Baseline and production context

The legacy retrieval baseline retains dense top 20, score filtering at 0.15,
`merged_text` preference and reranking with 0.75 dense + 0.25 keyword overlap.
It reports the top k chunks and their scores. The public wrapper in `evaluate.py`
retains its original default k=8; CLI runs default to k=5 and record the value.
Compare historical results using the same k, embedding model and corpus.

Generation uses the current streaming pipeline. An observer captures the exact
retrieval result from that turn, avoiding a separate retrieval for context scoring.
The report includes context text, constraints and truncation. Baseline results
and production context results are separate because their retrieval behavior can
differ, especially for follow-up questions.

| Metric | Meaning and limits |
| --- | --- |
| Baseline/context lexical hit | At least 60% of distinct normalized ground-truth words occur in one chunk. This is a lexical proxy, not factual correctness. |
| Precision@k | Relevant returned chunks divided by k. Requires point or document labels; missing slots count against precision. |
| Recall@k | Unique relevant labels retrieved divided by all expected labels. Multiple chunks from one document count once for document recall. |
| MRR@k | Reciprocal rank of the first relevant chunk. Requires labels. |
| BERT F1 | Vietnamese semantic similarity to the reference; a valid zero remains in the average. |
| Fact checks | Compare sets of years, cohorts and credit values. They cannot verify which fact belongs to which course. |
| Table row recall | Fraction of reference rows present with values attached to the correct columns. Reordered columns are accepted; extra rows are not penalized. |
| Output checks | Flag known commentary/filename patterns and citation IDs absent from returned sources. Valid IDs do not prove a source supports the claim. |
| `first_delta_seconds` | Seconds from starting the server generator until its first nonempty answer delta, including retrieval and output buffering. Excludes HTTP transport and browser rendering. |
| `latency` | Seconds until the answer stream completes or fails, excluding BERTScore computation. |

Summary reports include mean, p50, p95 and sample count where applicable, overall
and by CSV `stratum`. Missing labels produce unmeasured values (`null`). Generation
errors retain partial output but are excluded from answer-quality averages;
scorer failures are reported separately. There is no combined quality score.

## Dataset and optional labels

Existing CSV files with `id,query,ground_truth` remain supported. Add `stratum`
to group cases, for example `table`, `follow_up` or `no_answer`. IDs must be unique.
Pass `--annotations labels.json` for a JSON object keyed by CSV ID. Example below
uses synthetic document IDs and reference facts; replace them with verified labels:

```json
{
  "1": {
    "relevant_document_ids": ["verified-file-id"],
    "expected_facts": {"years": [2024], "cohorts": [], "credits": [3]},
    "expected_tables": [
      {"headers": ["Môn", "TC"], "rows": [["Môn mẫu", "3"]]}
    ],
    "required_patterns": ["Môn mẫu"],
    "forbidden_patterns": ["but wait"],
    "conversation": [
      {"role": "user", "content": "Tôi đang hỏi chương trình năm 2024."},
      {"role": "assistant", "content": "Bạn muốn xem phần nào?"}
    ]
  }
}
```

`relevant_point_ids` takes precedence over `relevant_document_ids` if both exist.
Without explicit fact labels, expected facts are extracted from ground truth;
an absent fact is unmeasured. An explicit empty list, such as `cohorts: []`, checks
that the answer introduces no cohort. Tables default to Markdown tables extracted
from the reference. Required/forbidden patterns are case-insensitive regex checks.

Results remain a JSON list at `--output` (default `evaluation_full_results.json`
for the full script), saved after each completed case. A neighboring
`*.summary.json` records configuration and aggregates. Use different output paths
for each experiment. Reports contain questions, reference answers and retrieved
text, so treat them like the underlying dataset.

These diagnostics supplement human review of source support, complete tables and
year/cohort relationships. Offline tests validate evaluator behavior; they do not
establish live model accuracy or browser streaming performance.
