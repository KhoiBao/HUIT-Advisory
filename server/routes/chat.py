from qdrant_client import QdrantClient
from services.knowledge_service import insert_from_url
from services.config_service import config
from flask import Blueprint, request, jsonify, session
from services.chat_feedback_service import ChatFeedbackService
from services.conversation_service import update_conversation
from services.crawl_service import crawl_sitemap_and_insert
from services.rag_agent_service import RAGAgent


import logging
# Cấu hình logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')


# Tạo một Blueprint cho chat
chat_bp = Blueprint('chat', __name__)

rag_agent = RAGAgent()
feedback_service = ChatFeedbackService()


@chat_bp.route('/chat', methods=['POST'])
def chat_ai():
    """Chat endpoint - returns JSON response"""
    data = request.get_json()
    user_message = data.get('message', '').strip()

    if not user_message:
        return jsonify({"error": "No message provided"}), 400

    conversation = session.get('conversation', [])
    conversation = update_conversation(conversation, 'user', user_message, "")

    try:
        final_answer = rag_agent.generate_response(user_message, conversation)
        conversation = update_conversation(
            conversation, 'assistant', final_answer, "")
        session['conversation'] = conversation
        feedback_status = feedback_service.register_assistant_response(session)

        # Chỉ trả về message, không trả conversation (đã lưu trong session)
        return jsonify({
            "message": final_answer,
            "feedback": feedback_status,
        }), 200
    except Exception as e:
        logging.error(f"Chat error: {str(e)}")
        return jsonify({"error": "Internal server error"}), 500


@chat_bp.route('/reset-context', methods=['POST'])
def reset_context():
    session.pop('conversation', None)
    feedback_service.reset_cycle(session)
    return jsonify({"message": "Conversation reset on page load."}), 200


@chat_bp.route('/feedback/status', methods=['GET'])
def feedback_status():
    return jsonify(feedback_service.get_status(session)), 200


@chat_bp.route('/feedback/notification/read', methods=['POST'])
def mark_feedback_notification_read():
    return jsonify(feedback_service.mark_notification_seen(session)), 200


@chat_bp.route('/feedback/submit', methods=['POST'])
def submit_feedback():
    data = request.get_json() or {}
    try:
        result = feedback_service.submit_feedback(session, data)
        return jsonify(result), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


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
    crawl_sitemap_and_insert(
        "https://tinhocngoisao.com/sitemap.xml", qdrant_client, collection_name)
    return ""
