"""Full evaluation: preserve the retrieval baseline and report new checks separately."""
from evaluation_metrics import normalize_text, check_answer_in_chunks
import evaluate_retrieval as retrieval_evaluation
from evaluate_generation import evaluate_generation
from evaluation_runner import print_summary


def evaluate_retrieval(rag_agent, query: str, ground_truth: str, k: int = 8, **kwargs) -> dict:
    """Keep the original public function and default k=8 for existing callers."""
    return retrieval_evaluation.evaluate_retrieval(rag_agent, query, ground_truth, k=k, **kwargs)


def main():
    from evaluation_runner import run
    run('full')


if __name__ == '__main__':
    main()
