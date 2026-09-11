"""Redis state is committed explicitly, independently of streaming HTTP cookies."""
import json
import time
import uuid
from contextlib import contextmanager
from services.conversation_service import update_conversation


class State(dict):
    modified = False


class ChatBusy(Exception):
    pass


class TurnCancelled(Exception):
    pass


class ChatStateStore:
    def __init__(self, redis, state_id, seed=None):
        self.redis = redis
        self.key = 'chatbot:conversation:' + state_id
        self.seed = seed or {}

    @contextmanager
    def edit(self):
        # Only short read/modify/write sections are locked, never LLM generation.
        with self.redis.lock(self.key + ':lock', timeout=30, blocking_timeout=5):
            raw = self.redis.get(self.key)
            state = State(json.loads(raw) if raw else self.seed)
            yield state
            self.redis.set(self.key, json.dumps(state, ensure_ascii=False), ex=86400)

    def begin(self, message):
        with self.edit() as state:
            active = state.get('active_turn')
            if active and time.time() - active['started'] < 300:
                raise ChatBusy()
            history = list(state.get('conversation', []))
            turn_id = uuid.uuid4().hex
            state['active_turn'] = {'id': turn_id, 'started': time.time(), 'message': message}
            return turn_id, history

    def complete(self, turn_id, answer, feedback_service):
        with self.edit() as state:
            active = state.get('active_turn') or {}
            if active.get('id') != turn_id:
                raise TurnCancelled()
            conversation = state.get('conversation', [])
            conversation = update_conversation(conversation, 'user', active['message'], '')
            state['conversation'] = update_conversation(conversation, 'assistant', answer, '')
            state.pop('active_turn', None)
            return feedback_service.register_assistant_response(state)

    def cancel(self, turn_id):
        with self.edit() as state:
            if (state.get('active_turn') or {}).get('id') == turn_id:
                state.pop('active_turn', None)

    def is_active(self, turn_id):
        raw = self.redis.get(self.key)
        state = json.loads(raw) if raw else {}
        return (state.get('active_turn') or {}).get('id') == turn_id
