import os
import datetime

def save_prompt_to_log(prompt):
    # Tạo thư mục log nếu chưa tồn tại
    log_dir = "log_prompt"
    os.makedirs(log_dir, exist_ok=True)

    # Lấy thời gian hiện tại và tạo tên file theo định dạng YYYYMMDD_HHMMSS.txt
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = os.path.join(log_dir, f"{timestamp}.txt")

    # Ghi prompt vào file
    with open(log_filename, "w", encoding="utf-8") as log_file:
        log_file.write(prompt)

def build_prompt_from_conversation(conversation, retrieved_text, user_message):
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
1. Respond in well-formatted Markdown:
   - Use headings (#, ##, ###) for major sections.
   - Use bullet points or numbered lists for enumerations.
   - Use **bold** or *italics* to highlight key points.
   - Use links in Markdown format [text](url) where appropriate.
2. If the user speaks Vietnamese, keep the company name as "Tin Học Ngôi Sao" and respond in Vietnamese; otherwise, respond in the user's language.
3. Keep the answer concise, friendly, and easy to understand.
4. If the question is out of context, either answer with your best knowledge or politely apologize.
"""

    # SECTION B: Additional Instructions
    additional_instructions = f"""
SECTION B: ADDITIONAL INSTRUCTIONS
- Always remain polite and respectful.
- Provide accurate and useful information. If unsure, advise the user to seek more details.
- You can refer to the following company data if needed:
  - Company Information: {company_info}
  - Privacy Policy: {policy_info}
  - Shipping, Receiving, and Inspection Policy: {sri_info}
  - Installment Purchase: {installment_purchase_info}
"""

    # SECTION C: Retrieved Documents (shop data)
    retrieved_section = f"""
SECTION C: RETRIEVED DOCUMENTS
{retrieved_text}
"""

    # SECTION D: Conversation History (including context if available)
    history_header = "SECTION D: CONVERSATION HISTORY"
    history_str = []
    for idx, msg in enumerate(conversation):
        role_label = "User" if msg['role'] == 'user' else "Bot"
        # Nếu có trường 'context' trong msg, thêm vào hiển thị
        context_text = f" [Context: {msg['context']}]" if 'context' in msg and msg['context'] else ""
        history_str.append(f"{idx+1}. **{role_label}**: {msg['content']}.{context_text}")
    conversation_text = "\n".join(history_str)

    # SECTION E: User's Latest Question
    question_section = f"""
SECTION E: USER'S LATEST QUESTION
{user_message}
"""

    # SECTION F: Task Instructions (gộp tất cả yêu cầu)
    task_instructions = """
SECTION F: TASK INSTRUCTIONS
Based on the conversation history above, the retrieved shop data, and the user's latest question, please perform the following tasks:

1. Evaluate whether the user's latest question is on-topic and non-toxic.
   - If the question is off-topic, respond with a polite apology indicating that you cannot address the request.
   - If the question contains toxic content, respond with a friendly message politely refusing to process the content.
2. If the question is on-topic and non-toxic, determine the final product or object the user is referring to.
   - Analyze both the user's latest question and the previous conversation (including any context provided) to identify the most specific object.
3. Provide a concise and accurate final answer in well-formatted Markdown that summarizes the key information about the identified product.
   - Your answer should be brief, clear, and cover all necessary details.
4. Ensure that your response is in the same language as the user's latest question.
5. Follow all style guidelines provided in SECTION A.

Please ensure your response strictly follows these instructions.
"""

    # Final assembly
    prompt = f"""You are a helpful AI chatbot for Big Star Computer Ltd.

{style_guide}

{additional_instructions}

{retrieved_section}

{history_header}
{conversation_text}

{question_section}

{task_instructions}
"""
    save_prompt_to_log(prompt)
    return prompt
