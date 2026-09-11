import pandas as pd
import time
import json
from statistics import mean
from bert_score import score
from services.rag_agent_service import RAGAgent

def evaluate_generation(rag_agent, query: str, ground_truth: str) -> dict:
    conversation = []
    start_time = time.time()
    try:
        response = rag_agent.generate_response(query, conversation)
    except Exception as e:
        response = f"Error: {str(e)}"
    latency = time.time() - start_time
    
    # Skip BERTScore for error responses (e.g., 429 quota exhausted)
    if response.startswith("Error:"):
        f1_score = 0.0
        is_error = True
    else:
        P, R, F1 = score([response], [ground_truth], lang="vi")
        f1_score = F1[0].item()
        is_error = False
    
    return {
        "response": response,
        "latency": latency,
        "bert_f1": f1_score,
        "is_error": is_error
    }

def main():
    df = pd.read_csv("evaluation_queries_50.csv")
    print(f"Loaded {len(df)} evaluation queries from evaluation_queries_50.csv")
    
    rag_agent = RAGAgent()
    
    generation_results = []
    
    for idx, row in df.iterrows():
        query = row["query"]
        ground_truth = row["ground_truth"]
        query_id = row["id"]
        stratum = row["stratum"]
        
        print(f"\n[{query_id}/{len(df)}] {stratum} - {query[:60]}...")
        
        gen = evaluate_generation(rag_agent, query, ground_truth)
        gen.update({"id": query_id, "stratum": stratum, "query": query, "ground_truth": ground_truth})
        generation_results.append(gen)
        
        status = "ERROR" if gen["is_error"] else f"BERT_F1={gen['bert_f1']:.3f}"
        print(f"  Generation: {status}, Latency={gen['latency']:.2f}s")
        
        time.sleep(2)
    
    # Print generation summary
    print("\n" + "="*60)
    print("GENERATION EVALUATION - BERTScore-F1")
    print("="*60)
    
    total = len(generation_results)
    valid_gen = [r for r in generation_results if not r["is_error"]]
    error_count = total - len(valid_gen)
    
    avg_bert_f1 = mean(r["bert_f1"] for r in valid_gen) if valid_gen else 0.0
    avg_latency = mean(r["latency"] for r in generation_results)
    
    print(f"BERTScore-F1: {avg_bert_f1:.3f} ({len(valid_gen)}/{total} valid)")
    print(f"Avg Latency:  {avg_latency:.2f}s")
    if error_count > 0:
        print(f"Errors:       {error_count}")
    
    print("\nBy Stratum:")
    by_stratum = {}
    for r in generation_results:
        s = r["stratum"]
        by_stratum.setdefault(s, {"scores": [], "latencies": [], "errors": 0})
        by_stratum[s]["scores"].append(r["bert_f1"])
        by_stratum[s]["latencies"].append(r["latency"])
        if r["is_error"]:
            by_stratum[s]["errors"] += 1
    
    for s, v in sorted(by_stratum.items()):
        valid_scores = [sc for sc in v["scores"] if sc > 0.0]
        avg_f1 = mean(valid_scores) if valid_scores else 0.0
        print(f"  {s}: BERT F1={avg_f1:.3f} ({len(valid_scores)}/{len(v['scores'])} valid, {v['errors']} errors), Latency={mean(v['latencies']):.2f}s")
    
    # BERTScore distribution
    all_valid_scores = [r["bert_f1"] for r in valid_gen]
    if all_valid_scores:
        print(f"\nBERTScore Distribution: min={min(all_valid_scores):.3f}, max={max(all_valid_scores):.3f}, mean={mean(all_valid_scores):.3f}")
    
    # Save
    with open("evaluation_generation_results.json", "w", encoding="utf-8") as f:
        json.dump(generation_results, f, ensure_ascii=False, indent=2)
    
    print("\n✅ Generation results saved to evaluation_generation_results.json")

if __name__ == "__main__":
    main()