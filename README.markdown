# Chatbot với Retrieval-Augmented Generation (RAG)

Dự án này là một **ứng dụng chatbot** tận dụng **Retrieval-Augmented Generation (RAG)** để cung cấp các phản hồi thông tin và phù hợp với ngữ cảnh. Bằng cách kết hợp việc truy xuất từ cơ sở tri thức và tạo sinh từ mô hình ngôn ngữ, chatbot mang lại trải nghiệm tương tác nâng cao cho người dùng. Ứng dụng được xây dựng bằng **Python** và framework web **Flask**, với kiến trúc mô-đun giúp dễ dàng bảo trì và mở rộng.

---

## Tính năng

- **Retrieval-Augmented Generation (RAG)**: Kết hợp truy xuất từ cơ sở tri thức với tạo sinh ngôn ngữ để cải thiện phản hồi.
- **Dịch vụ mô-đun**: Các dịch vụ riêng biệt cho cấu hình, quản lý hội thoại, thu thập dữ liệu web, nhúng vector, v.v.
- **Prompt định sẵn**: Hỗ trợ nhiều loại prompt cho các kịch bản tương tác khác nhau.
- **Giao diện web**: Giao diện web thân thiện để tương tác với chatbot.
- **Công cụ đánh giá**: Bao gồm các script và dữ liệu để đánh giá hiệu suất chatbot.

---

## Công nghệ sử dụng

- **Python**: Ngôn ngữ lập trình chính.
- **Flask**: Framework web để xây dựng ứng dụng.
- **Retrieval-Augmented Generation (RAG)**: Nâng cao phản hồi chatbot.
- **Vector Embeddings**: Tìm kiếm tương đồng hiệu quả trong cơ sở tri thức.
- **Web Crawling**: Thu thập dữ liệu từ web.
- **JSON**: Quản lý cấu hình.

---

## Cài đặt

Để thiết lập dự án trên máy cục bộ, làm theo các bước sau:

1. **Sao chép kho lưu trữ**:
   ```bash
   git clone https://github.com/username/chatbot-rag.git
   ```

2. **Di chuyển đến thư mục dự án**:
   ```bash
   cd chatbot-rag
   ```

3. **Tạo môi trường ảo**:
   ```bash
   python -m venv venv
   ```

4. **Kích hoạt môi trường ảo**:
   - Trên **Linux/Mac**:
     ```bash
     source venv/bin/activate
     ```
   - Trên **Windows**:
     ```bash
     venv\Scripts\activate
     ```

5. **Cài đặt các thư viện phụ thuộc**:
   ```bash
   pip install -r requirements.txt
   ```

6. **Cấu hình cài đặt** (nếu cần):
   - Chỉnh sửa `cfg.json` để điều chỉnh khóa API, tham số mô hình hoặc các cài đặt khác.

---

## Sử dụng

Để chạy ứng dụng và tương tác với chatbot:

1. **Đảm bảo môi trường ảo đã được kích hoạt**:
   - Trên **Linux/Mac**:
     ```bash
     source venv/bin/activate
     ```
   - Trên **Windows**:
     ```bash
     venv\Scripts\activate
     ```

2. **Chạy ứng dụng**:
   ```bash
   python app.py
   ```

3. **Truy cập giao diện chatbot**:
   - Mở trình duyệt web và truy cập `http://localhost:5000` (cổng mặc định của Flask).

---

## Cấu trúc thư mục

Dự án được tổ chức như sau:

