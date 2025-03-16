from sentence_transformers import SentenceTransformer

# Khởi tạo mô hình
model = SentenceTransformer('sentence-transformers/distiluse-base-multilingual-cased-v1')

def convert_to_vector(message):
    # Chuyển đổi message thành tensor
    embeddings = model.encode(message)
    
    # Kiểm tra kích thước của embeddings
    if embeddings.ndim == 1:
        vector = embeddings  # Nếu chỉ có một chiều, sử dụng trực tiếp
    else:
        # Lấy vector trung bình từ các embeddings
        vector = embeddings.mean(axis=1).squeeze().numpy()
    
    return vector
