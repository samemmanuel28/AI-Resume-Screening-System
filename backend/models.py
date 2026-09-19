from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from database import Base

class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String, unique=True, index=True, nullable=False)
    title = Column(String, nullable=False)
    required_skills = Column(ARRAY(String), nullable=False)
    preferred_skills = Column(ARRAY(String))
    required_experience = Column(Integer)
    education = Column(ARRAY(String))
    description = Column(Text)