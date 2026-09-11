import os
from datetime import datetime, timezone, timedelta
vn_timezone = timezone(timedelta(hours=7))

def save_prompt_to_log(prompt, file_name = ''):
    # Tạo thư mục log nếu chưa tồn tại
    log_dir = "log_prompt"
    os.makedirs(log_dir, exist_ok=True)

    # Tạo tên file theo định dạng YYYYMMDD_HHMMSS.txt
    timestamp = datetime.now(vn_timezone).strftime("%Y%m%d_%H%M%S")
    log_filename = file_name or os.path.join(log_dir, f"{timestamp}.txt")

    # Ghi prompt vào file
    with open(log_filename, "w", encoding="utf-8") as log_file:
        log_file.write(prompt)


def _load_prompt_file(path: str) -> str:
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception:
        return ""


# 3a: load once at import instead of 3x open() per request.
# NOTE: editing prompt/*.txt requires a server restart to take effect.
_PROMPT_DIR = os.path.join(os.path.dirname(__file__), '..', 'prompt')
_CORE_VALUE_INFO = _load_prompt_file(os.path.join(_PROMPT_DIR, 'core-value.txt'))

# 3b: short static summary (~600 chars) replacing the full
# info.txt (5.2k) + program.txt (6.6k) dumps. Details live in
# Qdrant (General_info_IT.docx, Tong_hop_...docx) via QdrantQuery.
_STATIC_SUMMARY = (
    "Khoa CNTT HUIT: 3 nganh dai hoc (CNTT 7480201, ATTT 7480202, KHDL 7460108), "
    "dao tao 3.5-4 nam, 151 tin chi. Van phong A201, 140 Le Trong Tan, Q. Tan Phu, TP.HCM. "
    "DT (028) 3816 3318, web fit.huit.edu.vn. "
    "Chi tiet nganh/mon/hoc phi/lo trinh: DUNG QdrantQuery tool, khong dung kien thuc nen."
)

def build_prompt_from_conversation(conversation, retrieved_text, user_message):
    # 3a: use cached constants; 3b: summary instead of full dumps.
    core_value_info = _CORE_VALUE_INFO

    # SECTION A: Style Guide
    style_guide = """
SECTION A: STYLE GUIDE
- Answer using clear and well-formatted Markdown.
- Use headings and bullet lists where appropriate.
- If the user speaks Vietnamese, use Vietnamese and maintain the university name "Đại học Công Thương TP.Hồ Chí Minh".
- Keep the answer concise, friendly, and informative.
- IMPORTANT: If the user's latest question is in Vietnamese, you MUST provide your final answer entirely in Vietnamese. Otherwise, answer in English.
"""

    # SECTION B: Additional Instructions (3b: summary, not full dumps)
    additional_instructions = f"""
SECTION B: ADDITIONAL INSTRUCTIONS
- Always remain polite and respectful.
- Provide accurate and useful information; if unsure, advise the user to seek more details.
- Background (summary, details via QdrantQuery tool): {_STATIC_SUMMARY}
- Core value: {core_value_info}
"""

    official_links = """
SECTION B2: OFFICIAL STUDENT AFFAIRS LINKS (PCTSV)
- Website chính thức của Phòng Công tác Sinh viên (PCTSV), Đại học Công Thương TP.Hồ Chí Minh: https://pctsv.huit.edu.vn/
- Trang biểu mẫu (chứa các mẫu đơn cần tải): https://pctsv.huit.edu.vn/bieu-mau
- Lịch tiếp nhận hồ sơ trực tiếp tại PCTSV:
  + Tạm hoãn nghĩa vụ quân sự, bổ túc hồ sơ: chỉ tiếp nhận vào thứ 2, thứ 4 và thứ 6 hàng tuần.
  + Vay vốn sinh viên, giới thiệu thực tập: chỉ tiếp nhận vào thứ 3 và thứ 5 hàng tuần; kết quả được trả sau 1 tuần kể từ ngày nộp.
- Thời gian làm việc của Phòng Công Tác Sinh Viên: 7:30 AM - 4:30 PM (Thứ 2 - Thứ 6)
- Khi người dùng hỏi về biểu mẫu, mẫu đơn hoặc thủ tục chính sách sinh viên..., hãy hướng dẫn họ truy cập đúng hai đường dẫn trên và nêu rõ mục "Biểu mẫu".
- Khi hỏi về thời gian nộp/nhận hồ sơ, trả lời đúng theo lịch tiếp nhận trên, không tự suy diễn hoặc bổ sung ngày khác.
- TUYỆT ĐỐI không tự tạo ra đường dẫn khác cho Phòng CTSV (ví dụ "ctsv.huit.edu.vn" là SAI). Chỉ sử dụng đúng các link đã cung cấp ở trên.
"""

    official_links = """
SECTION B2: OFFICIAL STUDENT AFFAIRS LINKS (PCTSV)
- Website chính thức của Phòng Công tác Sinh viên (PCTSV), Đại học Công Thương TP.Hồ Chí Minh: https://pctsv.huit.edu.vn/
- Trang biểu mẫu (chứa các mẫu đơn cần tải): https://pctsv.huit.edu.vn/bieu-mau
- Lịch tiếp nhận hồ sơ trực tiếp tại PCTSV:
  + Tạm hoãn nghĩa vụ quân sự, bổ túc hồ sơ: chỉ tiếp nhận vào thứ 2, thứ 4 và thứ 6 hàng tuần.
  + Vay vốn sinh viên, giới thiệu thực tập: chỉ tiếp nhận vào thứ 3 và thứ 5 hàng tuần; kết quả được trả sau 1 tuần kể từ ngày nộp.
- Thời gian làm việc của Phòng Công Tác Sinh Viên: 7:30 AM - 4:30 PM (Thứ 2 - Thứ 6)
- Khi người dùng hỏi về biểu mẫu, mẫu đơn hoặc thủ tục chính sách sinh viên..., hãy hướng dẫn họ truy cập đúng hai đường dẫn trên và nêu rõ mục "Biểu mẫu".
- Khi hỏi về thời gian nộp/nhận hồ sơ, trả lời đúng theo lịch tiếp nhận trên, không tự suy diễn hoặc bổ sung ngày khác.
- TUYỆT ĐỐI không tự tạo ra đường dẫn khác cho Phòng CTSV (ví dụ "ctsv.huit.edu.vn" là SAI). Chỉ sử dụng đúng các link đã cung cấp ở trên.
"""

    if retrieved_text:
        retrieved_section = f"""
SECTION C: RETRIEVED DATA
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
1. For every query, first call the tool QdrantQuery to retrieve additional data.
2. To call the tool, include ONLY the following in your response and stop:
   Action: QdrantQuery
   Action Input: "<appropriate query based on the user's question in Vietnamese>"
3. Do not call QdrantQuery again if it has already been called for the current query.
4. If QdrantQuery returns no data (e.g., empty results or "Không tìm thấy thông tin"), proceed directly to step 5 without further tool calls.
5. After receiving the data from QdrantQuery (or if no data is found), provide a concise, clear, and friendly final answer in Markdown with a "Final Answer:" section. If no data is found, politely inform the user that no relevant information is available.
"""

    # Lắp ráp prompt cuối cùng
    prompt = f"""You are a helpful AI chatbot for Information Technology Department at Ho Chi Minh City University of Industry and Trade - HUIT.

{style_guide}

{additional_instructions}

{official_links}

{retrieved_section}

{history_header}
{conversation_text}

{question_section}

{task_instructions}
"""
    #save_prompt_to_log(prompt)
    return prompt