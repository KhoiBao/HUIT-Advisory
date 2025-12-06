from sentence_transformers import SentenceTransformer
from typing import List, Union
import logging
import numpy as np

logging.basicConfig(level=logging.INFO)

# Khởi tạo mô hình
model = SentenceTransformer('sentence-transformers/distiluse-base-multilingual-cased-v1')

# Model metadata
MODEL_NAME = 'distiluse-base-multilingual-cased-v1'
EMBEDDING_DIMENSION = 512

def convert_to_vector(message: str) -> np.ndarray:
    """
    Convert single text to vector embedding
    
    Args:
        message: Text to convert
    
    Returns:
        numpy array of embeddings
    """
    # Chuyển đổi message thành tensor
    embeddings = model.encode(message)
    
    # Kiểm tra kích thước của embeddings
    if embeddings.ndim == 1:
        vector = embeddings  # Nếu chỉ có một chiều, sử dụng trực tiếp
    else:
        # Lấy vector trung bình từ các embeddings
        vector = embeddings.mean(axis=1).squeeze()
    
    return vector


def convert_to_vectors_batch(
    texts: List[str], 
    batch_size: int = 32,
    show_progress: bool = True
) -> List[List[float]]:
    """
    Convert multiple texts to vector embeddings in batches
    MUCH FASTER than calling convert_to_vector() in a loop
    
    Args:
        texts: List of texts to convert
        batch_size: Number of texts to process per batch (default: 32)
        show_progress: Whether to log progress
    
    Returns:
        List of embedding vectors as lists
    
    Example:
        texts = ["Hello", "World", "Test"]
        vectors = convert_to_vectors_batch(texts, batch_size=32)
        # Returns [[0.1, 0.2, ...], [0.3, 0.4, ...], [0.5, 0.6, ...]]
    """
    if not texts:
        return []
    
    all_vectors = []
    total_batches = (len(texts) + batch_size - 1) // batch_size
    
    logging.info(f"🔢 Generating embeddings for {len(texts)} texts in {total_batches} batch(es)...")
    
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        
        # Batch encoding (model handles batching internally for efficiency)
        vectors = model.encode(batch, batch_size=len(batch), show_progress_bar=False)
        
        # Convert to list format
        all_vectors.extend(vectors.tolist())
        
        if show_progress:
            batch_num = i // batch_size + 1
            logging.info(f"  ✓ Batch {batch_num}/{total_batches}: {len(batch)} embeddings generated")
    
    logging.info(f"✅ Total embeddings generated: {len(all_vectors)}")
    return all_vectors
