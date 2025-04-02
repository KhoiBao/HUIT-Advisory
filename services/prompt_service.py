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
For every query, you must always first call the tool QdrantQuery to retrieve additional shop data, even if the product information seems sufficient.
1. Do not provide a final answer without first calling the tool QdrantQuery.
2. To call the tool, include the following in your response:
   Action: QdrantQuery
   Action Input: "<appropriate query based on the user's question in Vietnamese>"
3. Once you receive the additional data from Qdrant, then provide a concise, clear, and friendly final answer in Markdown that summarizes the key information about the identified product.
4. Your final output must include a "Final Answer:" section with your complete response and no intermediate tool calls.

Please strictly follow these instructions.
"""

    # Lắp ráp prompt cuối cùng
    prompt = f"""You are a helpful AI chatbot for Big Star Computer Ltd.

{style_guide}

{additional_instructions}

{history_header}
{conversation_text}

{question_section}

{task_instructions}
"""
    save_prompt_to_log(prompt)
    return prompt