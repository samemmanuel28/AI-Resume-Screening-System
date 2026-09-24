from fastapi import FastAPI
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent / "ml" / "matching"))
from matcher import calculate_skill_match, calculate_experience_match, calculate_tfidf_similarity
from security import hash_password, verify_password, create_access_token, get_current_user

app = FastAPI()

@app.get("/")
def read_root():
    return {"message": "Resume Screening API is running"}

@app.get("/health")
def health_check():
    return {"status": "ok"}

from database import engine
from sqlalchemy import text

@app.get("/test-db")
def test_db_connection():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"database": "connected successfully"}
    except Exception as e:
        return {"database": "connection failed", "error": str(e)}

from database import engine, Base
import models

Base.metadata.create_all(bind=engine)


from sqlalchemy.orm import Session
from fastapi import Depends, HTTPException
from database import SessionLocal, get_db
import schemas
from sqlalchemy.exc import IntegrityError

@app.post("/jobs", response_model=schemas.JobResponse)
def create_job(job: schemas.JobCreate, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    existing = db.query(models.Job).filter(models.Job.job_id == job.job_id).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Job with job_id '{job.job_id}' already exists")

    db_job = models.Job(**job.dict())
    db.add(db_job)
    db.commit()
    db.refresh(db_job)
    return db_job

@app.put("/jobs/{job_id}", response_model=schemas.JobResponse)
def update_job(job_id: str, job_update: schemas.JobCreate, db: Session = Depends(get_db)):
    db_job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not db_job:
        raise HTTPException(status_code=404, detail="Job not found")

    for field, value in job_update.dict().items():
        setattr(db_job, field, value)

    db.commit()
    db.refresh(db_job)
    return db_job

@app.delete("/jobs/{job_id}")
def delete_job(job_id: str, db: Session = Depends(get_db)):
    db_job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not db_job:
        raise HTTPException(status_code=404, detail="Job not found")

    db.delete(db_job)
    db.commit()
    return {"detail": f"Job '{job_id}' deleted successfully"}

from fastapi import Path
from typing import List

@app.get("/jobs", response_model=List[schemas.JobResponse])
def get_all_jobs(db: Session = Depends(get_db)):
    jobs = db.query(models.Job).all()
    return jobs

@app.get("/jobs/{job_id}", response_model=schemas.JobResponse)
def get_job_by_id(job_id: str, db: Session = Depends(get_db)):
    job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@app.post("/candidates", response_model=schemas.CandidateResponse)
def create_candidate(candidate: schemas.CandidateCreate, db: Session = Depends(get_db)):
        existing = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate.candidate_id).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"Candidate with candidate_id '{candidate.candidate_id}' already exists")
        db_candidate = models.Candidate(**candidate.dict())
        db.add(db_candidate)
        db.commit()
        db.refresh(db_candidate)
        return db_candidate

@app.put("/candidates/{candidate_id}", response_model=schemas.CandidateResponse)
def update_candidate(candidate_id: str, candidate_update: schemas.CandidateCreate, db: Session = Depends(get_db)):
    db_candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not db_candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    for field, value in candidate_update.dict().items():
        setattr(db_candidate, field, value)

    db.commit()
    db.refresh(db_candidate)
    return db_candidate


@app.delete("/candidates/{candidate_id}")
def delete_candidate(candidate_id: str, db: Session = Depends(get_db)):
    db_candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not db_candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    db.delete(db_candidate)
    db.commit()
    return {"detail": f"Candidate '{candidate_id}' deleted successfully"}


@app.get("/candidates", response_model=List[schemas.CandidateResponse])
def get_all_candidates(db: Session = Depends(get_db)):
    return db.query(models.Candidate).all()


@app.get("/candidates/{candidate_id}", response_model=schemas.CandidateResponse)
def get_candidate_by_id(candidate_id: str, db: Session = Depends(get_db)):
    candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return candidate


@app.post("/rankings", response_model=schemas.RankingResponse)
def create_ranking(ranking: schemas.RankingCreate, db: Session = Depends(get_db)):
    db_ranking = models.Ranking(**ranking.dict())
    db.add(db_ranking)
    db.commit()
    db.refresh(db_ranking)
    return db_ranking

@app.put("/rankings/{ranking_id}", response_model=schemas.RankingResponse)
def update_ranking(ranking_id: int, ranking_update: schemas.RankingCreate, db: Session = Depends(get_db)):
    db_ranking = db.query(models.Ranking).filter(models.Ranking.id == ranking_id).first()
    if not db_ranking:
        raise HTTPException(status_code=404, detail="Ranking not found")

    for field, value in ranking_update.dict().items():
        setattr(db_ranking, field, value)

    db.commit()
    db.refresh(db_ranking)
    return db_ranking


