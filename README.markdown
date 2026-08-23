# Chatbot với Retrieval-Augmented Generation (RAG)

Dự án này là một **ứng dụng chatbot thông minh** được thiết kế để hỗ trợ chăm sóc khách hàng, sử dụng kỹ thuật **Retrieval-Augmented Generation (RAG)** nhằm cung cấp các phản hồi chính xác, phù hợp ngữ cảnh và mang tính tự nhiên. Chatbot kết hợp khả năng truy xuất thông tin từ cơ sở tri thức với tạo sinh ngôn ngữ từ mô hình ngôn ngữ lớn (LLM), mang lại trải nghiệm tương tác hiệu quả cho người dùng. Ứng dụng được phát triển bằng **Python** và framework web **Flask**, với kiến trúc mô-đun hóa giúp dễ dàng bảo trì và mở rộng.

Dự án được thực hiện bởi nhóm học viên Khoa Công nghệ Thông tin, Trường Đại học Công Thương TP.HCM, nhằm mục tiêu ứng dụng các công nghệ AI tiên tiến để tối ưu hóa quy trình chăm sóc khách hàng trong thời đại số hóa.

---

## Giới thiệu

Dự án tập trung vào việc xây dựng một chatbot hỗ trợ sinh viên, tận dụng trí tuệ nhân tạo (AI) và xử lý ngôn ngữ tự nhiên (NLP) để cải thiện hiệu suất làm việc và nâng cao trải nghiệm người dùng. Chatbot được thiết kế để triển khai trên nền tảng nội bộ (localhost) nhằm mục đích nghiên cứu, thử nghiệm, giúp xử lý các câu hỏi thường gặp và cung cấp thông tin nhanh chóng.

### Mục tiêu
- Tự động hóa quy trình vấn đáp sinh viên, giảm tải công việc cho nhân viên phòng công tác sinh viên.
- Cung cấp phản hồi chính xác, nhanh chóng và phù hợp ngữ cảnh dựa trên dữ liệu thực tế.
- Tích hợp chatbot vào nền tảng web để tối ưu hóa trải nghiệm người dùng.

### Đội ngũ thực hiện
  - Châu Văn Thịnh - Thiết kế mô hình, tiền xử lý dữ liệu, lập trình.
  - Mai Trung Tiến - Tiền xử lý dữ liệu, lập trình.
  - Trần Thị Hằng - Tìm hiểu nguồn dữ liệu, tài liệu.
  - Nguyễn Thị Đỗ Quyên - Tìm hiểu nguồn dữ liệu, tài liệu.

### Nhóm sinh viên tái sử dụng:
  - Nguyễn Tấn Sang
  - Đồng Thu Nhiên
  - Nguyễn Bảo Khôi
---


## Tính năng

- **Retrieval-Augmented Generation (RAG)**: Kết hợp truy xuất thông tin từ cơ sở tri thức với tạo sinh ngôn ngữ để tăng độ chính xác và phù hợp của phản hồi.
- **Hỗ trợ hội thoại tự nhiên**: Nhận diện ý định và ngữ cảnh để đưa ra phản hồi linh hoạt.
- **Dịch vụ mô-đun**: Tách biệt các chức năng như cấu hình, quản lý hội thoại, truy xuất vector, v.v.
- **Prompt định sẵn**: Sử dụng các mẫu prompt cho các kịch bản tương tác khác nhau.
- **Giao diện web thân thiện**: Người dùng có thể tương tác trực tiếp qua trình duyệt.
- **Đánh giá hiệu suất**: Cung cấp công cụ và dữ liệu để đo lường độ chính xác, thời gian phản hồi và mức độ hài lòng của khách hàng.

---

## Công nghệ sử dụng

