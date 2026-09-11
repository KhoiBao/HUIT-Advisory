import logging
import hashlib
import requests
from bs4 import BeautifulSoup
import numpy as np
from qdrant_client import QdrantClient
from services.vector_service import convert_to_vector, EMBEDDING_DIMENSION
import time

def insert_from_url(url: str, qdrant_client: QdrantClient, collection_name: str, query_selector: str, title: str) -> bool:
    """
    Trích xuất nội dung văn bản từ URL, chuyển đổi nội dung thành vector và upsert
    tài liệu vào collection của Qdrant.

    Args:
        url (str): URL cần lấy dữ liệu.
        qdrant_client (QdrantClient): Đối tượng kết nối tới Qdrant.
        collection_name (str): Tên collection trong Qdrant.

    Returns:
        bool: True nếu upsert thành công, ngược lại False.
    """
    # Lấy dữ liệu từ URL
    time.sleep(1)
    try:
        response = requests.get(url)
        response.raise_for_status()
    except requests.RequestException as e:
        logging.error(f"Lỗi khi lấy dữ liệu từ URL {url}: {e}")
        return False

    # Xử lý HTML với BeautifulSoup
    soup = BeautifulSoup(response.text, 'html.parser')
    if not title or title == '':
        alt_title = soup.select_one('.title.pdTitle')
        if alt_title:
            title = alt_title.get_text(strip=True)
        else:
            logging.error(f"Title >> Lỗi khi lấy dữ liệu từ URL {url}")
            return False
    # Lấy khối theo query_selector
    selected_block = soup.select_one(query_selector) if query_selector else None
    if query_selector and selected_block:
        paragraphs = selected_block.find_all(['h1', 'h2', 'h3', 'p'])
    else:
        paragraphs = soup.find_all(['h1', 'h2', 'h3', 'p'])
    content_text = "\n".join(tag.get_text(strip=True) for tag in paragraphs if tag.get_text(strip=True))
    if not content_text:
        logging.warning("Không tìm thấy nội dung nào tại URL được cung cấp.")
        return False

    body_content = f"{title}\n{content_text}\nNguồn: {url}\n"

    # Tạo vector từ nội dung văn bản
    try:
        vector = convert_to_vector(body_content.lower(), is_query=False)
    except Exception as e:
        logging.error("Lỗi khi chuyển đổi nội dung thành vector: %s", e)
        return False

    # Kiểm tra định dạng vector theo model embedding đang cấu hình.
    expected_dim = EMBEDDING_DIMENSION
    if not isinstance(vector, np.ndarray):
        logging.error("Hàm convert_to_vector không trả về numpy array.")
        return False

    if vector.shape[0] != expected_dim:
        logging.error(f"Kích thước vector không đúng: mong đợi {expected_dim}, nhận được {vector.shape[0]}")
        return False

    # Tạo ID cho tài liệu dựa trên hash của URL
    document_id = hashlib.md5(url.encode('utf-8')).hexdigest()

    # Tạo cấu trúc tài liệu để upsert vào Qdrant, bao gồm vector và payload
    document = {
        "id": document_id,
        "vector": vector.tolist(),
        "payload": {
            "url": url,
            "title": title,
            "content": body_content,
            "text": body_content
        }
    }

    # Upsert tài liệu vào Qdrant
    try:
        qdrant_client.upsert(
            collection_name=collection_name,
            points=[document]
        )
        logging.info("Upsert thành công tài liệu từ URL: %s", url)
    except Exception as e:
        logging.error("Lỗi khi upsert dữ liệu vào Qdrant: %s", e)
        return False

    return True

def insert_from_content(content: str, qdrant_client: QdrantClient, collection_name: str, title: str) -> bool:
    """
    Chuyển đổi nội dung văn bản thành vector và upsert tài liệu vào collection của Qdrant.

    Args:
        content (str): Nội dung văn bản cần upsert.
        qdrant_client (QdrantClient): Đối tượng kết nối tới Qdrant.
        collection_name (str): Tên collection trong Qdrant.
        url (str): URL nguồn để tham khảo.

    Returns:
        bool: True nếu upsert thành công, ngược lại False.
    """
    if not content:
        logging.warning("Nội dung không được cung cấp.")
        return False
    body_content = f"{title}\n{content}\n"
    # Tạo vector từ nội dung văn bản
    try:
        vector = convert_to_vector(body_content.lower(), is_query=False)
    except Exception as e:
        logging.error("Lỗi khi chuyển đổi nội dung thành vector: %s", e)
        return False

    # Kiểm tra định dạng vector theo model embedding đang cấu hình.
    expected_dim = EMBEDDING_DIMENSION
    if not isinstance(vector, np.ndarray):
        logging.error("Hàm convert_to_vector không trả về numpy array.")
        return False

    if vector.shape[0] != expected_dim:
        logging.error(f"Kích thước vector không đúng: mong đợi {expected_dim}, nhận được {vector.shape[0]}")
        return False

    # Tạo ID cho tài liệu dựa trên hash của URL
    document_id = hashlib.blake2s(content.encode('utf-8'), digest_size=16).hexdigest()

    # Tạo cấu trúc tài liệu để upsert vào Qdrant, bao gồm vector và payload
    document = {
        "id": document_id,
        "vector": vector.tolist(),
        "payload": {
            "title": title,
            "content": body_content,
            "text": body_content
        }
    }

    # Upsert tài liệu vào Qdrant
    try:
        qdrant_client.upsert(
            collection_name=collection_name,
            points=[document]
        )
        logging.info("Upsert thành công tài liệu từ nội dung.")
    except Exception as e:
        logging.error("Lỗi khi upsert dữ liệu vào Qdrant: %s", e)
        return False

    return True