@app.delete("/rankings/{ranking_id}")
def delete_ranking(ranking_id: int, db: Session = Depends(get_db)):
    db_ranking = db.query(models.Ranking).filter(models.Ranking.id == ranking_id).first()
    if not db_ranking:
        raise HTTPException(status_code=404, detail="Ranking not found")

    db.delete(db_ranking)
    db.commit()
    return {"detail": f"Ranking {ranking_id} deleted successfully"}


@app.get("/rankings", response_model=List[schemas.RankingResponse])
def get_all_rankings(db: Session = Depends(get_db)):
    return db.query(models.Ranking).all()


@app.get("/rankings/{ranking_id}", response_model=schemas.RankingResponse)
def get_ranking_by_id(ranking_id: int, db: Session = Depends(get_db)):
    ranking = db.query(models.Ranking).filter(models.Ranking.id == ranking_id).first()
    if not ranking:
        raise HTTPException(status_code=404, detail="Ranking not found")
    return ranking

@app.post("/rankings/generate", response_model=schemas.RankingResponse)
def generate_ranking(job_id: str, candidate_id: str, db: Session = Depends(get_db)):
    job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    candidate_dict = {
        "skills": candidate.skills,
        "experience": candidate.experience or [],
        "projects": candidate.projects or [],
    }
    job_dict = {
        "required_skills": job.required_skills,
        "preferred_skills": job.preferred_skills or [],
        "required_experience": job.required_experience or 0,
        "description": job.description or "",
    }

    required_result = calculate_skill_match(candidate_dict["skills"], job_dict["required_skills"])
    preferred_result = calculate_skill_match(candidate_dict["skills"], job_dict["preferred_skills"])
    experience_result = calculate_experience_match(candidate_dict["experience"], job_dict["required_experience"])
    tfidf_score = calculate_tfidf_similarity(candidate_dict, job_dict)

    final_score = round(
        (required_result["match_percentage"] * 0.5)
        + (preferred_result["match_percentage"] * 0.15)
        + (experience_result["score"] * 0.2)
        + (tfidf_score * 0.15),
        2
    )

    db_ranking = models.Ranking(
        job_id=job_id,
        candidate_id=candidate_id,
        required_matched_skills=required_result["matched_skills"],
        required_missing_skills=required_result["missing_skills"],
        required_match_percentage=int(required_result["match_percentage"]),
        preferred_matched_skills=preferred_result["matched_skills"],
        preferred_missing_skills=preferred_result["missing_skills"],
        preferred_match_percentage=int(preferred_result["match_percentage"]),
        experience_score=int(experience_result["score"]),
        candidate_experience_years=int(experience_result["candidate_experience"]),
        required_experience_years=job_dict["required_experience"],
        tfidf_similarity=int(tfidf_score),
        final_score=int(final_score),
    )
    db.add(db_ranking)
    db.commit()
    db.refresh(db_ranking)
    return db_ranking


@app.post("/auth/signup", response_model=schemas.UserResponse)
def signup(user: schemas.UserCreate, db: Session = Depends(get_db)):
    existing = db.query(models.User).filter(models.User.email == user.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    new_user = models.User(
        email=user.email,
        hashed_password=hash_password(user.password),
        role=user.role,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@app.post("/auth/login", response_model=schemas.Token)
def login(email: str, password: str, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    token = create_access_token({"sub": user.email, "role": user.role})
    return {"access_token": token, "token_type": "bearer"}


from fastapi import status

@app.post("/candidates/bulk", status_code=status.HTTP_201_CREATED)
def create_candidates_bulk(candidates: List[schemas.CandidateCreate], db: Session = Depends(get_db)):
    # One query for all IDs already in the DB, instead of one query per candidate
    incoming_ids = [c.candidate_id for c in candidates]
    existing_ids = {
        row[0]
        for row in db.query(models.Candidate.candidate_id)
        .filter(models.Candidate.candidate_id.in_(incoming_ids))
        .all()
    }

    created = []
    skipped = []
    seen_in_batch = set()

    for candidate in candidates:
        if candidate.candidate_id in existing_ids:
            skipped.append({"candidate_id": candidate.candidate_id, "reason": "already exists"})
        elif candidate.candidate_id in seen_in_batch:
            skipped.append({"candidate_id": candidate.candidate_id, "reason": "duplicate in batch"})
        else:
            db.add(models.Candidate(**candidate.dict()))
            created.append(candidate.candidate_id)
            seen_in_batch.add(candidate.candidate_id)

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Batch rejected, nothing was saved: {e.orig}")

    return {
        "created_count": len(created),
        "skipped_count": len(skipped),
        "created": created,
        "skipped": skipped,
    }