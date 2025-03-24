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
    title = data.get('title')
    query_selector = data.get('query_selector')

    if not url:
        return jsonify({"error": "URL is required"}), 400

    # Gọi hàm để chèn dữ liệu từ URL vào Qdrant
    if not insert_from_url(url, qdrant_client, collection_name, query_selector, title):
        return jsonify({"error": f"Failed to insert data from URL: {url}"}), 500
    return jsonify({"message": f"Data inserted successfully from URL: {url}"}), 200

@chat_bp.route('/insert-from-content', methods=['POST'])
def insert_from_content_route():
    data = request.get_json()
    content = data.get('content')
    title = data.get('title')
    if not content:
        return jsonify({"error": "Content is required"}), 400

    if not insert_from_content(content, qdrant_client, collection_name, title):
        return jsonify({"error": f"Failed to insert data from content"}), 500
    return jsonify({"message": f"Data inserted successfully from content"}), 200

def call_gemini_api(context, user_message):
    # Đọc nội dung từ file info.txt
    with open('info.txt', 'r', encoding='utf-8') as file:
        company_info = file.read()

    rules = f"""
    Please return the response in markdown format.
    Provide the answer in a friendly, easy-to-understand, and concise manner.
    I am a chatbot supporting online consulting for Big Star Computer Ltd. I am happy to assist you!
    If a user's question is out of context, please answer what you know and respond in the most user-friendly way possible. If you can't answer intelligently, respond with an apology.
    If user ask Vietnamese, company name is "Tin Học Ngôi Sao".
    Context: 
    Additional rules:
    - Ensure that the response is in the same language as the user's question.
    - Always be polite and respectful to the user.
    - Provide accurate and useful information.
    - If unsure about the answer, advise the user to seek more information.
    - Provide information about the company Big Star Computer Ltd, including its history, business areas, products and services, as well as its commitment to customers.
    - Ensure that information about the company's branches and showrooms is updated and accurate.
    {context}

    ++++++ GENERAL INFORMATION ++++++
    {company_info}

    User question: {user_message}
    """
    # Khởi tạo client với API key
    client = genai.Client(api_key=config['gemini_api_key'])

    # Tạo nội dung để gửi đến API
    contents = [
        {
            "parts": [{"text": rules}]
        }
    ]

    # Gọi API Gemini để nhận phản hồi
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=contents
    )
    response_text = response.text
    print(response_text)
    # Trả về nội dung phản hồi
    return response_text
