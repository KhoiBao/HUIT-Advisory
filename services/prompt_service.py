import os
import datetime

def save_prompt_to_log(prompt, file_name = ''):
    # Tạo thư mục log nếu chưa tồn tại
    log_dir = "log_prompt"
    os.makedirs(log_dir, exist_ok=True)
    
    # Tạo tên file theo định dạng YYYYMMDD_HHMMSS.txt
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = file_name or os.path.join(log_dir, f"{timestamp}.txt")
    
    # Ghi prompt vào file
    with open(log_filename, "w", encoding="utf-8") as log_file:
        log_file.write(prompt)

def build_prompt_from_conversation(conversation, retrieved_text, user_message):
    # Đọc thông tin từ các file
    with open('prompt/info.txt', 'r', encoding='utf-8') as f:
        company_info = f.read()
    with open('prompt/policy.txt', 'r', encoding='utf-8') as f:
        policy_info = f.read()
    with open('prompt/s_r_i_policy.txt', 'r', encoding='utf-8') as f:
        sri_info = f.read()
    with open('prompt/installment_purchase.txt', 'r', encoding='utf-8') as f:
        installment_purchase_info = f.read()

    # SECTION A: Style Guide
    style_guide = """
SECTION A: STYLE GUIDE
- Answer using clear and well-formatted Markdown.
- Use headings and bullet lists where appropriate.
- If the user speaks Vietnamese, use Vietnamese and maintain the company name "Tin Học Ngôi Sao".
- Keep the answer concise, friendly, and informative.
- IMPORTANT: If the user's latest question is in Vietnamese, you MUST provide your final answer entirely in Vietnamese. Otherwise, answer in English.
"""

    # SECTION B: Additional Instructions
    additional_instructions = f"""
SECTION B: ADDITIONAL INSTRUCTIONS
- Always remain polite and respectful.
- Provide accurate and useful information; if unsure, advise the user to seek more details.
- Refer to the following company data if needed:
  - Company Information: {company_info}
  - Privacy Policy: {policy_info}
  - Shipping, Receiving, and Inspection Policy: {sri_info}
  - Installment Purchase: {installment_purchase_info}
"""

    if retrieved_text:
        retrieved_section = f"""
SECTION C: RETRIEVED SHOP DATA
Dưới đây là dữ liệu đã được truy xuất từ Qdrant liên quan đến câu hỏi:
{retrieved_text}
"""
    else:
        retrieved_section = ""

    # SECTION D: Conversation History
    history_header = "SECTION D: CONVERSATION HISTORY"
    history_str = []
    for idx, msg in enumerate(conversation):
        role_label = "User" if msg['role'] == 'user' else "Bot"
        history_str.append(f"{idx+1}. **{role_label}**: {msg['content']}")
    conversation_text = "\n".join(history_str)

    # SECTION E: User's Latest Question
    question_section = f"""
SECTION E: USER'S LATEST QUESTION
{user_message}
"""

    # SECTION F: Task Instructions
    task_instructions = """
SECTION F: TASK INSTRUCTIONS
1. For every query, first call the tool QdrantQuery to retrieve additional shop data.
2. To call the tool, include ONLY the following in your response and stop:
   Action: QdrantQuery
   Action Input: "<appropriate query based on the user's question in Vietnamese>"
3. Do not call QdrantQuery again if it has already been called for the current query.
4. If QdrantQuery returns no data (e.g., empty results or "Không tìm thấy thông tin"), proceed directly to step 5 without further tool calls.
5. After receiving the data from QdrantQuery (or if no data is found), provide a concise, clear, and friendly final answer in Markdown with a "Final Answer:" section. If no data is found, politely inform the user that no relevant information is available.
"""

    # Lắp ráp prompt cuối cùng
    prompt = f"""You are a helpful AI chatbot for Big Star Computer Ltd.

{style_guide}

{additional_instructions}

{retrieved_section}

{history_header}
{conversation_text}

{question_section}

{task_instructions}
"""
    #save_prompt_to_log(prompt)
    return prompt