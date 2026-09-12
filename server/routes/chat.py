import json
import logging
import time
import uuid
from flask import Blueprint, request, jsonify, session, current_app, Response, stream_with_context
from qdrant_client import QdrantClient
from services.config_service import config
from services.knowledge_service import insert_from_url
from services.chat_feedback_service import ChatFeedbackService
from services.chat_state_service import ChatStateStore, ChatBusy, TurnCancelled
from services.rag_agent_service import RAGAgent

chat_bp = Blueprint('chat', __name__)
rag_agent = RAGAgent()
feedback_service = ChatFeedbackService()


def state_store():
    # Establish the cookie before streaming starts. Never mutate Flask session
    # from the generator; subsequent writes target our own Redis record.
    is_new = 'chat_state_id' not in session
    if is_new:
        session['chat_state_id'] = uuid.uuid4().hex
    seed = {k: v for k, v in session.items() if k == 'conversation' or k.startswith('feedback_')}
    store = ChatStateStore(current_app.config['SESSION_REDIS'], session['chat_state_id'], seed if is_new else {})
    if is_new:
        with store.edit():
            pass
        for key in seed:
            session.pop(key, None)
    return store


def begin_chat():
    data = request.get_json(silent=True) or {}
    message = data.get('message', '') if isinstance(data, dict) else ''
    if not isinstance(message, str) or not message.strip():
        return None, (jsonify({'error': 'No message provided'}), 400)
    if len(message) > 12000:
        return None, (jsonify({'error': 'Message is too long'}), 400)
    store = state_store()
    try:
        turn_id, history = store.begin(message.strip())
    except ChatBusy:
        return None, (jsonify({'error': 'Một câu trả lời đang được xử lý. Vui lòng đợi hoặc xóa hội thoại.'}), 409)
    return (store, turn_id, history, message.strip()), None


@chat_bp.route('/chat', methods=['POST'])
def chat_ai():
    prepared, error = begin_chat()
    if error:
        return error
    store, turn_id, history, message = prepared
    try:
        answer = rag_agent.generate_response(message, history)
        feedback = store.complete(turn_id, answer, feedback_service)
        return jsonify({'message': answer, 'feedback': feedback}), 200
    except TurnCancelled:
        return jsonify({'error': 'Conversation was reset'}), 409
    except Exception:
        logging.exception('Chat failed')
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        store.cancel(turn_id)


def encode_event(event):
    return 'data: ' + json.dumps(event, ensure_ascii=False) + '\n\n'


@chat_bp.route('/chat/stream', methods=['POST'])
def chat_stream():
    prepared, error = begin_chat()
    if error:
        return error
    store, turn_id, history, message = prepared

    @stream_with_context
    def generate():
        started = time.monotonic()
        answer = []
        stream = rag_agent.stream_response(message, history)
        try:
            yield encode_event({'type': 'status', 'message': 'Đang suy nghĩ…', 'turn_id': turn_id})
            for event in stream:
                if not store.is_active(turn_id):
                    raise TurnCancelled()
                if time.monotonic() - started > 240:
                    raise TimeoutError('Chat deadline exceeded')
                if event['type'] == 'delta':
                    answer.append(event['text'])
                yield encode_event(event)
            final_answer = ''.join(answer)
            if not final_answer.strip():
                raise ValueError('Empty answer')
            feedback = store.complete(turn_id, final_answer, feedback_service)
            yield encode_event({'type': 'done', 'feedback': feedback, 'turn_id': turn_id})
        except GeneratorExit:
            # No assistant message or feedback increment for a disconnected stream.
            raise
        except TurnCancelled:
            yield encode_event({'type': 'error', 'message': 'Hội thoại đã được xóa.'})
        except Exception:
            logging.exception('Streaming chat failed turn=%s', turn_id)
            yield encode_event({'type': 'error', 'message': 'Câu trả lời bị gián đoạn. Vui lòng thử lại.'})
        finally:
            stream.close()
            store.cancel(turn_id)
            logging.info('chat_stream_seconds=%.3f turn=%s', time.monotonic()-started, turn_id)

    return Response(generate(), mimetype='text/event-stream', headers={
        'Cache-Control': 'no-cache, no-transform',
        'X-Accel-Buffering': 'no',
    })


@chat_bp.route('/reset-context', methods=['POST'])
def reset_context():
    with state_store().edit() as state:
        state.pop('conversation', None)
        state.pop('active_turn', None)
        feedback_service.reset_cycle(state)
    return jsonify({'message': 'Conversation reset on page load.'}), 200


@chat_bp.route('/feedback/status', methods=['GET'])
def feedback_status():
    with state_store().edit() as state:
        result = feedback_service.get_status(state)
    return jsonify(result), 200


@chat_bp.route('/feedback/notification/read', methods=['POST'])
def mark_feedback_notification_read():
    with state_store().edit() as state:
        result = feedback_service.mark_notification_seen(state)
    return jsonify(result), 200


@chat_bp.route('/feedback/submit', methods=['POST'])
def submit_feedback():
    data = request.get_json(silent=True) or {}
    try:
        with state_store().edit() as state:
            result = feedback_service.submit_feedback(state, data)
        return jsonify(result), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


qdrant_client = QdrantClient(url=config['url'], api_key=config['api_key'])
collection_name = config['collection_name']


@chat_bp.route('/insert-from-url', methods=['POST'])
def insert_from_url_route():
    data = request.get_json()
    url = data.get('url')
    title = data.get('title')
    query_selector = data.get('query_selector')

    if not url:
        return jsonify({"error": "URL is required"}), 400

    # Gọi hàm để chèn dữ liệu từ URL vào Qdrant
    if not insert_from_url(url, qdrant_client, collection_name, query_selector, title):
        return jsonify({"error": f"Failed to insert data from URL: {url}"}), 500
    return jsonify({"message": f"Data inserted successfully from URL: {url}"}), 200


#@chat_bp.route('/crawl')
#def crawl():
#    crawl_sitemap_and_insert(
#        "", qdrant_client, collection_name)
#    return ""
