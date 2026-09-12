"""Measure the real RAG pipeline without writing chat history or Qdrant data.

Run from server/: nix develop -c python measure_chat_latency.py --query '...'
This calls the configured Gemini model and consumes API quota.
"""
import argparse
import json
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--query', required=True)
    args = parser.parse_args()
    setup = time.perf_counter()
    from qdrant_client import QdrantClient
    from services import rag_agent_service as rag
    from services.config_service import config
    from services.gemini_service import GeminiLLM

    # Avoid RAGAgent.__init__: it may create a missing collection.
    agent = rag.RAGAgent.__new__(rag.RAGAgent)
    agent.collection_name = config['collection_name']
    agent.qdrant_client = QdrantClient(url=config['url'], api_key=config['api_key'], timeout=30)
    agent.llm = GeminiLLM()
    agent._log_unanswered = lambda _: None
    metrics = {'setup_seconds': time.perf_counter() - setup}
    started = time.perf_counter()

    def mark(name):
        metrics[name] = time.perf_counter() - started
        print(json.dumps({name: round(metrics[name], 3)}), flush=True)

    def timed(name, fn):
        def call(*a, **kw):
            before = time.perf_counter()
            try:
                return fn(*a, **kw)
            finally:
                metrics[name + '_seconds'] = metrics.get(name + '_seconds', 0) + time.perf_counter() - before
                metrics[name + '_calls'] = metrics.get(name + '_calls', 0) + 1
        return call

    provider = agent.llm.stream_answer

    def measured_provider(*a, **kw):
        mark('provider_start_seconds')
        try:
            for part in provider(*a, **kw):
                if part and 'provider_first_text_seconds' not in metrics:
                    mark('provider_first_text_seconds')
                yield part
        finally:
            mark('provider_end_seconds')

    agent.llm.stream_answer = measured_provider
    agent.qdrant_client.query_points = timed('qdrant_query', agent.qdrant_client.query_points)
    agent.qdrant_client.scroll = timed('qdrant_scroll', agent.qdrant_client.scroll)
    try:
        with patch.object(rag, 'convert_to_vector', timed('embedding', rag.convert_to_vector)):
            for event in agent.stream_response(args.query, [], on_retrieval=lambda _: mark('retrieval_end_seconds')):
                if event['type'] == 'delta' and event.get('text'):
                    if 'public_first_delta_seconds' not in metrics:
                        mark('public_first_delta_seconds')
                    metrics['answer_characters'] = metrics.get('answer_characters', 0) + len(event['text'])
    except Exception as exc:
        # Do not print exception strings that may contain URLs, keys or payloads.
        metrics['error_type'] = type(exc).__name__
        metrics['error_code'] = getattr(exc, 'code', getattr(exc, 'status_code', None))
        if isinstance(exc, RuntimeError) and str(exc).startswith('Generation did not finish normally: '):
            metrics['generation_finish_reason'] = str(exc).split(': ', 1)[1]
    finally:
        metrics['total_seconds'] = time.perf_counter() - started
        if 'public_first_delta_seconds' in metrics and 'provider_first_text_seconds' in metrics:
            metrics['first_text_to_public_seconds'] = metrics['public_first_delta_seconds'] - metrics['provider_first_text_seconds']
            metrics['provider_wait_for_text_seconds'] = metrics['provider_first_text_seconds'] - metrics['provider_start_seconds']
        print(json.dumps(metrics, indent=2), flush=True)
        agent.qdrant_client.close()
    if 'error_type' in metrics:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
