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


from sqlalchemy.dialects.postgresql import JSONB

class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, index=True)
    candidate_id = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    summary = Column(Text)
    skills = Column(ARRAY(String), nullable=False)
    education = Column(JSONB)
    experience = Column(JSONB)
    projects = Column(JSONB)
    certifications = Column(JSONB)
    


class Ranking(Base):
    __tablename__ = "rankings"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String, nullable=False, index=True)
    candidate_id = Column(String, nullable=False, index=True)

    required_matched_skills = Column(ARRAY(String))
    required_missing_skills = Column(ARRAY(String))
    required_match_percentage = Column(Integer)

    preferred_matched_skills = Column(ARRAY(String))
    preferred_missing_skills = Column(ARRAY(String))
    preferred_match_percentage = Column(Integer)

    experience_score = Column(Integer)
    candidate_experience_years = Column(Integer)
    required_experience_years = Column(Integer)

    tfidf_similarity = Column(Integer)

    final_score = Column(Integer)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False, default="recruiter")