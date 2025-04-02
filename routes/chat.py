from flask import Blueprint, request, jsonify, session
from services.conversation_service import update_conversation
from services.crawl_service import crawl_sitemap_and_insert
from services.rag_agent_service import RAGAgent


import logging
# Cấu hình logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Tạo một Blueprint cho chat
chat_bp = Blueprint('chat', __name__)

rag_agent = RAGAgent()

@chat_bp.route('/chat-ai', methods=['GET'])
def chat_ai():
    user_message = request.args.get('message', '').strip()
    if not user_message:
        return jsonify({"error": "No message provided"}), 400
    
    conversation = session.get('conversation', [])
    if not conversation:
        conversation = []  # Khởi tạo conversation nếu chưa có

    conversation = update_conversation(conversation, 'user', user_message, "")
    final_answer = rag_agent.generate_response(user_message, conversation)

    conversation = update_conversation(conversation, 'assistant', final_answer, "")
    # Cập nhật session
    session['conversation'] = conversation
    return final_answer

@chat_bp.route('/reset-context', methods=['POST'])
def reset_context():
    session.pop('conversation', None)
    return jsonify({"message": "Conversation reset on page load."}), 200

from services.config_service import config
from services.knowledge_service import insert_from_url
from qdrant_client import QdrantClient
qdrant_client = QdrantClient(url=config['url'], api_key=config['api_key'])
collection_name = config['collection_name']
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


@chat_bp.route('/crawl')
def crawl():
    crawl_sitemap_and_insert("https://tinhocngoisao.com/sitemap.xml", qdrant_client, collection_name)
    return ""