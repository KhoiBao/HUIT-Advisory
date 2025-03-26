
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

    # SECTION C: Retrieved Documents
    retrieved_section = f"""
SECTION C: RETRIEVED DOCUMENTS
{retrieved_text}
"""

    # SECTION D: Conversation History
    history_header = "SECTION D: CONVERSATION HISTORY"
    history_str = [f"{idx+1}. **{'User' if msg['role'] == 'user' else 'Bot'}**: {msg['content']}"
                   for idx, msg in enumerate(conversation)]
    conversation_text = "\n".join(history_str)

    # SECTION E: User's Latest Question
    question_section = f"""
SECTION E: USER'S LATEST QUESTION
{user_message}
"""

    # Final assembly
    prompt = f"""You are a helpful AI chatbot for Big Star Computer Ltd.

{style_guide}

{additional_instructions}

{retrieved_section}

{history_header}
{conversation_text}

{question_section}

SECTION F: INSTRUCTIONS FOR YOUR RESPONSE
Please provide your answer in well-formatted Markdown, following the style guide above.
"""
    return prompt