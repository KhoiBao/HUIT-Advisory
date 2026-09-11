from sentence_transformers import SentenceTransformer
from typing import List, Union
import logging
import numpy as np

logging.basicConfig(level=logging.INFO)

# Khởi tạo mô hình embedding dùng chung cho cả indexing và query.
MODEL_NAME = 'intfloat/multilingual-e5-base'
model = SentenceTransformer(MODEL_NAME)

# Model metadata
EMBEDDING_DIMENSION = 768
QUERY_PREFIX = 'query: '
PASSAGE_PREFIX = 'passage: '


def split_embedding_text(text: str, prefix: str = '', max_chars: int = 5000) -> List[str]:
    """Split original text using tokenizer offsets, never silently truncate it.

    Payload keeps original whitespace/table rows; prefix is embedded with each
    child but stored separately. Oversized rows split into ordered children.
    """
    tokenizer = model.tokenizer
    special = tokenizer.num_special_tokens_to_add(pair=False)
    prefix_count = len(tokenizer.encode(prefix, add_special_tokens=False))
    capacity = max(8, model.max_seq_length - special - prefix_count - 4)
    if prefix_count + special + 8 > model.max_seq_length:
        raise ValueError('Embedding title is too long')
    chunks = []
    start = 0
    while start < len(text):
        # Bound tokenizer work per child instead of repeatedly tokenizing the
        # entire remaining document (quadratic on large uploads).
        remaining = text[start:start + max_chars]
        encoded = tokenizer(remaining, add_special_tokens=False, return_offsets_mapping=True)
        offsets = encoded['offset_mapping']
        if not offsets:
            if remaining.strip():
                chunks.append(remaining)
            break
        end = min(len(remaining), max_chars)
        if len(offsets) > capacity:
            end = min(end, offsets[capacity][0])
        end = max(1, end)
        if end < len(remaining):
            boundary = remaining.rfind('\n', end // 2, end)
            if boundary >= 0:
                end = boundary + 1
        part = remaining[:end]
        if part.strip():
            # Token boundaries can change when prefix and text are concatenated.
            while len(tokenizer.encode(prefix + part, add_special_tokens=True)) > model.max_seq_length:
                end = max(1, end - max(1, end // 10))
                part = remaining[:end]
            chunks.append(part)
        start += end
    return chunks

def convert_to_vector(message: str, *, is_query: bool = True) -> np.ndarray:
    """
    Convert single text to vector embedding
    
    Args:
        message: Text to convert
    
    Returns:
        numpy array of embeddings
    """
    # Chuyển đổi message thành tensor
    prefix = QUERY_PREFIX if is_query else PASSAGE_PREFIX
    embeddings = model.encode(prefix + message)
    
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
    show_progress: bool = True,
    *,
    prefix: str = PASSAGE_PREFIX,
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
        vectors = model.encode(
            [prefix + text for text in batch],
            batch_size=len(batch), show_progress_bar=False
        )
        
        # Convert to list format
        all_vectors.extend(vectors.tolist())
        
        if show_progress:
            batch_num = i // batch_size + 1
            logging.info(f"  ✓ Batch {batch_num}/{total_batches}: {len(batch)} embeddings generated")
    
    logging.info(f"✅ Total embeddings generated: {len(all_vectors)}")
    return all_vectors
