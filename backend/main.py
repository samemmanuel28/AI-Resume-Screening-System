import importlib
import sys
from pathlib import Path
from typing import List

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert as pg_insert
from pydantic import ValidationError

import models
import schemas
from database import engine, Base, get_db
from security import hash_password, verify_password, create_access_token, get_current_user

# ---------- Sam's ML pipeline ----------
# Where the backend looks for run_resume_screening(candidates, job).
# If Sam puts it somewhere else, only these two settings change.
ML_PIPELINE_DIR = Path(__file__).resolve().parent.parent / "ml"   # folder, relative to the repo root
ML_PIPELINE_MODULE = "pipeline"                                   # file name without .py -> ml/pipeline.py

sys.path.append(str(ML_PIPELINE_DIR))
try:
    run_resume_screening = importlib.import_module(ML_PIPELINE_MODULE).run_resume_screening
    PIPELINE_IMPORT_ERROR = None
except Exception as e:
    # The rest of the API keeps working even if the ML code is missing or broken;
    # only the ranking endpoint reports the problem.
    run_resume_screening = None
    PIPELINE_IMPORT_ERROR = f"{type(e).__name__}: {e}"


app = FastAPI(title="AI Resume Screening API")

# CORS: lets the React frontend (a different origin) call this API from the browser.
# Add the deployed frontend URL to this list once Chinmay deploys it.
ALLOWED_ORIGINS = [
    "http://localhost:3000",   # Create React App dev server
    "http://localhost:5173",   # Vite dev server
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


# ---------- Helpers ----------

JOB_FIELDS = ["job_id", "title", "required_skills", "preferred_skills",
              "required_experience", "education", "description"]
CANDIDATE_FIELDS = ["candidate_id", "name", "summary", "skills", "education",
                    "experience", "projects", "certifications"]
RESULT_FIELDS = ["overall_score", "score_breakdown",
                 "matched_required_skills", "missing_required_skills",
                 "matched_preferred_skills", "missing_preferred_skills",
                 "candidate_experience", "required_experience", "explanation"]


def cleaned_data(item) -> dict:
    """Sannidhi's record without the 'error' key, ready to save."""
    return item.model_dump(exclude={"error"})


def job_to_dict(job: models.Job) -> dict:
    """A stored job in the exact format Sannidhi produced (what Sam's pipeline expects)."""
    return {f: getattr(job, f) for f in JOB_FIELDS}


def candidate_to_dict(candidate: models.Candidate) -> dict:
    return {f: getattr(candidate, f) for f in CANDIDATE_FIELDS}


def build_results(db: Session, job_id: str, limit: int) -> list:
    """Stored rankings for a job, best first, in the exact shape of Sam's output."""
    rows = (
        db.query(models.Ranking, models.Candidate.name)
        .join(models.Candidate, models.Candidate.candidate_id == models.Ranking.candidate_id)
        .filter(models.Ranking.job_id == job_id)
        .order_by(models.Ranking.overall_score.desc())
        .limit(limit)
        .all()
    )
    results = []
    for position, (ranking, candidate_name) in enumerate(rows, start=1):
        result = {"candidate_id": ranking.candidate_id, "job_id": ranking.job_id}
        result.update({f: getattr(ranking, f) for f in RESULT_FIELDS})
        result["candidate_name"] = candidate_name
        result["rank"] = position
        results.append(result)
    return results


# ---------- Health ----------

@app.get("/")
def read_root():
    return {"message": "Resume Screening API is running"}


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "ml_pipeline": "loaded" if run_resume_screening else f"not available ({PIPELINE_IMPORT_ERROR})",
    }


@app.get("/test-db")
def test_db_connection():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"database": "connected successfully"}
    except Exception as e:
        return {"database": "connection failed", "error": str(e)}


# ---------- Jobs ----------

