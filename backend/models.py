from sqlalchemy import Column, Integer, String, Text, Float, DateTime, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.sql import func
from database import Base


# ---------- Cleaned data from Sannidhi's pipeline, stored exactly as she sends it ----------

class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String, unique=True, index=True, nullable=False)
    title = Column(String, nullable=False)
    required_skills = Column(JSONB, nullable=False)   # [{"raw": "PostGRES", "normalized": "PostgreSQL"}, ...]
    preferred_skills = Column(JSONB)                  # same shape as required_skills
    required_experience = Column(JSONB)               # {"min_years": 2 or null, "raw_text": "..."}
    education = Column(JSONB)                         # [{"degree", "field", "raw_text"}, ...]
    description = Column(Text)


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, index=True)
    candidate_id = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    summary = Column(Text)
    skills = Column(JSONB, nullable=False)            # [{"raw": "Azure", "normalized": "Microsoft Azure"}, ...]
    education = Column(JSONB)
    experience = Column(JSONB)
    projects = Column(JSONB)
    certifications = Column(JSONB)


# ---------- Output of Sam's run_resume_screening(), one row per (job, candidate) ----------
# rank and candidate_name are NOT stored: rank is computed when results are read
# (it changes as more candidates are scored) and the name comes from the candidates table.

class Ranking(Base):
    __tablename__ = "rankings"
    __table_args__ = (
        UniqueConstraint("job_id", "candidate_id", name="uq_ranking_job_candidate"),
    )

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String, nullable=False, index=True)
    candidate_id = Column(String, nullable=False, index=True)

    overall_score = Column(Float, nullable=False, index=True)
    score_breakdown = Column(JSONB)                   # required_skills, preferred_skills, experience, education, tfidf, semantic

    matched_required_skills = Column(ARRAY(String))
    missing_required_skills = Column(ARRAY(String))
    matched_preferred_skills = Column(ARRAY(String))
    missing_preferred_skills = Column(ARRAY(String))

    candidate_experience = Column(Float)
    required_experience = Column(Float)

    explanation = Column(JSONB)                       # strengths, skill_gaps, matched/missing lists

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Recruiter's decision for this candidate on this job: new / shortlisted / rejected.
    # Re-scoring a candidate never changes it.
    status = Column(String, nullable=False, server_default="new", default="new", index=True)
    status_updated_at = Column(DateTime(timezone=True))


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False, default="recruiter")




# ---------- Raw uploads from the frontend (handoff point to Sannidhi's cleaning) ----------
# The raw text is kept even after cleaning, so a resume can be re-cleaned later
# without the candidate uploading it again.

class Upload(Base):
    __tablename__ = "uploads"

    id = Column(Integer, primary_key=True, index=True)
    upload_id = Column(String, unique=True, index=True, nullable=False)
    upload_type = Column(String, nullable=False, index=True)       # "resume" or "job"
    filename = Column(String)                                      # original file name (None for pasted JDs)
    raw_text = Column(Text, nullable=False)                        # text extracted from the PDF, or the pasted JD
    status = Column(String, nullable=False, default="pending", index=True)   # pending / processed / failed
    error = Column(Text)                                           # why it failed, if it did
    applied_job_id = Column(String)                                # resumes only: the job the candidate applied for
    candidate_id = Column(String)                                  # set when a cleaned resume is saved
    job_id = Column(String)                                        # set when a cleaned JD is saved
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    processed_at = Column(DateTime(timezone=True))
    consent_at = Column(DateTime(timezone=True))
    user_email = Column(String, index=True)                        # resumes: the signed-in candidate account that applied (None = applied without signing in)                   # resumes: when the candidate agreed to processing