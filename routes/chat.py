from flask import Blueprint, request, jsonify
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance
from google import genai
import json
from services.vector_service import convert_to_vector
from services.knowledge_service import insert_from_url, insert_from_content

with open('cfg.json') as config_file:
    config = json.load(config_file)

# Khởi tạo Qdrant client
qdrant_client = QdrantClient(
    url=config['url'], 
    api_key=config['api_key']
)
collection_name = config['collection_name']  # Thay đổi tên collection của bạn

# Kiểm tra xem collection đã tồn tại chưa, nếu chưa tồn tại thì tạo mới
if not qdrant_client.collection_exists(collection_name=collection_name):
    qdrant_client.create_collection(
      collection_name=collection_name,
      vectors_config=VectorParams(size=512, distance=Distance.COSINE),
   )

# Tạo một Blueprint cho chat
chat_bp = Blueprint('chat', __name__)

@chat_bp.route('/chat-ai', methods=['GET'])
def chat_ai():
    user_message = request.args.get('message')
    query_vector = convert_to_vector(user_message)
    
    # B1. Truy vấn từ cơ sở kiến thức với từ khóa là câu hỏi của người dùng
    contexts = qdrant_client.search(
        collection_name=collection_name,
        query_vector=query_vector,
        limit=50,
        score_threshold=0.5
    )
    
    # B2. Tạo context từ các tài liệu tìm được
    context = " ".join([doc.payload['content'] for doc in contexts])
    # Gọi API Gemini của Google để nhận phản hồi
    response = call_gemini_api(context, user_message)

    return response

@chat_bp.route('/insert-from-url', methods=['POST'])
def insert_from_url_route():
    data = request.get_json()
    url = data.get('url')

    if not url:
        return jsonify({"error": "URL is required"}), 400

    # Gọi hàm để chèn dữ liệu từ URL vào Qdrant
    if not insert_from_url(url, qdrant_client, collection_name):
        return jsonify({"error": f"Failed to insert data from URL: {url}"}), 500
    return jsonify({"message": f"Data inserted successfully from URL: {url}"}), 200

@chat_bp.route('/insert-from-content', methods=['POST'])
def insert_from_content_route():
    data = request.get_json()
    content = data.get('content')

    if not content:
        return jsonify({"error": "Content is required"}), 400

    if not insert_from_content(content, qdrant_client, collection_name):
        return jsonify({"error": f"Failed to insert data from content"}), 500
    return jsonify({"message": f"Data inserted successfully from content"}), 200

def call_gemini_api(context, user_message):

    # Đọc nội dung từ file info.txt
    with open('info.txt', 'r', encoding='utf-8') as file:
        company_info = file.read()

    rules = f"""
    Vui lòng trả về định dạng markdown.
    Return response in original language of user.
    TRả về câu trả lời một cách thân thiện, dễ hiểu, và ngắn gọn.
    Tôi là Chatbot hỗ trợ tư vấn trực tuyến Tin Học Ngôi Sao. Rất vui được hỗ trợ bạn!
    Nếu câu hỏi của người dùng không liên quan đến ngữ cảnh, hãy trả về 'Xin lỗi, tôi không biết câu trả lời cho câu hỏi đó.'
    Ngữ cảnh: 
    Các quy tắc bổ sung:
    - Hãy luôn lịch sự và tôn trọng người dùng.
    - Cung cấp thông tin chính xác và hữu ích.
    - Nếu không chắc chắn về câu trả lời, hãy khuyên người dùng tìm kiếm thêm thông tin.
    - Cung cấp thông tin về công ty Tin Học Ngôi Sao Lớn, bao gồm lịch sử hình thành, các lĩnh vực kinh doanh, sản phẩm và dịch vụ, cũng như cam kết với khách hàng.
    - Đảm bảo rằng thông tin về các chi nhánh và showroom của công ty được cập nhật và chính xác.
    {context}

    ++++++ THONG TIN CHUNG +++++
    {company_info}

    User question: {user_message}
    """
    # Khởi tạo client với API key
    client = genai.Client(api_key=config['gemini_api_key'])  # Thay YOUR_API_KEY bằng API key của bạn

    # Tạo nội dung để gửi đến API
    contents = [
        {
            "parts": [{"text": rules}]
        }
    ]

    # Gọi API Gemini để nhận phản hồi
    response = client.models.generate_content(
        model="gemini-2.0-flash",  # Thay đổi model nếu cần
        contents=contents
    )
    response_text = convert_text_to_link(response.text)
    print(response_text)
    # Trả về nội dung phản hồi
    return response_text

def convert_text_to_link(text):
    import re

    # Biểu thức chính quy để tìm URL, bao gồm các ký tự Unicode
    url_pattern = r'(\b(https?|ftp|file)://[^\s<>"\']+)'

    # Hàm thay thế để chuyển đổi URL thành thẻ <a>
    def replace_url_with_link(match):
        url = match.group(0)
        return f'<a href="{url}" target="_blank">Tại đây</a>'

    # Thay thế tất cả các URL trong văn bản
    return re.sub(url_pattern, replace_url_with_link, text)