- **Python**: Ngôn ngữ lập trình chính, đảm bảo tính linh hoạt và dễ mở rộng.
- **Flask**: Framework web để xây dựng ứng dụng và xử lý các yêu cầu HTTP.
- **Retrieval-Augmented Generation (RAG)**: Kỹ thuật tiên tiến kết hợp truy xuất và tạo sinh.
- **Vector Embeddings**: Sử dụng để nhúng dữ liệu và tìm kiếm tương đồng hiệu quả.
- **Qdrant**: Cơ sở dữ liệu vector để lưu trữ và truy xuất thông tin.
- **Gemini**: Mô hình ngôn ngữ lớn (LLM) hỗ trợ tạo sinh ngôn ngữ tự nhiên.
- **Web Crawling**: Thu thập dữ liệu từ web để xây dựng cơ sở tri thức.
- **JSON**: Định dạng quản lý cấu hình và dữ liệu đầu vào/đầu ra.
- **NLP**: Ứng dụng các kỹ thuật xử lý ngôn ngữ tự nhiên để hiểu ý định và ngữ cảnh.

---

## Mô hình hoạt động

Chatbot được xây dựng dựa trên mô hình **Retrieval-Augmented Generation (RAG)**, kết hợp hai quá trình chính: **truy xuất thông tin (Retrieval)** và **tạo sinh ngôn ngữ (Generation)**. Điều này giúp chatbot cung cấp câu trả lời chính xác và phù hợp ngữ cảnh bằng cách truy xuất thông tin từ cơ sở tri thức bên ngoài, thay vì chỉ dựa vào kiến thức nội tại của mô hình ngôn ngữ.

### Kiến trúc RAG
Kiến trúc RAG bao gồm:
- **Retriever**: Truy xuất các tài liệu liên quan từ cơ sở tri thức (vector database) dựa trên truy vấn của người dùng.
- **Generator**: Sử dụng mô hình ngôn ngữ lớn (LLM) để tạo câu trả lời từ thông tin truy xuất được và truy vấn ban đầu.

<p align="center" width="100%">
  <img src="https://github.com/user-attachments/assets/fb0a8dae-0275-44e3-9aef-6d280632e6b3" alt="Kiến trúc Retrieval-Augmented Generation" width="100%">
</p>

<p align="center" width="100%"><i>Hình: Kiến trúc Retrieval-Augmented Generation (RAG)</i></p>

Quy trình hoạt động:
1. Người dùng gửi truy vấn.
2. Truy vấn được chuyển thành vector embedding.
3. Retriever tìm kiếm tài liệu phù hợp trong vector database.
4. Thông tin truy xuất được kết hợp với truy vấn để tạo prompt.
5. Generator tạo ra câu trả lời cuối cùng.

---

## Cài đặt

Để triển khai dự án trên máy cục bộ *(backend)*, thực hiện các bước sau:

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

5. **Cài đặt thư viện phụ thuộc**:
   ```bash
   pip install -r requirements.txt
   ```
  > [!CAUTION]
*Xử lý lỗi liên quan đến Transformers & Torchvision:*

  Nếu bạn gặp một trong các thông báo lỗi sau trong quá trình cài đặt hoặc chạy ứng dụng:

      Failed to import transformers.integrations.integration_utils...
      Failed to import transformers.modeling_utils... operator torchvision::nms does not exist.

**Giải pháp**: Hãy chạy lệnh dưới đây để cài đặt phiên bản Torch phù hợp cho CPU:
  ```bash
   pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
   ```
6. **Cấu hình cài đặt**:
   - Chỉnh sửa file `cfg.json` để cập nhật các thông tin như URL Qdrant, khóa API, và tên collection.

---

## Sử dụng

Để khởi chạy và tương tác với chatbot *(frontend)*:

1. **Chọn client** (nếu chưa thực hiện):
  
      Trên **Windows/Linux**:
      ```bash
      cd client
     ```

2. **Chạy ứng dụng**:
   ```bash
   ng serve
   ```
Để khởi chạy server:

1. **Chọn server**:
  
   Trên **Windows/Linux**:
      ```bash
      cd server
     ```

2. **Kích hoạt môi trường ảo (nếu chưa thực hiện)**:
   
   ```bash
   venv\Scripts\activate
   ```
3. **Chạy ứng dụng**:
   
   ```bash
   python app.py
   ```

4. **Truy cập giao diện**:
   - Mở trình duyệt và nhập `http://localhost:4200` để sử dụng chatbot qua giao diện web.


> **Phải chạy cả backend và frontend và có file cfg.json thì website mới hoạt động**
---

