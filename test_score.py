import json

with open("evaluation_results.json", "r", encoding="utf-8") as f:
    data = json.load(f)

bert_f1_scores = [item["bert_f1"] for item in data]
avg_bert_f1 = sum(bert_f1_scores) / len(bert_f1_scores)
print(f"🔎 BERT F1 trung bình: {avg_bert_f1:.3f}")
latencies = [item["latency"] for item in data]
avg_latency = sum(latencies) / len(latencies)
print(f"⚡ Độ trễ trung bình: {avg_latency:.2f} giây")

import matplotlib.pyplot as plt

plt.figure(figsize=(10, 5))
plt.plot(bert_f1_scores, marker='o', label="BERT F1")
plt.axhline(avg_bert_f1, color='red', linestyle='--', label="Trung bình")
plt.title("Biểu đồ điểm BERT F1 theo từng câu hỏi")
plt.xlabel("Câu hỏi #")
plt.ylabel("BERT F1 Score")
plt.legend()
plt.grid(True)
plt.show()
