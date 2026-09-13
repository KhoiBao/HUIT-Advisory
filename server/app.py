import os
import time
import uuid
import logging
from flask import Flask, jsonify, send_from_directory, request, g, session, current_app
from flask_session import Session
from flask_cors import CORS
from flask_swagger_ui import get_swaggerui_blueprint
from redis import Redis
from logging_utils import attach_rotating_file_handler, attach_stream_handler
from services.metrics_service import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_IN_PROGRESS,
    HTTP_REQUESTS_TOTAL,
    render_metrics_response,
    resolve_endpoint_label,
)
from routes.chat import chat_bp
from routes.admin import admin_bp
from routes.auth import auth_bp

app = Flask(__name__)
app.secret_key = os.getenv('CHATBOT_SECRET_KEY', 'local-dev-chatbot-session-secret')
app.config['SESSION_TYPE'] = 'redis'
app.config['SESSION_REDIS'] = Redis.from_url(os.getenv('REDIS_URL', 'redis://localhost:6379/0'))
app.config['SESSION_KEY_PREFIX'] = 'chatbot:session:'
app.config['SESSION_PERMANENT'] = False
app.config['SESSION_USE_SIGNER'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', 'false').strip().lower() in {'1', 'true', 'yes', 'on'}
from database import init_db
Session(app)
init_db()

# ===== Logging configuration =====
app_log_path = attach_rotating_file_handler(app.logger, 'flask.log', level=logging.INFO, propagate=False)
attach_stream_handler(app.logger, level=logging.INFO, propagate=False)
app.logger.info('App logger initialized at %s', app_log_path)

@app.before_request
def before_request_func():
    g.start_time = time.time()
    g.request_id = str(uuid.uuid4())[:8]
    g.metrics_method = request.method
    g.metrics_endpoint = resolve_endpoint_label(request)
    HTTP_REQUESTS_IN_PROGRESS.labels(method=g.metrics_method, endpoint=g.metrics_endpoint).inc()
    current_app.logger.info(
        '[%s] request started method=%s path=%s remote_addr=%s',
        g.request_id,
        request.method,
        request.path,
        request.remote_addr or 'unknown',
    )

@app.after_request
def after_request_func(response):
    if response.is_streamed:
        started = g.start_time
        endpoint = g.metrics_endpoint
        method = g.metrics_method
        request_id = g.request_id
        logger = current_app.logger
        finished = False

        def record_finished():
            nonlocal finished
            if finished:
                return
            finished = True
            duration = time.time() - started
            HTTP_REQUEST_DURATION_SECONDS.labels(method=method, endpoint=endpoint).observe(duration)
            HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=endpoint, status=str(response.status_code)).inc()
            HTTP_REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint).dec()
            logger.info('[%s] stream closed duration=%.3fs', request_id, duration)

        original = response.response

        def measured_stream():
            try:
                yield from original
            finally:
                close = getattr(original, 'close', None)
                if close:
                    close()
                record_finished()

        response.response = measured_stream()
        response.call_on_close(record_finished)
        return response
    duration = round(time.time() - g.start_time, 3)
    session_id = session.sid if hasattr(session, 'sid') else 'none'
    log_line = f"[{g.request_id}] {request.method} {request.path} {response.status_code} {duration}s sid={session_id}"
    endpoint = getattr(g, 'metrics_endpoint', resolve_endpoint_label(request))
    method = getattr(g, 'metrics_method', request.method)

    HTTP_REQUEST_DURATION_SECONDS.labels(method=method, endpoint=endpoint).observe(duration)
    HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=endpoint, status=str(response.status_code)).inc()
    HTTP_REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint).dec()

    if response.status_code >= 500:
        current_app.logger.error(log_line)
    elif response.status_code >= 400:
        current_app.logger.warning(log_line)
    else:
        current_app.logger.info(log_line)

    return response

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
app.register_blueprint(auth_bp, url_prefix='/api/auth')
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


@app.route('/metrics')
def metrics():
    return render_metrics_response()

if __name__ == "__main__":
    # Lấy giá trị port từ biến môi trường PORT, hoặc dùng 10000 nếu không có (chỉ dùng cho local)
    port = int(os.getenv("PORT", 8087))
    app.logger.info('Starting Flask app on 0.0.0.0:%s', port)
    app.run(host="0.0.0.0", port=port)
