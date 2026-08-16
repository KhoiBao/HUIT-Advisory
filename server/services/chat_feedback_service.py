import uuid
from datetime import datetime, timedelta, timezone

from database import ChatSessionFeedback, SessionLocal
from services.metrics_service import CHAT_FEEDBACK_SUBMISSIONS_TOTAL


vn_timezone = timezone(timedelta(hours=7))

FEEDBACK_RESPONSE_THRESHOLD = 5
FEEDBACK_SESSION_ID_KEY = 'feedback_session_id'
FEEDBACK_RESPONSE_COUNT_KEY = 'feedback_response_count'
FEEDBACK_NOTIFICATION_COUNT_KEY = 'feedback_notification_count'
FEEDBACK_PROMPT_AVAILABLE_KEY = 'feedback_prompt_available'
FEEDBACK_NOTIFICATION_TRIGGERED_KEY = 'feedback_notification_triggered'
FEEDBACK_SUBMITTED_KEY = 'feedback_submitted'
FEEDBACK_SUBMITTED_AT_KEY = 'feedback_submitted_at'

REQUIRED_RATING_FIELDS = (
    'response_time_rating',
    'accuracy_rating',
    'reliability_rating',
    'helpfulness_rating',
)


class ChatFeedbackService:
    def _ensure_state(self, flask_session):
        defaults = {
            FEEDBACK_SESSION_ID_KEY: uuid.uuid4().hex,
            FEEDBACK_RESPONSE_COUNT_KEY: 0,
            FEEDBACK_NOTIFICATION_COUNT_KEY: 0,
            FEEDBACK_PROMPT_AVAILABLE_KEY: False,
            FEEDBACK_NOTIFICATION_TRIGGERED_KEY: False,
            FEEDBACK_SUBMITTED_KEY: False,
            FEEDBACK_SUBMITTED_AT_KEY: None,
        }
        modified = False
        for key, value in defaults.items():
            if key not in flask_session:
                flask_session[key] = value
                modified = True

        if modified:
            flask_session.modified = True

    def _build_status(self, flask_session):
        self._ensure_state(flask_session)
        return {
            'feedback_session_id': flask_session[FEEDBACK_SESSION_ID_KEY],
            'assistant_response_count': int(flask_session[FEEDBACK_RESPONSE_COUNT_KEY]),
            'response_threshold': FEEDBACK_RESPONSE_THRESHOLD,
            'notification_count': int(flask_session[FEEDBACK_NOTIFICATION_COUNT_KEY]),
            'prompt_available': bool(flask_session[FEEDBACK_PROMPT_AVAILABLE_KEY]),
            'notification_triggered': bool(flask_session[FEEDBACK_NOTIFICATION_TRIGGERED_KEY]),
            'submitted': bool(flask_session[FEEDBACK_SUBMITTED_KEY]),
            'submitted_at': flask_session[FEEDBACK_SUBMITTED_AT_KEY],
            'eligible_for_feedback': bool(flask_session[FEEDBACK_PROMPT_AVAILABLE_KEY]) and not bool(flask_session[FEEDBACK_SUBMITTED_KEY]),
            'remaining_until_prompt': max(0, FEEDBACK_RESPONSE_THRESHOLD - int(flask_session[FEEDBACK_RESPONSE_COUNT_KEY])),
        }

    def get_status(self, flask_session):
        return self._build_status(flask_session)

    def register_assistant_response(self, flask_session):
        self._ensure_state(flask_session)

        if not flask_session[FEEDBACK_SUBMITTED_KEY]:
            flask_session[FEEDBACK_RESPONSE_COUNT_KEY] = int(flask_session[FEEDBACK_RESPONSE_COUNT_KEY]) + 1

            if (
                int(flask_session[FEEDBACK_RESPONSE_COUNT_KEY]) >= FEEDBACK_RESPONSE_THRESHOLD
                and not flask_session[FEEDBACK_NOTIFICATION_TRIGGERED_KEY]
            ):
                flask_session[FEEDBACK_NOTIFICATION_COUNT_KEY] = 1
                flask_session[FEEDBACK_PROMPT_AVAILABLE_KEY] = True
                flask_session[FEEDBACK_NOTIFICATION_TRIGGERED_KEY] = True

        flask_session.modified = True
        return self._build_status(flask_session)

    def mark_notification_seen(self, flask_session):
        self._ensure_state(flask_session)
        flask_session[FEEDBACK_NOTIFICATION_COUNT_KEY] = 0
        flask_session.modified = True
        return self._build_status(flask_session)

    def reset_cycle(self, flask_session):
        flask_session[FEEDBACK_SESSION_ID_KEY] = uuid.uuid4().hex
        flask_session[FEEDBACK_RESPONSE_COUNT_KEY] = 0
        flask_session[FEEDBACK_NOTIFICATION_COUNT_KEY] = 0
        flask_session[FEEDBACK_PROMPT_AVAILABLE_KEY] = False
        flask_session[FEEDBACK_NOTIFICATION_TRIGGERED_KEY] = False
        flask_session[FEEDBACK_SUBMITTED_KEY] = False
        flask_session[FEEDBACK_SUBMITTED_AT_KEY] = None
        flask_session.modified = True
        return self._build_status(flask_session)

    @staticmethod
    def _validate_rating(value, field_name: str):
        try:
            rating = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'{field_name} must be an integer from 1 to 5') from exc

        if rating < 1 or rating > 5:
            raise ValueError(f'{field_name} must be between 1 and 5')
        return rating

    def submit_feedback(self, flask_session, payload: dict):
        self._ensure_state(flask_session)

        if flask_session[FEEDBACK_SUBMITTED_KEY]:
            raise ValueError('Feedback has already been submitted for this session')

        if not flask_session[FEEDBACK_PROMPT_AVAILABLE_KEY]:
            raise ValueError('Feedback is not available yet for this session')

        ratings = {
            field_name: self._validate_rating(payload.get(field_name), field_name)
            for field_name in REQUIRED_RATING_FIELDS
        }
        comment = (payload.get('comment') or '').strip()

        db = SessionLocal()
        submitted_at = datetime.now(vn_timezone)
        try:
            feedback = ChatSessionFeedback(
                feedback_session_id=flask_session[FEEDBACK_SESSION_ID_KEY],
                assistant_response_count=int(flask_session[FEEDBACK_RESPONSE_COUNT_KEY]),
                response_time_rating=ratings['response_time_rating'],
                accuracy_rating=ratings['accuracy_rating'],
                reliability_rating=ratings['reliability_rating'],
                helpfulness_rating=ratings['helpfulness_rating'],
                comment=comment or None,
                submitted_at=submitted_at,
            )
            db.add(feedback)
            db.commit()
            db.refresh(feedback)
        finally:
            db.close()

        flask_session[FEEDBACK_SUBMITTED_KEY] = True
        flask_session[FEEDBACK_PROMPT_AVAILABLE_KEY] = False
        flask_session[FEEDBACK_NOTIFICATION_COUNT_KEY] = 0
        flask_session[FEEDBACK_SUBMITTED_AT_KEY] = submitted_at.isoformat()
        flask_session.modified = True
        CHAT_FEEDBACK_SUBMISSIONS_TOTAL.inc()

        return {
            'feedback_id': feedback.id,
            'status': self._build_status(flask_session),
        }
