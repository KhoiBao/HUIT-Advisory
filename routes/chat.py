from flask import Blueprint, request, jsonify, session
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance
from google import genai
import json
import re
from services.vector_service import convert_to_vector
from services.knowledge_service import insert_from_url, insert_from_content
from services.prompt_service import build_prompt_from_conversation
from services.conversation_service import update_conversation
from services.crawl_service import crawl_sitemap_and_insert

import logging
# Cấu hình logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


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

def call_gemini_api(prompt):
    client = genai.Client(api_key=config['gemini_api_key'])

    # Tạo nội dung để gửi đến API
    contents = [
        {
            "parts": [{"text": prompt}]
        }
    ]

    # Gọi API Gemini để nhận phản hồi
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=contents
    )
    response_text = response.text
    logging.info("[Gemini response]: %s", response_text)
    return response_text

@chat_bp.route('/chat-ai', methods=['GET'])
def chat_ai():
    user_message = request.args.get('message', '').strip()
    if not user_message:
        return jsonify({"error": "No message provided"}), 400
    
    conversation = session.get('conversation', [])
    if not conversation:
        conversation = []  # Khởi tạo conversation nếu chưa có

    query_vector = convert_to_vector(user_message.lower())
    contexts = qdrant_client.search(
        collection_name=collection_name,
        query_vector=query_vector,
        limit=5,
        score_threshold=0.4
    )

    retrieved_text = " ".join([doc.payload['content'] for doc in contexts])
    conversation = update_conversation(conversation, 'user', user_message, retrieved_text)
    logging.info("retrieved_text count: %s", len(contexts))
    # Xây dựng prompt (gồm rules, info, conversation history, retrieved_text, user_message)
    prompt = build_prompt_from_conversation(conversation, retrieved_text, user_message)
    # Gọi Gemini
    gemini_reply = call_gemini_api(prompt)
    # Lưu câu trả lời vào conversation
    conversation = update_conversation(conversation, 'assistant', gemini_reply, "")
    # Cập nhật session
    session['conversation'] = conversation
    return gemini_reply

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

@chat_bp.route('/reset-context', methods=['POST'])
def reset_context():
    session.pop('conversation', None)
    return jsonify({"message": "Conversation reset on page load."}), 200

@chat_bp.route('/crawl')
def crawl():
    crawl_sitemap_and_insert("https://tinhocngoisao.com/sitemap.xml", qdrant_client, collection_name)
    return ""