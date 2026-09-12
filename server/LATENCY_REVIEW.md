# Chat latency measurements

Run the live measurement from `server/` with `make test-gemini`.
Override the question and process deadline as needed:

```sh
make test-gemini GEMINI_TEST_QUERY="Ngành TTNT có những học phần nào?" GEMINI_TEST_TIMEOUT=90s
```

This uses API quota. For offline tests use `make test-chat`.

Measured on 2026-09-12 with `measure_chat_latency.py`, using the current E5
embedding, configured Qdrant collection and `gemini-3.5-flash`.
Query: `Ngành công nghệ thông tin có môn học tiên quyết nào?`
Both requests used empty conversation history. These are two diagnostic samples,
not a benchmark or reproduction of the user's browser session.

| Stage (seconds) | Run 1 | Run 2 |
| --- | ---: | ---: |
| Embedding | 0.188 | 0.112 |
| Qdrant queries (2 calls) | 1.286 | 1.524 |
| Qdrant scroll (6 calls) | 1.791 | 1.844 |
| Total retrieval | 3.277 | 3.486 |
| Provider invocation to first answer text | 13.925 | 14.250 |
| First provider text to public delta | 0.0007 | 0.0616 |
| Request start to first public delta | 17.203 | 17.799 |
| Total until termination | 17.667 | 18.215 |

Setup/model loading took 9.386/9.736 seconds and is excluded from request timing.
The script directly exercises the backend pipeline; HTTP/proxy/browser rendering
time is excluded. Qdrant returned HTTP 200. No 429 was observed in these runs.

Both streams terminated with RuntimeError after partial text. Run 2 explicitly
reported `FinishReason.MAX_TOKENS`; run 1 did not record the finish reason.
Provider usage reported 14,387 prompt tokens. The measured bottleneck was waiting
for the provider's first answer text, rather than AnswerGuard buffering. These
timings alone cannot distinguish provider compute from network/service waiting.

Two offline reproduction tests were added to `tests/test_chat_pipeline.py`:

- A single sentence without a following sentence/newline remains buffered until EOF.
- Context expansion still runs for another candidate after the budget is exhausted.

All 20 pipeline tests passed. The reproduction tests document current behavior;
they do not mean these latency issues have been fixed. Production behavior was
not changed as part of this measurement task.

Repeat from `server/` (uses Gemini quota; no chat history or Qdrant writes):

```sh
nix develop -c python -m unittest discover -s tests -p test_chat_pipeline.py
nix develop -c timeout 90s python -u measure_chat_latency.py \
  --query 'Ngành công nghệ thông tin có môn học tiên quyết nào?'
```

The diagnostic prints timings and a final JSON report. Generation errors produce
exit code 1; the external 90-second deadline produces exit code 124 and may leave
only intermediate timing output.

## After context and thinking changes

Same query, empty history, two additional live requests on 2026-09-12:

| Stage (seconds) | Run 1 | Run 2 |
| --- | ---: | ---: |
| Total retrieval | 2.846 | 2.656 |
| Provider invocation to first answer text | 2.039 | 1.824 |
| First provider text to public delta | 0.387 | 0.197 |
| Request start to first public delta | 5.272 | 4.678 |
| Total until completion | 7.331 | 6.922 |

Both completed without generation errors. Prompt usage fell from 14,387 to 7,884
tokens. Requests used two query calls and five scroll calls. Run 2 reported 4,077
cached prompt tokens, so the two timings are not a controlled cold-cache benchmark.
Setup (10.670/10.487 seconds) and browser rendering remain excluded.

Changes: pinned google-genai 1.55.0, Gemini 3 thinking level low, ordinary-query
context budget 12,000 characters (24,000 for whole-program/comparison requests),
deduplicated parent blocks and no expansion after budget exhaustion. An explicit
CHAT_CONTEXT_MAX_CHARS overrides the adaptive defaults. Provider-default thinking
can be restored with GEMINI_THINKING_LEVEL=default.

All 37 backend tests passed after the changes, including low/default thinking and
stopping context expansion. The prior expansion reproduction now asserts the fix.
The AnswerGuard buffering reproduction remains unchanged. These runs establish
latency/completion improvement, not academic factual accuracy: a labelled quality
evaluation across programs, cohorts and table questions is still needed.
