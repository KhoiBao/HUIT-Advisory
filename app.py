import os
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_session import Session
from flask_cors import CORS
from routes.chat import chat_bp

app = Flask(__name__)
app.secret_key = os.urandom(24)  # Tạo một secret key ngẫu nhiên
app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_FILE_DIR'] = './flask_session/'  # Thêm đường dẫn để lưu trữ session
app.config['SESSION_PERMANENT'] = False  # Đặt session không vĩnh viễn
app.config['SESSION_USE_SIGNER'] = True  # Sử dụng signer cho session
app.config['SESSION_COOKIE_SAMESITE'] = 'None'
app.config['SESSION_COOKIE_SECURE'] = True
Session(app)
CORS(
    app,
    supports_credentials=True,
    origins="*"
)
app.register_blueprint(chat_bp)

@app.route('/')
def home():
    return render_template('temp.html')

@app.route('/admin')
def admin():
    return render_template('admin.html')

@app.route('/images/<path:filename>', methods=['GET'])
def serve_images(filename):
    return send_from_directory('static/img', filename)

@app.route('/app/chat.sendMessage', methods=['POST'])
def send_message():
    data = request.get_json()
    
    # Xử lý gửi tin nhắn (lưu vào cơ sở dữ liệu, gửi đến WebSocket, v.v.)
    content = data.get('content')
    sender = data.get('sender')
    timestamp = data.get('timestamp')

    # Logic để xử lý tin nhắn
    print(f"Tin nhắn từ {sender}: {content} vào lúc {timestamp}")

    return jsonify({"status": "success", "message": "Tin nhắn đã được gửi."})

@app.route('/app/chat.receiveMessage', methods=['GET'])
def receive_message():
    # Logic để lấy tin nhắn từ cơ sở dữ liệu hoặc nguồn khác
    messages = [
        {"content": "Tin nhắn từ chatbot", "sender": "ChatBot", "timestamp": "2023-10-01T12:00:00Z"},
        {"content": "Tin nhắn từ người dùng", "sender": "User", "timestamp": "2023-10-01T12:01:00Z"}
    ]
    
    return jsonify(messages)

if __name__ == "__main__":
    # Lấy giá trị port từ biến môi trường PORT, hoặc dùng 10000 nếu không có (chỉ dùng cho local)
    port = int(os.getenv("PORT", 8087))
    app.run(host="0.0.0.0", port=port)