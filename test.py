import pandas as pd
import time
import json
import datetime
import matplotlib.pyplot as plt
from statistics import mean
from bert_score import score  # Cài đặt bằng: pip install bert-score
from services.rag_agent_service import RAGAgent

# Đọc dữ liệu từ file CSV (đảm bảo file evaluation_data.csv có cột "question" và "answer")
data = pd.read_csv("evaluation_data.csv")

# Khởi tạo RAG Agent
rag_agent = RAGAgent()

results = []
bert_scores = []

# Lặp qua các test query
for index, row in data.iterrows():
    question = row["question"]
    ground_truth = row["answer"]

    # Reset conversation cho từng truy vấn (hoặc có thể tích lũy nếu muốn theo lịch sử)
    conversation = []
    start_time = time.time()
    try:
        # Gọi hệ thống RAG Agent để sinh đáp án
        response = rag_agent.generate_response(question, conversation)
    except Exception as e:
        response = f"Error: {str(e)}"
    latency = time.time() - start_time

    # Tính BERTScore (F1)
    P, R, F1 = score([response], [ground_truth], lang="vi")
    f1_score = F1[0].item()  # Lấy điểm F1 cho câu trả lời
    bert_scores.append(f1_score)

    result = {
        "question": question,
        "ground_truth": ground_truth,
        "response": response,
        "latency": latency,
        "bert_f1": f1_score
    }
    results.append(result)
    
    print(f"\nQuestion: {question}")
    print(f"Reference: {ground_truth}")
    print(f"Response: {response}")
    print(f"Latency: {latency:.2f} sec, BERT F1 Score: {f1_score:.3f}\n")
    
    # Sleep 60 giây sau mỗi truy vấn để tránh quá tải API (có thể điều chỉnh nếu cần)
    time.sleep(40)

# Lưu kết quả đánh giá vào file JSON để tham khảo sau này
with open("evaluation_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

# Vẽ biểu đồ điểm BERT F1 theo số thứ tự truy vấn
plt.figure(figsize=(10, 6))
plt.plot(range(1, len(bert_scores) + 1), bert_scores, marker='o', linestyle='-', color='blue')
plt.title("BERT F1 Score for RAG Agent Responses")
plt.xlabel("Test Query Number")
plt.ylabel("BERT F1 Score")
plt.grid(True)
plt.xticks(range(1, len(bert_scores) + 1))
plt.savefig("evaluation_scores.png")
plt.show()

print("Average BERT F1 Score:", mean(bert_scores))
