from flask import Blueprint, request, jsonify
from qdrant_client import QdrantClient
from google import genai
import json
from services.vector_service import convert_to_vector

with open('cfg.json') as config_file:
    config = json.load(config_file)

# Khởi tạo Qdrant client
qdrant_client = QdrantClient(
    url=config['url'], 
    api_key=config['api_key']
)
collection_name = config['collection_name']  # Thay đổi tên collection của bạn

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
        limit=10
    )

    # B2. Tạo context từ các tài liệu tìm được
    context = " ".join([doc['content'] for doc in contexts])

    # Gọi API Gemini của Google để nhận phản hồi
    response = call_gemini_api(context, user_message)

    return jsonify({"response": response})

def call_gemini_api(context, user_message):
    # Khởi tạo client với API key
    client = genai.Client(api_key=config['gemini_api_key'])  # Thay YOUR_API_KEY bằng API key của bạn

    # Tạo nội dung để gửi đến API
    contents = [
        {
            "parts": [{"text": context + " " + user_message}]
        }
    ]

    # Gọi API Gemini để nhận phản hồi
    response = client.models.generate_content(
        model="gemini-2.0-flash",  # Thay đổi model nếu cần
        contents=contents
    )

    # Trả về nội dung phản hồi
    return response.text