```
chatbot-rag/
├── flask_session/          # Quản lý dữ liệu phiên Flask
├── prompt/                 # Chứa các file văn bản prompt định sẵn
│   ├── info.txt
│   ├── installment_purchase.txt
│   ├── policy.txt
│   └── s_r_l_policy.txt
├── routes/                 # Xác định logic định tuyến cho ứng dụng web
│   └── chat.py
├── services/               # Các file Python mô-đun cho nhiều dịch vụ
│   ├── config_service.py
│   ├── conversation_service.py
│   ├── crawl_service.py
│   ├── gemini_service.py
│   ├── knowledge_service.py
│   ├── prompt_service.py
│   ├── rag_agent_service.py
│   └── vector_service.py
├── static/                 # Tài nguyên tĩnh (CSS, JavaScript, hình ảnh)
├── templates/              # Các mẫu HTML cho giao diện web
├── .gitignore              # File cấu hình Git để loại trừ file/thư mục
├── app.py                  # File ứng dụng chính
├── cfg.json                # File cấu hình
├── evaluation_data.csv     # Dữ liệu đánh giá hiệu suất
├── evaluation_results.json # Kết quả đánh giá
├── evaluation_scores.png   # Biểu đồ trực quan điểm đánh giá
├── Profile/                # Dữ liệu hồ sơ (nếu có)
├── requirements.txt        # Danh sách thư viện Python cần thiết
├── test_score.py           # Script tính điểm kiểm thử
└── test.py                 # Script kiểm thử chung
```

---

## Dịch vụ

Thư mục `services/` chứa các file Python mô-đun xử lý các chức năng cụ thể của chatbot:

- **`config_service.py`**: Quản lý cài đặt cấu hình từ `cfg.json`.
- **`conversation_service.py`**: Xử lý logic hội thoại và quản lý trạng thái.
- **`crawl_service.py`**: Thực hiện thu thập dữ liệu web để lấy thông tin bên ngoài.
- **`gemini_service.py`**: Tích hợp với API hoặc dịch vụ Gemini cho tương tác mô hình AI.
- **`knowledge_service.py`**: Quản lý cơ sở tri thức dùng cho RAG.
- **`prompt_service.py`**: Xử lý và quản lý các prompt cho chatbot.
- **`rag_agent_service.py`**: Triển khai tác nhân RAG chính, kết hợp truy xuất và tạo sinh.
- **`vector_service.py`**: Xử lý nhúng vector và tìm kiếm tương đồng hiệu quả.

---

## Cấu hình

Ứng dụng sử dụng file `cfg.json` để cấu hình cài đặt. Dưới đây là các thuộc tính hiện tại trong file `cfg.json` với ghi chú:

- **`url`**: Địa chỉ URL của máy chủ Qdrant (ví dụ: `https://4..............gcp.cloud.qdrant.io:6333`). Đây là endpoint để kết nối với cơ sở dữ liệu vector dùng cho truy xuất dữ liệu.
- **`api_key`**: Khóa API cho máy chủ Qdrant. Đảm bảo giữ bí mật và không đưa vào hệ thống quản lý phiên bản.
- **`collection_name`**: Tên bộ sưu tập dữ liệu trong Qdrant (ví dụ: `chatbot-collection-v2`). Xác định tập dữ liệu vector được sử dụng.
- **`gemini_api_key`**: Khóa API cho dịch vụ Gemini. Cần thiết để tích hợp với mô hình ngôn ngữ Gemini, hãy bảo vệ thông tin này cẩn thận.

Bạn có thể điều chỉnh các giá trị trong `cfg.json` để phù hợp với môi trường của bạn. Đảm bảo thông tin nhạy cảm (như khóa API) không được đưa vào hệ thống quản lý phiên bản.

---

## Kiểm thử

Dự án bao gồm các công cụ để kiểm thử và đánh giá hiệu suất chatbot:

- **`test.py`**: Script kiểm thử chung cho kiểm thử đơn vị hoặc tích hợp.
- **`test_score.py`**: Script tính toán và quản lý điểm kiểm thử.
- **`evaluation_data.csv`**: File CSV chứa dữ liệu đánh giá.
- **`evaluation_results.json`**: File JSON lưu kết quả đánh giá.
- **`evaluation_scores.png`**: Biểu đồ trực quan hóa điểm đánh giá.

Để chạy kiểm thử, thực thi các script kiểm thử tương ứng sau khi thiết lập dự án.

---

*File `README.md` này được tạo dựa trên cấu trúc thư mục cung cấp và nhằm mục đích làm hướng dẫn toàn diện cho dự án `chatbot-rag`.*