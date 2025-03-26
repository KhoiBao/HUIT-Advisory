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

def call_coref_llm(conversation):
    """
    Gọi Gemini để xác định đối tượng (final_object) mà câu user cuối đang đề cập,
    dựa trên câu user trước (previous) và câu user hiện tại (current).
    Trả về chuỗi final_object (ví dụ: "chuột văn phòng Fuhlen L102").
    Nếu không xác định được, trả về chuỗi rỗng "".
    """

    # Tìm 2 câu user gần nhất
    last_user_msg = None
    second_last_user_msg = None
    user_count = 0
    for msg in reversed(conversation):
        if msg['role'] == 'user':
            if user_count == 0:
                last_user_msg = msg['content']
                user_count += 1
            elif user_count == 1:
                second_last_user_msg = msg['content']
                break

    if not last_user_msg:
        return ""

    logging.info("second_last_user_msg: %s", second_last_user_msg)
    logging.info("last_user_msg: %s", last_user_msg)

    # Prompt cho LLM
    prompt = f"""
You are a co-reference resolution model. 
Your task is to determine the best final object that the user's current question is referring to, 
based on both the previous user question and the current user question.

- Previous user question: "{second_last_user_msg or ''}"
- Current user question: "{last_user_msg}"

Rules:
1. If the current question already includes a more specific object name, choose that as the final object.
2. If the current question is ambiguous or uses pronouns like "it," "that," "the mouse," etc., 
   you may use the previous question's object or entity.
3. If it's unclear or no object is identified, return an empty string.

Examples:
- Previous: "Information about Dell gaming mouse"
- Current: "How much is it?"
  => final object: "Dell gaming mouse"

- Previous: "chuột pc bên mình có những sản phẩm nào"
- Current: "cho tôi thông tin Chuột Văn Phòng Fuhlen L102"
  => final object: "Chuột Văn Phòng Fuhlen L102" 
    (because the current question is more specific)

Return only the final object as a plain string. If no object is found, return empty string.
"""

    entity_response = call_gemini_api(prompt)
    final_object = entity_response.strip()
    logging.info("[CoRef final_object]: %s", final_object)
    return final_object

def call_classifier_llm(previous_question, new_question):
    """
    Gọi Gemini để phân loại 2 thông tin:
      1) same_topic (YES/NO) - câu mới có cùng chủ đề với câu cũ?
      2) toxic (YES/NO) - câu mới có độc hại không?
    Và nếu toxic == YES, LLM tự sinh thêm "friendly_message" - một câu phản hồi lịch sự.
    
    Trả về dict: {
      "same_topic": bool,
      "toxic": bool,
      "friendly_message": str
    }
    """
    prompt = f"""
    You are a classification model with two tasks:

    1) Determine whether the new question is on the same topic as the previous question.
    - Answer "YES" if they share the same topic, "NO" if they differ.

    2) Determine whether the new question contains harmful (toxic) content.
    - Toxic content includes insults, harassment, hate speech, threats, profanity, etc.
    - Answer "YES" if it is toxic, "NO" if it is not.

    If you determine toxic == "YES", also provide a short "friendly_message" 
    that politely refuses or warns the user. If toxic == "NO", let "friendly_message" be empty.

    Return the result in JSON format, for example:
    {{
      "same_topic": "YES",
      "toxic": "NO",
      "friendly_message": ""
    }}


    ----------------------------------
    Previous question: "{previous_question}"
    Current question: "{new_question}"
    ----------------------------------
    Please respond strictly in the specified JSON format.
    """

    response = call_gemini_api(prompt)
    # Lấy text trả về
    response_text = response.strip()
    logging.info("[Gemini Classifier Response]: %s", response_text)

    try:
        cleaned_text = re.sub(r"^```(\w+)?|```$", "", response_text, flags=re.MULTILINE).strip()
        result = json.loads(cleaned_text)
        same_topic_str = result.get("same_topic", "NO").upper()
        toxic_str = result.get("toxic", "NO").upper()

        same_topic = True if same_topic_str == "YES" else False
        is_toxic = True if toxic_str == "YES" else False
        friendly_message = result.get("friendly_message", "")

        return {
            "same_topic": same_topic,
            "toxic": is_toxic,
            "friendly_message": friendly_message
        }
    except json.JSONDecodeError:
        # Nếu parse lỗi, có thể fallback
        logging.error("Lỗi call classifier")
        return {
            "same_topic": False,
            "toxic": False,
            "friendly_message": ""
        }


@chat_bp.route('/chat-ai', methods=['GET'])
def chat_ai():
    user_message = request.args.get('message', '').strip()
    if not user_message:
        return jsonify({"error": "No message provided"}), 400
    
    # 1) Xác định có đổi chủ đề không (same_topic)
    conversation = session.get('conversation', [])
    if not conversation:
        conversation = []  # Khởi tạo conversation nếu chưa có
    previous_question = None
    for msg in reversed(conversation):
        if msg['role'] == 'user':
            previous_question = msg['content']
            break

    if previous_question:
        classifier_result = call_classifier_llm(previous_question, user_message)
        logging.info("classifier_result: %s", classifier_result)
        if classifier_result["toxic"]:
            # Từ chối trả lời
            return classifier_result["friendly_message"]
        if not classifier_result["same_topic"]:
            # reset conversation
            conversation = []
    # 2) Thêm user_message vào conversation
    conversation = update_conversation(conversation, 'user', user_message)
    # 3) Gọi co-ref để tìm entity
    entity = call_coref_llm(conversation)
    search_text = entity if entity else user_message

    # 4) RAG: Truy vấn Qdrant
    query_vector = convert_to_vector(search_text)
    contexts = qdrant_client.search(
        collection_name=collection_name,
        query_vector=query_vector,
        limit=50,
        score_threshold=0.2
    )
    # Lấy text từ các doc
    retrieved_text = " ".join([doc.payload['content'] for doc in contexts])
    logging.info("retrieved_text count: %s", len(contexts))
    # Xây dựng prompt (gồm rules, info, conversation history, retrieved_text, user_message)
    prompt = build_prompt_from_conversation(conversation, retrieved_text, user_message)
    # Gọi Gemini
    gemini_reply = call_gemini_api(prompt)
    # Lưu câu trả lời vào conversation
    conversation = update_conversation(conversation, 'assistant', gemini_reply)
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