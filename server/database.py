import os
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from werkzeug.security import generate_password_hash
from datetime import datetime, timezone, timedelta
vn_timezone = timezone(timedelta(hours=7))

Base = declarative_base()


class UnansweredQuestion(Base):
    __tablename__ = 'unanswered_questions'

    id = Column(Integer, primary_key=True)
    question = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.now(vn_timezone))
    is_meaningless = Column(Boolean, default=False)
    manual_answer = Column(Text, nullable=True)
    is_resolved = Column(Boolean, default=False)


class ChatSessionFeedback(Base):
    __tablename__ = 'chat_session_feedback'

    id = Column(Integer, primary_key=True)
    feedback_session_id = Column(String(64), nullable=False, index=True)
    assistant_response_count = Column(Integer, nullable=False, default=0)
    response_time_rating = Column(Integer, nullable=False)
    accuracy_rating = Column(Integer, nullable=False)
    reliability_rating = Column(Integer, nullable=False)
    helpfulness_rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    submitted_at = Column(DateTime, default=lambda: datetime.now(vn_timezone), nullable=False)


class AdminUser(Base):
    __tablename__ = 'admin_users'

    id = Column(Integer, primary_key=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default='admin')
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(vn_timezone), nullable=False)


# Database setup
DB_PATH = os.getenv('CHATBOT_DB_PATH', os.path.join(os.path.dirname(__file__), 'chatbot_data.db'))
db_dir = os.path.dirname(DB_PATH)
if db_dir:
    os.makedirs(db_dir, exist_ok=True)
engine = create_engine(f'sqlite:///{DB_PATH}')
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        admin = db.query(AdminUser).filter_by(email='admin@huit.gmail.com').first()
        if admin is None:
            db.add(AdminUser(
                email='admin@huit.gmail.com',
                password_hash=generate_password_hash('admin123'),
                role='admin',
            ))
            db.commit()
    finally:
        db.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