@app.post("/jobs", response_model=schemas.JobResponse)
def create_job(job: schemas.JobCreate, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    if job.error:
        raise HTTPException(status_code=400, detail=job.error)
    if db.query(models.Job).filter(models.Job.job_id == job.job_id).first():
        raise HTTPException(status_code=400, detail=f"Job with job_id '{job.job_id}' already exists")

    db_job = models.Job(**cleaned_data(job))
    db.add(db_job)
    db.commit()
    db.refresh(db_job)
    return db_job


@app.post("/jobs/bulk", status_code=status.HTTP_201_CREATED)
def create_jobs_bulk(jobs: List[schemas.JobCreate], db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    incoming_ids = [j.job_id for j in jobs]
    existing_ids = {
        row[0] for row in db.query(models.Job.job_id).filter(models.Job.job_id.in_(incoming_ids)).all()
    }

    created, skipped, seen_in_batch = [], [], set()
    for job in jobs:
        if job.error:
            skipped.append({"job_id": job.job_id, "reason": f"parser error: {job.error}"})
        elif job.job_id in existing_ids:
            skipped.append({"job_id": job.job_id, "reason": "already exists"})
        elif job.job_id in seen_in_batch:
            skipped.append({"job_id": job.job_id, "reason": "duplicate in batch"})
        else:
            db.add(models.Job(**cleaned_data(job)))
            created.append(job.job_id)
            seen_in_batch.add(job.job_id)

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Batch rejected, nothing was saved: {e.orig}")

    return {"created_count": len(created), "skipped_count": len(skipped), "created": created, "skipped": skipped}


@app.get("/jobs", response_model=List[schemas.JobResponse])
def get_all_jobs(skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    return db.query(models.Job).order_by(models.Job.id).offset(skip).limit(limit).all()


@app.get("/jobs/{job_id}", response_model=schemas.JobResponse)
def get_job_by_id(job_id: str, db: Session = Depends(get_db)):
    job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.put("/jobs/{job_id}", response_model=schemas.JobResponse)
def update_job(job_id: str, job_update: schemas.JobCreate, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    db_job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not db_job:
        raise HTTPException(status_code=404, detail="Job not found")

    for field, value in cleaned_data(job_update).items():
        setattr(db_job, field, value)

    db.commit()
    db.refresh(db_job)
    return db_job


@app.delete("/jobs/{job_id}")
def delete_job(job_id: str, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    db_job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not db_job:
        raise HTTPException(status_code=404, detail="Job not found")

    db.query(models.Ranking).filter(models.Ranking.job_id == job_id).delete()
    db.delete(db_job)
    db.commit()
    return {"detail": f"Job '{job_id}' and its rankings deleted successfully"}


# ---------- Candidates ----------

@app.post("/candidates", response_model=schemas.CandidateResponse)
def create_candidate(candidate: schemas.CandidateCreate, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    if candidate.error:
        raise HTTPException(status_code=400, detail=candidate.error)
    if db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate.candidate_id).first():
        raise HTTPException(status_code=400, detail=f"Candidate with candidate_id '{candidate.candidate_id}' already exists")

    db_candidate = models.Candidate(**cleaned_data(candidate))
    db.add(db_candidate)
    db.commit()
    db.refresh(db_candidate)
    return db_candidate


@app.post("/candidates/bulk", status_code=status.HTTP_201_CREATED)
def create_candidates_bulk(candidates: List[schemas.CandidateCreate], db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    incoming_ids = [c.candidate_id for c in candidates]
    existing_ids = {
        row[0] for row in db.query(models.Candidate.candidate_id).filter(models.Candidate.candidate_id.in_(incoming_ids)).all()
    }

    created, skipped, seen_in_batch = [], [], set()
    for candidate in candidates:
        if candidate.error:
            skipped.append({"candidate_id": candidate.candidate_id, "reason": f"parser error: {candidate.error}"})
        elif candidate.candidate_id in existing_ids:
            skipped.append({"candidate_id": candidate.candidate_id, "reason": "already exists"})
        elif candidate.candidate_id in seen_in_batch:
            skipped.append({"candidate_id": candidate.candidate_id, "reason": "duplicate in batch"})
        else:
            db.add(models.Candidate(**cleaned_data(candidate)))
            created.append(candidate.candidate_id)
            seen_in_batch.add(candidate.candidate_id)

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Batch rejected, nothing was saved: {e.orig}")

    return {"created_count": len(created), "skipped_count": len(skipped), "created": created, "skipped": skipped}


@app.get("/candidates", response_model=List[schemas.CandidateResponse])
def get_all_candidates(skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    return db.query(models.Candidate).order_by(models.Candidate.id).offset(skip).limit(limit).all()


@app.get("/candidates/{candidate_id}", response_model=schemas.CandidateResponse)
def get_candidate_by_id(candidate_id: str, db: Session = Depends(get_db)):
    candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return candidate


@app.put("/candidates/{candidate_id}", response_model=schemas.CandidateResponse)
def update_candidate(candidate_id: str, candidate_update: schemas.CandidateCreate, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    db_candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not db_candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    for field, value in cleaned_data(candidate_update).items():
        setattr(db_candidate, field, value)

    db.commit()
    db.refresh(db_candidate)
    return db_candidate


@app.delete("/candidates/{candidate_id}")
def delete_candidate(candidate_id: str, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    db_candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not db_candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    db.query(models.Ranking).filter(models.Ranking.candidate_id == candidate_id).delete()
    db.delete(db_candidate)
    db.commit()
    return {"detail": f"Candidate '{candidate_id}' and their rankings deleted successfully"}


# ---------- Ranking (Sam's pipeline) ----------

@app.post("/jobs/{job_id}/rank", response_model=List[schemas.RankingResult])
def rank_candidates_for_job(job_id: str, request: schemas.RankRequest = schemas.RankRequest(), limit: int = 50,
                            db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    query = db.query(models.Candidate)
    if request.candidate_ids:
        query = query.filter(models.Candidate.candidate_id.in_(request.candidate_ids))
    candidates = query.all()
    if not candidates:
        raise HTTPException(status_code=404, detail="No candidates found to rank")

    if run_resume_screening is None:
        raise HTTPException(status_code=503, detail=f"ML pipeline not available: {PIPELINE_IMPORT_ERROR}")

    # 1. Run Sam's pipeline on Sannidhi's cleaned data
    try:
        output = run_resume_screening([candidate_to_dict(c) for c in candidates], job_to_dict(job))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ML pipeline failed: {e}")
    if isinstance(output, dict):
        output = [output]

    # 2. Check every result has exactly the fields Sam's pipeline is agreed to return
    try:
        results = [schemas.PipelineOutput.model_validate(r) for r in output]
    except ValidationError as e:
        raise HTTPException(status_code=500, detail=f"ML pipeline output doesn't match the agreed format: {e}")

    # 3. Save one row per candidate; re-ranking the same pair updates it instead of duplicating
    #    (candidate_name and rank are not stored; they are rebuilt when results are read)
    ranked_ids = {c.candidate_id for c in candidates}
    rows = []
    for result in results:
        if result.candidate_id not in ranked_ids:
            continue
        data = result.model_dump()
        row = {"job_id": job_id, "candidate_id": result.candidate_id}
        row.update({f: data[f] for f in RESULT_FIELDS})
        rows.append(row)

    if rows:
        stmt = pg_insert(models.Ranking).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_ranking_job_candidate",
            set_={**{f: stmt.excluded[f] for f in RESULT_FIELDS}, "updated_at": func.now()},
        )
        db.execute(stmt)
        db.commit()

    # 4. Return the stored results in Sam's exact output format
    return build_results(db, job_id, limit)


@app.get("/jobs/{job_id}/rankings", response_model=List[schemas.RankingResult])
def get_job_rankings(job_id: str, limit: int = 50, db: Session = Depends(get_db)):
    if not db.query(models.Job).filter(models.Job.job_id == job_id).first():
        raise HTTPException(status_code=404, detail="Job not found")
    return build_results(db, job_id, limit)


# ---------- Auth ----------

@app.post("/auth/signup", response_model=schemas.UserResponse)
def signup(user: schemas.UserCreate, db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.email == user.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    new_user = models.User(
        email=user.email,
        hashed_password=hash_password(user.password),
        role="recruiter",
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
