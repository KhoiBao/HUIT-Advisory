import os
from flask import Flask, jsonify, send_from_directory
from flask_session import Session
from flask_cors import CORS
from flask_swagger_ui import get_swaggerui_blueprint
from routes.chat import chat_bp
from routes.admin import admin_bp

app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_FILE_DIR'] = './flask_session/'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_HTTPONLY'] = True
from database import init_db
Session(app)
init_db()

# CORS configuration for Angular frontend
CORS(
    app,
    supports_credentials=True,
    origins=["http://localhost:4200", "http://localhost:8087"],  # Angular dev server
    methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"]
)

# Swagger UI
SWAGGER_URL = '/docs'
API_URL = '/static/swagger/swagger.yaml'
swaggerui_blueprint = get_swaggerui_blueprint(
    SWAGGER_URL,
    API_URL,
    config={'app_name': "HUIT Chatbot API"}
)
app.register_blueprint(swaggerui_blueprint, url_prefix=SWAGGER_URL)

# Register blueprints with API prefix
app.register_blueprint(chat_bp, url_prefix='/api')
app.register_blueprint(admin_bp, url_prefix='/api/admin')

@app.route('/')
def home():
    return jsonify({
        "message": "HUIT IT Faculty Chatbot API",
        "version": "2.0",
        "endpoints": {
            "chat": "/api/chat",
            "admin": "/api/admin/*"
        }
    })

@app.route('/health')
def health_check():
    return jsonify({"status": "healthy", "service": "chatbot-api"})

if __name__ == "__main__":
    # Lấy giá trị port từ biến môi trường PORT, hoặc dùng 10000 nếu không có (chỉ dùng cho local)
    port = int(os.getenv("PORT", 8087))
    app.run(host="0.0.0.0", port=port)
