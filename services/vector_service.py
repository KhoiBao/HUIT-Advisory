from transformers import AutoTokenizer, AutoModel
import torch

# Khởi tạo mô hình và tokenizer
tokenizer = AutoTokenizer.from_pretrained("sentence-transformers/all-MiniLM-L6-v2")
model = AutoModel.from_pretrained("sentence-transformers/all-MiniLM-L6-v2")

def convert_to_vector(message):
    # Chuyển đổi message thành tensor
    inputs = tokenizer(message, return_tensors='pt', padding=True, truncation=True)
    
    # Lấy vector từ mô hình
    with torch.no_grad():
        outputs = model(**inputs)
    
    # Lấy vector trung bình từ các embeddings
    vector = outputs.last_hidden_state.mean(dim=1).squeeze().numpy()
    
    return vector
