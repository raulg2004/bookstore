import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.environ["DATABASE_URL"]
engine = create_engine(DATABASE_URL, pool_pre_ping=True) #pool_pre_ping is to test the connection before using it
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False) #expire_on_commit=False so objects stay readable after commit

class Base (DeclarativeBase):
    """all table classes inherit from this"""
    
def get_db():
    """FastAPI dependency so one DB session per request and always closed at the end"""
    db = SessionLocal() #opens DB session request and closes it
    try:
        yield db
    finally:
        db.close()