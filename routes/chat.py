from flask import Blueprint, request, jsonify, session
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance
from google import genai
import json
from services.vector_service import convert_to_vector
from services.knowledge_service import insert_from_url, insert_from_content
import re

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

def update_conversation(conversation, role, content, max_len=10):
    """
    Thêm 1 tin nhắn {role: 'user'/'assistant', content: str} vào danh sách.
    Giới hạn độ dài conversation = max_len.
    """
    conversation.append({'role': role, 'content': content})
    if len(conversation) > max_len:
        conversation.pop(0)  # Xoá tin cũ nhất
    return conversation

def build_prompt_from_conversation(conversation, retrieved_text, user_message):
    with open('prompt/info.txt', 'r', encoding='utf-8') as f:
        company_info = f.read()
    with open('prompt/policy.txt', 'r', encoding='utf-8') as f:
        policy_info = f.read()
    with open('prompt/s_r_i_policy.txt', 'r', encoding='utf-8') as f:
        sri_info = f.read()
    with open('prompt/installment_purchase.txt', 'r', encoding='utf-8') as f:
        installment_purchase_info = f.read()

    # Tạo chỉ dẫn
    rules = f"""
You are a helpful AI chatbot for Big Star Computer Ltd. 
Please return the response **in well-formatted Markdown**.

## Style Guide:
1. Use headings (e.g., `#`, `##`, `###`) to organize major sections.
2. Use bullet points or numbered lists for enumerations.
3. Use bold or italics to highlight key points.
4. Use links in Markdown format `[text](url)` where appropriate.
5. If the user asks in Vietnamese, keep the company name as "Tin Học Ngôi Sao" and respond in Vietnamese. Otherwise, respond in the user's language.

### Additional Instructions:
- Provide the answer in a friendly, easy-to-understand, and concise manner.
- If the question is out of context, answer with your best knowledge or politely apologize if you cannot answer.
- Always remain polite and respectful.
- Provide accurate and useful information. If unsure, advise the user to seek more details.
- You can refer to:
  - **Company Information**: {company_info}
  - **Privacy Policy**: {policy_info}
  - **Shipping, receiving, and inspection policy**: {sri_info}
  - **Installment purchase**: {installment_purchase_info}
- The user might also have context from retrieved documents (below).

### Retrieved Text
{retrieved_text}

Below is the conversation history and the user's latest question:
"""

    # Ghép lịch sử hội thoại
    history_str = "### Conversation History\n"
    for idx, msg in enumerate(conversation):
        role = "User" if msg['role'] == 'user' else "Bot"
        history_str += f"{idx+1}. **{role}**: {msg['content']}\n"

    # Cuối cùng, thêm câu hỏi mới
    prompt = f"{rules}\n{history_str}\n\n**User's Latest Question**: {user_message}\n\n" \
             "### Your Response in Markdown:\n"

    return prompt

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
    print("[Gemini response]:", response_text)
    return response_text

import json
from google import genai

def call_coref_llm(conversation):
    """
    Gọi Gemini để xác định đối tượng (entity) mà câu user cuối
    đang ám chỉ, dựa trên hội thoại trước đó.
    Trả về chuỗi entity, ví dụ: "chuột gaming dell".
    Nếu không tìm được, trả về "".
    """
    # Lấy 2 câu user gần nhất
    last_user_msg = None
    second_last_user_msg = None
    user_count = 0
    print("reversed(conversation)", conversation)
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
    print("second_last_user_msg", second_last_user_msg)
    print("last_user_msg", last_user_msg)
    prompt = f"""
    You are a co-reference resolution model.
    Your task is to find the entity that the user's last question refers to, based on the previous conversation.

    - Previous user question: "{second_last_user_msg or ''}"
    - Current user question: "{last_user_msg}"

    Return the entity (object) that the current user question is referring to.
    If it's unclear, return an empty string.

    Example:
    - Previous: "Information about Dell gaming mouse"
    - Current: "How much is it?"
    - Return: "Dell gaming mouse"
    """

    entity_response = call_gemini_api(prompt)
    entity = entity_response.strip().lower()
    print("[CoRef entity]:", entity)
    return entity

def call_classifier_llm(previous_question, new_question):
    """
    Gọi Gemini để phân loại 2 thông tin:
      1) same_topic (YES/NO) - câu mới có cùng chủ đề với câu cũ?
      2) toxic (YES/NO) - câu mới có độc hại không?
    Trả về dict: {"same_topic": bool, "toxic": bool}
    """
    prompt = f"""
    You are a classification model with two tasks:

    1) Determine whether the new question is on the same topic as the previous question.
    - Answer "YES" if they share the same topic, "NO" if they differ.

    2) Determine whether the new question contains harmful (toxic) content.
    - Toxic content includes insults, harassment, hate speech, threats, profanity, etc.
    - Answer "YES" if it is toxic, "NO" if it is not.

    Return the result in JSON format, for example:
    {{
    "same_topic": "YES",
    "toxic": "NO"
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
    print("[Gemini Classifier Response]:", response_text)

    try:
        cleaned_text = re.sub(r"^```(\w+)?|```$", "", response_text, flags=re.MULTILINE).strip()
        result = json.loads(cleaned_text)
        same_topic_str = result.get("same_topic", "NO").upper()
        toxic_str = result.get("toxic", "NO").upper()

        same_topic = True if same_topic_str == "YES" else False
        is_toxic = True if toxic_str == "YES" else False

        return {
            "same_topic": same_topic,
            "toxic": is_toxic
        }
    except json.JSONDecodeError:
        # Nếu parse lỗi, có thể fallback
        print("Lỗi call classifier")
        return {
            "same_topic": False,
            "toxic": False
        }


@chat_bp.route('/chat-ai', methods=['GET'])
def chat_ai():
    user_message = request.args.get('message', '').strip()
    if not user_message:
        return jsonify({"error": "No message provided"}), 400
    
    # 1) Xác định có đổi chủ đề không (same_topic)
    conversation = session.get('conversation', [])
    print("session", session)
    print("conversation", conversation)
    if not conversation:
        conversation = []  # Khởi tạo conversation nếu chưa có
    previous_question = None
    for msg in reversed(conversation):
        if msg['role'] == 'user':
            previous_question = msg['content']
            break

    if previous_question:
        classifier_result = call_classifier_llm(previous_question, user_message)
        print("classifier_result", classifier_result)
        if classifier_result["toxic"]:
            # Từ chối trả lời
            return "Xin lỗi, tôi không thể xử lý nội dung độc hại."
        if not classifier_result["same_topic"]:
            # reset conversation
            print("RESET", classifier_result["same_topic"])
            conversation = []
    # 2) Thêm user_message vào conversation
    print("conversation before", conversation)
    conversation = update_conversation(conversation, 'user', user_message)
    print("conversation after", conversation)
    # 3) Gọi co-ref để tìm entity
    entity = call_coref_llm(conversation)
    search_text = entity if entity else user_message

    # 4) RAG: Truy vấn Qdrant
    query_vector = convert_to_vector(search_text)
    contexts = qdrant_client.search(
        collection_name=collection_name,
        query_vector=query_vector,
        limit=50,
        score_threshold=0.5
    )
    # Lấy text từ các doc
    retrieved_text = " ".join([doc.payload['content'] for doc in contexts])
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