## Cấu trúc thư mục

Dự án được tổ chức như sau:

```
chatbot-rag/
├── flask_session/          # Quản lý dữ liệu phiên Flask
├── prompt/                 # Chứa các file prompt định sẵn
│   ├── info.txt            # Thông tin chung
│   ├── installment_purchase.txt  # Hỗ trợ mua trả góp
│   ├── policy.txt          # Chính sách
│   └── s_r_l_policy.txt    # Chính sách đặc thù
├── routes/                 # Logic định tuyến cho ứng dụng web
│   └── chat.py             # Xử lý yêu cầu chatbot
├── services/               # Các mô-đun dịch vụ
│   ├── config_service.py   # Quản lý cấu hình
│   ├── conversation_service.py  # Quản lý hội thoại
│   ├── crawl_service.py    # Thu thập dữ liệu web
│   ├── gemini_service.py   # Tích hợp Gemini LLM
│   ├── knowledge_service.py  # Quản lý cơ sở tri thức
│   ├── prompt_service.py   # Xử lý prompt
│   ├── rag_agent_service.py  # Tác nhân RAG
│   └── vector_service.py   # Xử lý vector embeddings
├── static/                 # Tài nguyên tĩnh (CSS, JS, hình ảnh)
├── templates/              # Mẫu HTML cho giao diện
├── .gitignore              # Loại trừ file/thư mục trong Git
├── app.py                  # File chính khởi chạy ứng dụng
├── cfg.json                # File cấu hình
├── evaluation_data.csv     # Dữ liệu đánh giá
├── evaluation_results.json # Kết quả đánh giá
├── evaluation_scores.png   # Biểu đồ điểm đánh giá
├── Profile/                # Dữ liệu hồ sơ (nếu có)
├── requirements.txt        # Danh sách thư viện cần thiết
├── test_score.py           # Script tính điểm kiểm thử
└── test.py                 # Script kiểm thử chung
```

---

## Dịch vụ

Thư mục `services/` chứa các mô-đun Python xử lý các chức năng cốt lõi:

- **`config_service.py`**: Đọc và quản lý cấu hình từ `cfg.json`.
- **`conversation_service.py`**: Quản lý trạng thái và logic hội thoại.
- **`crawl_service.py`**: Thu thập dữ liệu từ web để cập nhật cơ sở tri thức.
- **`gemini_service.py`**: Kết nối với Gemini LLM cho tạo sinh ngôn ngữ.
- **`knowledge_service.py`**: Quản lý cơ sở tri thức phục vụ RAG.
- **`prompt_service.py`**: Xử lý và chọn prompt phù hợp.
- **`rag_agent_service.py`**: Triển khai RAG Agent, kết hợp truy xuất và tạo sinh.
- **`vector_service.py`**: Xử lý nhúng vector và tìm kiếm trong Qdrant.

---

## Cấu hình

File `cfg.json` được sử dụng để cấu hình hệ thống. Các thuộc tính chính bao gồm:

- **`url`**: URL của Qdrant (ví dụ: `https://4...gcp.cloud.qdrant.io:6333`).
- **`api_key`**: Khóa API để xác thực với Qdrant.
- **`collection_name`**: Tên bộ sưu tập dữ liệu trong Qdrant (ví dụ: `chatbot-collection-v2`).
- **`gemini_api_key`**: Khóa API cho Gemini LLM.

---

## Kiểm thử

Dự án cung cấp các công cụ kiểm thử và đánh giá:

- **`test.py`**: Kiểm thử đơn vị và tích hợp.
- **`test_score.py`**: Tính toán điểm số hiệu suất.
- **`evaluation_data.csv`**: Dữ liệu đầu vào cho đánh giá.
- **`evaluation_results.json`**: Kết quả đánh giá chi tiết.
- **`evaluation_scores.png`**: Biểu đồ trực quan hóa hiệu suất.

### Kết quả thử nghiệm
- Độ chính xác: 88%.
- Thời gian phản hồi trung bình: 1,8 giây.
- Mức độ hài lòng: 4,6/5 (khảo sát người dùng).

Chạy kiểm thử bằng cách thực thi các script sau khi cài đặt.
