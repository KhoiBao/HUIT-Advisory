import requests
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance
from services.vector_service import convert_to_vector
import hashlib
from bs4 import BeautifulSoup

def insert_from_url(url, qdrant_client, collection_name):
    try:
        # Kết nối và lấy nội dung từ URL
        response = requests.get(url)
        response.raise_for_status()  # Kiểm tra xem yêu cầu có thành công không
        
        # Lấy nội dung văn bản từ phản hồi
        content = response.text
        # Làm sạch nội dung HTML
        soup = BeautifulSoup(content, 'html.parser')
        
        # Lấy văn bản thuần từ thẻ <body>
        body_content = soup.body.get_text(strip=True)  # Lấy văn bản thuần túy từ body và loại bỏ khoảng trắng thừa
        
        title = response.url.split('/')[-1]
        # Thêm thông tin nguồn tham khảo
        body_content += f" Đây là web nguồn tham khảo của nội dung {title}. Trang web ({url})\n"
        print("body_content", body_content)

        # Tạo vector từ nội dung
        vector = convert_to_vector(body_content)
        print("vector", vector)

        # Kiểm tra kích thước vector
        if vector.shape[0] != 512:
            print("Vector không có kích thước đúng.")
            return False

        # Sử dụng hash làm id
        document_id = hashlib.md5(url.encode()).hexdigest()

        # Tạo một tài liệu để thêm vào Qdrant
        document = {
            "id": document_id,
            "vector": vector.tolist()  # Chuyển đổi numpy array thành list
        }

        # Thêm tài liệu vào Qdrant
        try:
            qdrant_client.upsert(
                collection_name=collection_name,
                points=[document]
            )
            print("Lưu thành công từ URL:", url)
        except Exception as e:
            print("Lỗi khi chèn dữ liệu vào Qdrant:", e)
            return False
        return True
    except requests.exceptions.RequestException as e:
        print("Lỗi khi lấy dữ liệu từ URL:", e) 
        return False