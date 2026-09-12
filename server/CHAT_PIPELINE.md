# Chat streaming and retrieval

The JSON `/api/chat` endpoint remains supported. `/api/chat/stream` is a POST
endpoint consumed with `fetch`, credentials included, and an SSE response body.
Events are JSON in `data:` frames: `status`, `delta`, `sources`, `done`, `error`.
Source metadata (including titles and document IDs) is sent through `sources`
and retained in client history, but is not rendered in either chat interface.
Public answer text omits citation markers; the client also hides markers in cached answers.
Only `delta.text` is answer text. `done.feedback` is authoritative feedback state.
EOF without `done` is an interrupted answer. Do not automatically retry a POST.

Both the full chat page and widget use `ChatStreamService` with a shared display
queue (two Unicode code points every 50 ms), while
network reception continues. Completion waits for the display queue; abort stops
pending display updates. The client displays “Đang suy nghĩ…” for server statuses. Empty reply bubbles
and source lists are hidden, including source lists from cached conversations.
They render sanitized Markdown from raw text and ignore cached HTML. Provider text is buffered to line
or sentence boundaries for output checks. Thought parts are excluded. These
checks remove known internal-commentary patterns; they cannot guarantee that a
model will never generate an unsupported claim or an unrecognized meta sentence.

## State and deployment

Redis is required, as it was for Flask sessions. Flask session contains an opaque
`chat_state_id`. Conversation and feedback state live under a separate
`chatbot:conversation:` Redis key with a 24-hour idle TTL. Existing history and
feedback migrate once on first access. Streaming generators never modify cookies.
Only a fully generated response is committed; provider errors/disconnects before
completion leave history and feedback unchanged. Reset invalidates an in-flight
turn. A second simultaneous turn in the same conversation receives HTTP 409.

Deploy server before the client. Restart the server after changing Python code.
Docker, Procfile and `make app-run` use gthread workers. At any reverse proxy,
disable buffering for `/api/chat/stream` and allow a response/read timeout above
the provider timeout (120 seconds). The route sends `X-Accel-Buffering: no` and
`Cache-Control: no-cache, no-transform`. Verify through the actual proxy with
`curl -N`; proxy configuration is external to this repository.

The request-duration metric for a stream now runs until the response iterator
closes, rather than stopping at response-header creation. Logs include retrieval
time, context size, truncation, first answer delta and stream duration. A streaming
error after headers retains HTTP 200; clients must inspect the `error` event.

Configuration:

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `GEMINI_MODEL` | `gemini-3.5-flash` | Existing provider model, now configurable |
| `GEMINI_THINKING_LEVEL` | `low` | Gemini 3 only: `low`, `high`, or `default` to omit the override |
| `CHAT_MAX_OUTPUT_TOKENS` | `4096` | Generation limit; abnormal finish is reported as interruption |
| `CHAT_CONTEXT_MAX_CHARS` | `12000` / `24000` | Evidence character budget: ordinary queries / whole-program or comparison queries. Explicit override applies to both. |

Install the pinned `google-genai==1.55.0` before restarting the server; the previous
1.5.0 SDK cannot serialize `thinking_level`. `nix develop` installs requirements
when their hash changes. Context expansion stops when its budget is exhausted;
complete section/table text remains preferred when it fits. Truncation is still
reported to generation. Lower context and thinking may affect answer quality;
validate representative academic questions before treating latency gains as a
quality improvement. Thinking control follows the [Gemini guide](https://ai.google.dev/gemini-api/docs/generate-content/thinking).

Embeddings use `intfloat/multilingual-e5-base` (768 dimensions). Indexing uses
the `passage: ` prefix and queries use `query: `; both must be applied by the
same vector service. Existing collections created with the previous 512
dimensional model are incompatible. Rebuild into a new candidate collection
from the original files, evaluate it, then switch the configured collection.

Retrieval still completes before the first answer text. Progress events make this
phase visible. Streaming improves time to visible text, not necessarily total
model generation time. Frontend cancellation closes its request; the synchronous
provider call may take until its next yield/timeout to release the worker.

## Evidence and indexing

There is one embedding per request. Queries with explicit metadata constraints
may perform a second, filtered Qdrant search using that same embedding. Known
conflicting metadata is excluded; legacy records with absent fields remain marked
unverified. No year-to-cohort conversion is performed. Limited follow-up resolution
uses prior user words only; it is deterministic, not a general dialogue resolver.
The chat collection remains the server's configured collection, independent of
which collection the admin selected for an upload.

Matched content is retained before neighbor expansion. New sections contain
`section_id`, `parent_section_id`, child order, and one stored `section_text`.
Complete section/table text is preferred when it fits the context budget. Whole
curriculum queries expand one selected document version unless comparison is
explicitly requested; evidence limits are explicit in the prompt. Comparison
still depends on retrieving the relevant versions within the candidate budget.

DOCX heading styles and table columns are preserved. Plain numbered headings are
recognized, but numbered table rows are not sections. Text before the first
heading is retained. Each vector input fits the embedding tokenizer limit;
long sections and full-mode documents use multiple child vectors. Full mode now
means one logical document context, not one vector. Scanned PDF OCR and complex
merged-cell table semantics are not implemented.

Supply verified metadata on upload: `program` (`CNTT`, `ATTT`, `KHDL`, `TTNT`),
`curriculum_year`, `cohort` (`K16` format), `issued_date` (`YYYY-MM-DD`), `version`.
Leave uncertain fields blank. Dates in filenames are never treated as curriculum
years. Collection indexes for these fields are created on upload.

Old payloads are readable, but text already lost during parsing or truncated
during embedding cannot be repaired at query time. Rebuild from original files
into a candidate collection, evaluate it, then switch configuration deliberately.
Original uploads were temporary; provide the original files for this rebuild.

Example manifest (paths relative to the manifest):

```json
[
  {
    "path": "originals/curriculum.docx",
    "parsing_mode": "structured",
    "metadata": {
      "title": "Chương trình Công nghệ thông tin",
      "program": "CNTT",
      "curriculum_year": 2024,
      "version": "verified-version"
    }
  }
]
```

From the server environment:

```sh
python reindex_documents.py --manifest manifest.json --collection HUIT_CANDIDATE_V2
# After reviewing the dry run, explicitly write the new candidate:
python reindex_documents.py --manifest manifest.json --collection HUIT_CANDIDATE_V2 --write
```

The script refuses to write to the active or any existing collection. A failed
upload may leave a partial candidate; the active collection remains untouched.

## Validation

```sh
# From server/ (uses existing Nix environment):
make test-chat
# From client/:
npm run test:stream
npm run build -- --configuration development
```

Backend regressions use real Qdrant in memory and Flask routes, fake embeddings,
provider streams and Redis state. No cloud writes or generation charges occur.
Frontend stream tests cover fragmented UTF-8, early deltas, missing completion,
error events and cancellation propagation. Browser/proxy acceptance remains a
separate deployment check.

`evaluate_retrieval.py` preserves the legacy retrieval baseline. Generation
evaluation captures the final production context from the same streamed turn
and reports its checks separately. Lexical hit rate is distinct from labelled
Precision@k. See [EVALUATION.md](EVALUATION.md) for commands, optional labels,
timing definitions and limitations. Historical BERT/lexical scores are not proof
of factual correctness.
