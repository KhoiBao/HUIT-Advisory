from sentence_transformers import SentenceTransformer

# Khởi tạo mô hình
model = SentenceTransformer('sentence-transformers/distiluse-base-multilingual-cased-v1')

def convert_to_vector(message):
    # Chuyển đổi message thành tensor
    embeddings = model.encode(message)
    
    # Lấy vector trung bình từ các embeddings
    vector = embeddings.mean(dim=1).squeeze().numpy()
    
    return vector
