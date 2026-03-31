from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime, timezone, timedelta
vn_timezone = timezone(timedelta(hours=7))
import os

Base = declarative_base()

class UnansweredQuestion(Base):
    __tablename__ = 'unanswered_questions'
    
    id = Column(Integer, primary_key=True)
    question = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.now(vn_timezone))
    is_meaningless = Column(Boolean, default=False)
    manual_answer = Column(Text, nullable=True)
    is_resolved = Column(Boolean, default=False)

# Database setup
DB_PATH = os.path.join(os.path.dirname(__file__), 'chatbot_data.db')
engine = create_engine(f'sqlite:///{DB_PATH}')
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
