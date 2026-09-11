import pandas as pd
import json
import re
from statistics import mean
from services.rag_agent_service import RAGAgent
from services.vector_service import convert_to_vector
from services.config_service import config

def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.lower().strip()
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'[^\w\s]', '', text)
    return text

def check_answer_in_chunks(ground_truth: str, chunks: list, threshold: float = 0.6) -> tuple:
    gt_normalized = normalize_text(ground_truth)
    gt_tokens = set(gt_normalized.split())
    if not gt_tokens:
        return False, 0.0, ""
    
    best_score = 0.0
    best_chunk = ""
    for chunk in chunks:
        chunk_text = chunk.get("text", "") or chunk.get("content", "") or chunk.get("body", "") or ""
        chunk_normalized = normalize_text(chunk_text)
        chunk_tokens = set(chunk_normalized.split())
        if not chunk_tokens:
            continue
        overlap = len(gt_tokens.intersection(chunk_tokens))
        s = overlap / len(gt_tokens)
        if s > best_score:
            best_score = s
            best_chunk = chunk_text[:200]
    return best_score >= threshold, best_score, best_chunk

def evaluate_retrieval(rag_agent, query: str, ground_truth: str, k: int = 5) -> dict:
    normalized_query = query.lower().strip()
    query_vector = convert_to_vector(normalized_query)
    search_response = rag_agent.qdrant_client.query_points(
        collection_name=rag_agent.collection_name,
        query=query_vector.tolist(),
        limit=20
    )
    results = search_response.points if hasattr(search_response, "points") else search_response
    
    min_dense_score = 0.15
    filtered_results = [doc for doc in results if float(getattr(doc, "score", 0.0) or 0.0) >= min_dense_score]
    ranked_results = rag_agent._rerank_results(normalized_query, filtered_results, top_k=k)
    
    chunks = []
    for final_score, dense_score, keyword_score, doc in ranked_results:
        payload = doc.payload or {}
        text = rag_agent._expand_context(payload, window_size=1)
        chunks.append({
            "text": text,
            "dense_score": dense_score,
            "keyword_score": keyword_score,
            "final_score": final_score,
            "title": payload.get("title") or payload.get("filename") or "N/A"
        })
    
    contained, match_score, matched_text = check_answer_in_chunks(ground_truth, chunks)
    
    return {
        "contained_in_topk": contained,
        "best_match_score": match_score,
        "matched_chunk_preview": matched_text,
        "num_chunks_retrieved": len(chunks),
        "chunks_detail": [
            {
                "rank": i+1,
                "title": c["title"],
                "dense_score": c["dense_score"],
                "keyword_score": c["keyword_score"],
                "final_score": c["final_score"],
                "preview": c["text"][:150]
            }
            for i, c in enumerate(chunks)
        ]
    }

def main():
    df = pd.read_csv("evaluation_queries_50.csv")
    print(f"Loaded {len(df)} evaluation queries from evaluation_queries_50.csv")
    
    rag_agent = RAGAgent()
    
    retrieval_results = []
    
    for idx, row in df.iterrows():
        query = row["query"]
        ground_truth = row["ground_truth"]
        query_id = row["id"]
        stratum = row["stratum"]
        
        print(f"\n[{query_id}/{len(df)}] {stratum} - {query[:60]}...")
        
        ret = evaluate_retrieval(rag_agent, query, ground_truth, k=5)
        ret.update({"id": query_id, "stratum": stratum, "query": query, "ground_truth": ground_truth})
        retrieval_results.append(ret)
        
        print(f"  Retrieval: {'✓' if ret['contained_in_topk'] else '✗'} (match={ret['best_match_score']:.3f})")
    
    # Print retrieval summary
    print("\n" + "="*60)
    print("RETRIEVAL EVALUATION - Precision@5")
    print("="*60)
    
    total = len(retrieval_results)
    correct = sum(1 for r in retrieval_results if r["contained_in_topk"])
    retrieval_acc = correct / total
    
    print(f"Precision@5: {correct}/{total} = {retrieval_acc:.2%}")
    
    print("\nBy Stratum:")
    by_stratum = {}
    for r in retrieval_results:
        s = r["stratum"]
        by_stratum.setdefault(s, {"total": 0, "correct": 0, "scores": []})
        by_stratum[s]["total"] += 1
        by_stratum[s]["scores"].append(r["best_match_score"])
        if r["contained_in_topk"]:
            by_stratum[s]["correct"] += 1
    for s, v in sorted(by_stratum.items()):
        print(f"  {s}: {v['correct']}/{v['total']} = {v['correct']/v['total']:.2%} (avg match: {mean(v['scores']):.3f})")
    
    all_scores = [r["best_match_score"] for r in retrieval_results]
    print(f"\nMatch Score Distribution: min={min(all_scores):.3f}, max={max(all_scores):.3f}, mean={mean(all_scores):.3f}")
    
    # Save
    with open("evaluation_retrieval_results.json", "w", encoding="utf-8") as f:
        json.dump(retrieval_results, f, ensure_ascii=False, indent=2)
    
    print("\n✅ Retrieval results saved to evaluation_retrieval_results.json")

if __name__ == "__main__":
    main()