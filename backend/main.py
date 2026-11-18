import importlib
import math
import os
import re
import secrets
import sys
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, Depends, HTTPException, status, Body, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text, func, or_, cast, String
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert as pg_insert
from pydantic import ValidationError

import models
import schemas
from database import engine, Base, get_db, SessionLocal
from security import (hash_password, verify_password, create_access_token, require_recruiter,
                      get_current_user, get_optional_user)

# ---------- Sam's ML pipeline ----------
# Where the backend looks for run_resume_screening(candidates, job).
# If Sam puts it somewhere else, only these two settings change.
ML_PIPELINE_DIR = Path(__file__).resolve().parent.parent / "ml"   # folder, relative to the repo root
ML_PIPELINE_MODULE = "pipeline"                                   # file name without .py -> ml/pipeline.py

sys.path.append(str(ML_PIPELINE_DIR))
_pipeline = {"fn": None, "error": "not loaded yet (loads on the first ranking request)"}


def get_ranking_function():
    """Import Sam's pipeline on first use instead of at startup, so the API starts within the memory limit."""
    if _pipeline["fn"] is None:
        try:
            _pipeline["fn"] = importlib.import_module(ML_PIPELINE_MODULE).run_resume_screening
            _pipeline["error"] = None
        except Exception as e:
            _pipeline["error"] = f"{type(e).__name__}: {e}"
    return _pipeline["fn"]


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


def upgrade_schema() -> None:
    """create_all() only creates missing tables; it never adds columns to existing ones.
    These statements add the newer columns to the live database once. Existing rows are kept,
    and each statement does nothing if the column is already there."""
    statements = [
        "ALTER TABLE rankings ADD COLUMN IF NOT EXISTS status VARCHAR NOT NULL DEFAULT 'new'",
        "ALTER TABLE rankings ADD COLUMN IF NOT EXISTS status_updated_at TIMESTAMPTZ",
        "CREATE INDEX IF NOT EXISTS ix_rankings_status ON rankings (status)",
        "ALTER TABLE uploads ADD COLUMN IF NOT EXISTS consent_at TIMESTAMPTZ",
        "ALTER TABLE uploads ADD COLUMN IF NOT EXISTS user_email VARCHAR",
        "CREATE INDEX IF NOT EXISTS ix_uploads_user_email ON uploads (user_email)",
    ]
    try:
        with engine.begin() as conn:
            for statement in statements:
                conn.execute(text(statement))
    except Exception as e:   # the API still starts; the affected features report errors instead
        print(f"Schema upgrade skipped: {type(e).__name__}: {e}")


upgrade_schema()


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


def resume_upload_times(db: Session, candidate_ids: list) -> dict:
    """candidate_id -> when that candidate's resume was uploaded (latest upload if more than one).
    Candidates added through the bulk endpoints have no upload, so they're simply missing here."""
    if not candidate_ids:
        return {}
    rows = (
        db.query(models.Upload.candidate_id, func.max(models.Upload.created_at))
        .filter(models.Upload.upload_type == "resume", models.Upload.candidate_id.in_(candidate_ids))
        .group_by(models.Upload.candidate_id)
        .all()
    )
    return dict(rows)


def candidate_response(candidate: models.Candidate, uploaded_at=None) -> dict:
    data = schemas.CandidateResponse.model_validate(candidate).model_dump()
    data["uploaded_at"] = uploaded_at
    return data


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
        result["status"] = ranking.status or "new"
        results.append(result)
    times = resume_upload_times(db, [r["candidate_id"] for r in results])
    for result in results:
        result["uploaded_at"] = times.get(result["candidate_id"])
    return results


def score_and_save(db: Session, job: models.Job, candidates: list) -> list:
    """Run Sam's pipeline for these candidates against one job, check the output and save it.
    Re-scoring the same job-candidate pair updates its row instead of duplicating it.
    Raises HTTPException if the pipeline is unavailable, fails, or returns the wrong format."""
    run_resume_screening = get_ranking_function()
    if run_resume_screening is None:
        raise HTTPException(status_code=503, detail=f"ML pipeline not available: {_pipeline['error']}")

    try:
        output = run_resume_screening([candidate_to_dict(c) for c in candidates], job_to_dict(job))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ML pipeline failed: {e}")
    if isinstance(output, dict):
        output = [output]

    try:
        results = [schemas.PipelineOutput.model_validate(r) for r in output]
    except ValidationError as e:
        raise HTTPException(status_code=500, detail=f"ML pipeline output doesn't match the agreed format: {e}")

    # candidate_name and rank are not stored; they are rebuilt when results are read
    scored_ids = {c.candidate_id for c in candidates}
    rows = []
    for result in results:
        if result.candidate_id not in scored_ids:
            continue
        data = result.model_dump()
        row = {"job_id": job.job_id, "candidate_id": result.candidate_id}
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
    return results


# ---------- Health ----------

@app.get("/")
def read_root():
    return {"message": "Resume Screening API is running"}


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "ml_pipeline": "loaded" if _pipeline["fn"] else _pipeline["error"],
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
def create_job(job: schemas.JobCreate, db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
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
def create_jobs_bulk(jobs: List[schemas.JobCreate], update_existing: bool = False,
                       db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    """Insert many records at once. Existing IDs are skipped, or overwritten with ?update_existing=true
    (useful after the parser improves). Updated records keep their old rankings until the job is re-ranked."""
    incoming_ids = [x.job_id for x in jobs]
    existing = {
        row.job_id: row
        for row in db.query(models.Job).filter(models.Job.job_id.in_(incoming_ids)).all()
    }

    created, updated, skipped, seen_in_batch = [], [], [], set()
    for job in jobs:
        record_id = job.job_id
        if job.error:
            skipped.append({"job_id": record_id, "reason": f"parser error: {job.error}"})
        elif record_id in seen_in_batch:
            skipped.append({"job_id": record_id, "reason": "duplicate in batch"})
        elif record_id in existing:
            if update_existing:
                for field, value in cleaned_data(job).items():
                    setattr(existing[record_id], field, value)
                updated.append(record_id)
                seen_in_batch.add(record_id)
            else:
                skipped.append({"job_id": record_id, "reason": "already exists"})
        else:
            db.add(models.Job(**cleaned_data(job)))
            created.append(record_id)
            seen_in_batch.add(record_id)

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Batch rejected, nothing was saved: {e.orig}")

    return {
        "created_count": len(created),
        "updated_count": len(updated),
        "skipped_count": len(skipped),
        "created": created,
        "updated": updated,
        "skipped": skipped,
    }


# Totals for the frontend's page controls ("Page 3 of 30", Last page).
# Declared before /jobs/{job_id} and /candidates/{candidate_id} so "count" isn't read as an ID.
@app.get("/jobs/count")
def count_jobs(db: Session = Depends(get_db)):
    return {"total": db.query(func.count(models.Job.id)).scalar()}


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
def update_job(job_id: str, job_update: schemas.JobCreate, db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    db_job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not db_job:
        raise HTTPException(status_code=404, detail="Job not found")

    for field, value in cleaned_data(job_update).items():
        setattr(db_job, field, value)

    db.commit()
    db.refresh(db_job)
    return db_job


@app.delete("/jobs/{job_id}")
def delete_job(job_id: str, db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    db_job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not db_job:
        raise HTTPException(status_code=404, detail="Job not found")

    db.query(models.Ranking).filter(models.Ranking.job_id == job_id).delete()
    db.delete(db_job)
    db.commit()
    return {"detail": f"Job '{job_id}' and its rankings deleted successfully"}


# ---------- Candidates ----------

@app.post("/candidates", response_model=schemas.CandidateResponse)
def create_candidate(candidate: schemas.CandidateCreate, db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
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
def create_candidates_bulk(candidates: List[schemas.CandidateCreate], update_existing: bool = False,
                       db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    """Insert many records at once. Existing IDs are skipped, or overwritten with ?update_existing=true
    (useful after the parser improves). Updated records keep their old rankings until the job is re-ranked."""
    incoming_ids = [x.candidate_id for x in candidates]
    existing = {
        row.candidate_id: row
        for row in db.query(models.Candidate).filter(models.Candidate.candidate_id.in_(incoming_ids)).all()
    }

    created, updated, skipped, seen_in_batch = [], [], [], set()
    for candidate in candidates:
        record_id = candidate.candidate_id
        if candidate.error:
            skipped.append({"candidate_id": record_id, "reason": f"parser error: {candidate.error}"})
        elif record_id in seen_in_batch:
            skipped.append({"candidate_id": record_id, "reason": "duplicate in batch"})
        elif record_id in existing:
            if update_existing:
                for field, value in cleaned_data(candidate).items():
                    setattr(existing[record_id], field, value)
                updated.append(record_id)
                seen_in_batch.add(record_id)
            else:
                skipped.append({"candidate_id": record_id, "reason": "already exists"})
        else:
            db.add(models.Candidate(**cleaned_data(candidate)))
            created.append(record_id)
            seen_in_batch.add(record_id)

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Batch rejected, nothing was saved: {e.orig}")

    return {
        "created_count": len(created),
        "updated_count": len(updated),
        "skipped_count": len(skipped),
        "created": created,
        "updated": updated,
        "skipped": skipped,
    }


def candidate_search(query, q: Optional[str]):
    """Filter candidates by name, candidate ID or skill (case-insensitive, partial match)."""
    if not q or not q.strip():
        return query
    term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like = f"%{term}%"
    return query.filter(or_(
        models.Candidate.name.ilike(like, escape="\\"),
        models.Candidate.candidate_id.ilike(like, escape="\\"),
        cast(models.Candidate.skills, String).ilike(like, escape="\\"),
    ))


@app.get("/candidates/count")
def count_candidates(q: Optional[str] = None, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_recruiter)):
    return {"total": candidate_search(db.query(func.count(models.Candidate.id)), q).scalar()}


@app.get("/candidates/ids")
def list_candidate_ids(unranked_for: Optional[str] = None, db: Session = Depends(get_db),
                       current_user: dict = Depends(require_recruiter)):
    """Just the candidate IDs, for ranking in batches. With ?unranked_for=<job_id>, only candidates
    who have not been ranked for that job yet."""
    query = db.query(models.Candidate.candidate_id)
    if unranked_for:
        if not db.query(models.Job).filter(models.Job.job_id == unranked_for).first():
            raise HTTPException(status_code=404, detail="Job not found")
        ranked = db.query(models.Ranking.candidate_id).filter(models.Ranking.job_id == unranked_for)
        query = query.filter(~models.Candidate.candidate_id.in_(ranked))
    ids = [cid for (cid,) in query.order_by(models.Candidate.id).all()]
    return {"candidate_ids": ids, "total": len(ids)}


@app.get("/candidates", response_model=List[schemas.CandidateResponse])
def get_all_candidates(skip: int = 0, limit: int = 50, q: Optional[str] = None, db: Session = Depends(get_db),
                       current_user: dict = Depends(require_recruiter)):
    """Candidates, paginated. ?q= searches name, candidate ID and skills."""
    candidates = candidate_search(db.query(models.Candidate), q).order_by(models.Candidate.id).offset(skip).limit(limit).all()
    times = resume_upload_times(db, [c.candidate_id for c in candidates])
    return [candidate_response(c, times.get(c.candidate_id)) for c in candidates]


@app.get("/candidates/{candidate_id}", response_model=schemas.CandidateResponse)
def get_candidate_by_id(candidate_id: str, db: Session = Depends(get_db),
                        current_user: dict = Depends(require_recruiter)):
    candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    times = resume_upload_times(db, [candidate.candidate_id])
    return candidate_response(candidate, times.get(candidate.candidate_id))


@app.put("/candidates/{candidate_id}", response_model=schemas.CandidateResponse)
def update_candidate(candidate_id: str, candidate_update: schemas.CandidateCreate, db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    db_candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == candidate_id).first()
    if not db_candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    for field, value in cleaned_data(candidate_update).items():
        setattr(db_candidate, field, value)

    db.commit()
    db.refresh(db_candidate)
    return db_candidate


@app.delete("/candidates/{candidate_id}")
def delete_candidate(candidate_id: str, db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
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
                            db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    query = db.query(models.Candidate)
    if request.candidate_ids:
        query = query.filter(models.Candidate.candidate_id.in_(request.candidate_ids))
    candidates = query.all()
    if not candidates:
        raise HTTPException(status_code=404, detail="No candidates found to rank")

    score_and_save(db, job, candidates)

    # Return the stored results in Sam's exact output format
    return build_results(db, job_id, limit)


@app.get("/jobs/{job_id}/rankings", response_model=List[schemas.RankingResult])
def get_job_rankings(job_id: str, limit: int = 50, db: Session = Depends(get_db),
                     current_user: dict = Depends(require_recruiter)):
    if not db.query(models.Job).filter(models.Job.job_id == job_id).first():
        raise HTTPException(status_code=404, detail="Job not found")
    return build_results(db, job_id, limit)


RANKING_STATUSES = ("new", "shortlisted", "rejected")


@app.patch("/jobs/{job_id}/rankings/{candidate_id}/status")
def update_ranking_status(job_id: str, candidate_id: str, update: schemas.StatusUpdate,
                          db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    """A recruiter marks a ranked candidate as shortlisted or rejected for one job (or back to new)."""
    if update.status not in RANKING_STATUSES:
        raise HTTPException(status_code=422, detail=f"Status must be one of: {', '.join(RANKING_STATUSES)}")
    ranking = (db.query(models.Ranking)
               .filter(models.Ranking.job_id == job_id, models.Ranking.candidate_id == candidate_id).first())
    if not ranking:
        raise HTTPException(status_code=404, detail="This candidate hasn't been ranked for this job")
    ranking.status = update.status
    ranking.status_updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"job_id": job_id, "candidate_id": candidate_id, "status": ranking.status,
            "status_updated_at": ranking.status_updated_at}


# ---------- Auth ----------

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Failed sign-ins are counted in memory per email and per IP address. After too many failures in the
# window, further attempts are refused with 429 until the oldest failure is older than the window.
# The count resets when the server restarts, which is acceptable for a single small server.
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILURES_PER_EMAIL = 5
LOGIN_MAX_FAILURES_PER_IP = 20
_failed_logins = defaultdict(deque)
_failed_logins_lock = threading.Lock()


def _recent_failures(key: str, now: float) -> deque:
    attempts = _failed_logins[key]
    while attempts and now - attempts[0] > LOGIN_WINDOW_SECONDS:
        attempts.popleft()
    return attempts


def check_login_allowed(email: str, ip: str) -> None:
    now = time.monotonic()
    with _failed_logins_lock:
        for key, limit in ((f"email:{email}", LOGIN_MAX_FAILURES_PER_EMAIL), (f"ip:{ip}", LOGIN_MAX_FAILURES_PER_IP)):
            attempts = _recent_failures(key, now)
            if len(attempts) >= limit:
                wait = LOGIN_WINDOW_SECONDS - (now - attempts[0])
                minutes = max(1, math.ceil(wait / 60))
                raise HTTPException(status_code=429,
                                    detail=f"Too many failed sign-in attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
                                    headers={"Retry-After": str(int(wait) + 1)})


def record_login_failure(email: str, ip: str) -> None:
    now = time.monotonic()
    with _failed_logins_lock:
        for key in (f"email:{email}", f"ip:{ip}"):
            _recent_failures(key, now).append(now)


def clear_login_failures(email: str) -> None:
    with _failed_logins_lock:
        _failed_logins.pop(f"email:{email}", None)


MIN_PASSWORD_LENGTH = 8   # applies to new accounts; existing accounts keep their passwords


@app.post("/auth/signup", response_model=schemas.UserResponse)
def signup(user: schemas.UserCreate, db: Session = Depends(get_db)):
    """Create an account.
    role "recruiter" (the default): requires the invite code set in the RECRUITER_INVITE_CODE environment
    variable, so candidates can't give themselves recruiter access. If the variable isn't set, recruiter
    sign-up is disabled (existing accounts can still log in).
    role "candidate": open to anyone, no invite code. A candidate account can only see its own applications."""
    if user.role not in ("recruiter", "candidate"):
        raise HTTPException(status_code=422, detail="Role must be recruiter or candidate")
    email = user.email.strip()
    if user.role == "recruiter":
        invite_code = os.getenv("RECRUITER_INVITE_CODE")
        if not invite_code:
            raise HTTPException(status_code=403, detail="Recruiter sign-up is disabled")
        if not user.invite_code or not secrets.compare_digest(user.invite_code, invite_code):
            raise HTTPException(status_code=403, detail="Invalid invite code")
    elif not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=422, detail="Please enter a valid email address")
    if len(user.password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(status_code=422, detail=f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if db.query(models.User).filter(func.lower(models.User.email) == email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    new_user = models.User(
        email=email,
        hashed_password=hash_password(user.password),
        role=user.role,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@app.post("/auth/login", response_model=schemas.Token)
def login(request: Request,
          credentials: Optional[schemas.LoginRequest] = Body(None),
          email: Optional[str] = Query(None, include_in_schema=False),
          password: Optional[str] = Query(None, include_in_schema=False),
          db: Session = Depends(get_db)):
    """Log in with {"email": ..., "password": ...} in the request body.
    Credentials in the URL (?email=&password=) are still accepted for older frontend copies,
    but are deprecated: URLs can end up in server logs. Remove this fallback once everyone has updated."""
    if credentials is not None:
        email, password = credentials.email, credentials.password
    if not email or not password:
        raise HTTPException(status_code=422, detail="Email and password are required")
    email_key = email.strip().lower()
    # Render sits behind a proxy, so the caller's address is the first entry of X-Forwarded-For
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (request.client.host if request.client else "unknown")
    check_login_allowed(email_key, ip)
    user = db.query(models.User).filter(func.lower(models.User.email) == email_key).first()
    if not user or not verify_password(password, user.hashed_password):
        record_login_failure(email_key, ip)
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    clear_login_failures(email_key)

    token = create_access_token({"sub": user.email, "role": user.role})
    return {"access_token": token, "token_type": "bearer", "role": user.role}


@app.get("/auth/me")
def who_am_i(current_user: dict = Depends(get_current_user)):
    """The signed-in account's email and role."""
    return current_user


@app.post("/auth/change-password")
def change_password(body: schemas.ChangePasswordRequest, request: Request,
                    current_user: dict = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """Change the signed-in account's password. The current password must be given again, so a stolen
    token alone can't take over the account. Wrong current passwords count towards the same lockout as
    failed logins."""
    email_key = current_user["email"].strip().lower()
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or (request.client.host if request.client else "unknown")
    check_login_allowed(email_key, ip)
    user = db.query(models.User).filter(func.lower(models.User.email) == email_key).first()
    if not user:
        raise HTTPException(status_code=401, detail="Account not found. Please sign in again.")
    if not verify_password(body.current_password, user.hashed_password):
        record_login_failure(email_key, ip)
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if len(body.new_password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(status_code=422, detail=f"New password must be at least {MIN_PASSWORD_LENGTH} characters")
    if verify_password(body.new_password, user.hashed_password):
        raise HTTPException(status_code=422, detail="New password must be different from the current one")
    user.hashed_password = hash_password(body.new_password)
    db.commit()
    clear_login_failures(email_key)
    return {"message": "Password changed"}




# ======================================================================
# Raw uploads: frontend -> backend -> Sannidhi's cleaning -> candidates / jobs
# ======================================================================

import io
import uuid

from fastapi import UploadFile, File, Form

# ---------- Sannidhi's cleaning functions ----------
# Where the backend looks for parse_resume_text(text) and parse_jd_text(text).
# If her file is somewhere else, only these two settings change.
CLEANING_DIR = Path(__file__).resolve().parent.parent / "data"   # folder, relative to the repo root
RESUME_MODULE = "parse_resume"                                   # data/parse_resume.py
JD_MODULE = "parse_jd"                                           # data/parse_jd.py

sys.path.append(str(CLEANING_DIR))
try:
    CLEANERS = {
        "resume": importlib.import_module(RESUME_MODULE).parse_resume_text,
        "job": importlib.import_module(JD_MODULE).parse_jd_text,
    }
    CLEANING_IMPORT_ERROR = None
except Exception as e:
    # The rest of the API keeps working; uploads just stay pending until this is fixed.
    CLEANERS = None
    CLEANING_IMPORT_ERROR = f"{type(e).__name__}: {e}"

MAX_UPLOAD_BYTES = 5 * 1024 * 1024   # 5 MB


@app.get("/health/cleaning")
def cleaning_health():
    return {"cleaning_pipeline": "loaded" if CLEANERS else f"not available ({CLEANING_IMPORT_ERROR})"}


def extract_pdf_text(data: bytes) -> str:
    """Pull the text out of a PDF. Returns "" for scanned/image-only PDFs."""
    import pdfplumber   # imported here so a pdfplumber problem only affects PDF uploads, not the whole API
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join((page.extract_text() or "") for page in pdf.pages).strip()


async def read_pdf_upload(file: UploadFile) -> str:
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File is too large (max 5 MB)")
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file")
    try:
        return extract_pdf_text(data)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read this PDF")


def find_existing_candidate(db: Session, upload: models.Upload) -> Optional[str]:
    """The candidate an earlier resume upload belongs to, if this resume is the same person:
    the same email address appears in both resumes, or the text is identical.
    Returns that candidate_id, or None for a new person."""
    earlier = (db.query(models.Upload.candidate_id)
               .join(models.Candidate, models.Candidate.candidate_id == models.Upload.candidate_id)
               .filter(models.Upload.upload_type == "resume", models.Upload.status == "processed",
                       models.Upload.id != upload.id))
    match = EMAIL_PATTERN.search(upload.raw_text or "")
    if match:
        email = match.group(0).lower()
        hit = (earlier.filter(func.strpos(func.lower(models.Upload.raw_text), email) > 0)
               .order_by(models.Upload.created_at.desc()).first())
        if hit:
            return hit[0]
    hit = earlier.filter(models.Upload.raw_text == upload.raw_text).order_by(models.Upload.created_at.desc()).first()
    return hit[0] if hit else None


def mark_failed(upload: models.Upload, message: str) -> None:
    upload.status = "failed"
    upload.error = message
    upload.processed_at = datetime.now(timezone.utc)


def clean_upload(db: Session, upload: models.Upload) -> None:
    """Run Sannidhi's cleaning on one upload and store the result.
    Success -> saved into candidates / jobs, upload marked processed and linked.
    Failure -> upload marked failed with the reason. Does not commit."""
    if not upload.raw_text:
        mark_failed(upload, "No extractable text. Please upload a text-based PDF or paste the job description.")
        return
    if CLEANERS is None:
        return   # cleaning code not available: leave it pending, POST /uploads/process picks it up later

    try:
        result = CLEANERS[upload.upload_type](upload.raw_text)
    except Exception as e:
        mark_failed(upload, f"Cleaning failed: {e}")
        return

    if result.get("error"):
        mark_failed(upload, str(result["error"]))
        return

    try:
        if upload.upload_type == "resume":
            cleaned = schemas.CandidateCreate.model_validate(result)
            duplicate_of = find_existing_candidate(db, upload)
            if duplicate_of and duplicate_of != cleaned.candidate_id:
                cleaned.candidate_id = duplicate_of   # same person as an earlier upload: keep one candidate
            upload.duplicate = duplicate_of is not None   # not stored; reported back in this response only
            existing = db.query(models.Candidate).filter(models.Candidate.candidate_id == cleaned.candidate_id).first()
            if existing:   # same resume uploaded again: refresh it with the latest cleaning
                for field, value in cleaned.model_dump(exclude={"error"}).items():
                    setattr(existing, field, value)
            else:
                db.add(models.Candidate(**cleaned.model_dump(exclude={"error"})))
            upload.candidate_id = cleaned.candidate_id
        else:
            cleaned = schemas.JobCreate.model_validate(result)
            existing = db.query(models.Job).filter(models.Job.job_id == cleaned.job_id).first()
            if existing:
                for field, value in cleaned.model_dump(exclude={"error"}).items():
                    setattr(existing, field, value)
            else:
                db.add(models.Job(**cleaned.model_dump(exclude={"error"})))
            upload.job_id = cleaned.job_id
    except ValidationError as e:
        mark_failed(upload, f"Cleaned data doesn't match the expected format: {e}")
        return

    upload.status = "processed"
    upload.error = None
    upload.processed_at = datetime.now(timezone.utc)


def save_and_clean(db: Session, upload_type: str, raw_text: str, filename: Optional[str] = None,
                   applied_job_id: Optional[str] = None, consent: bool = False,
                   user_email: Optional[str] = None) -> models.Upload:
    # 1. Store the raw upload first, so it's kept even if cleaning fails
    upload = models.Upload(
        upload_id=f"UPL-{uuid.uuid4().hex[:12].upper()}",
        upload_type=upload_type,
        filename=filename,
        raw_text=raw_text,
        applied_job_id=applied_job_id,
        consent_at=datetime.now(timezone.utc) if consent else None,
        user_email=user_email,
    )
    db.add(upload)
    db.commit()

    # 2. Clean it straight away and store the cleaned record
    clean_upload(db, upload)
    db.commit()
    db.refresh(upload)
    return upload


def candidate_match(db: Session, upload: models.Upload) -> Optional[dict]:
    """The candidate's own stored score for the job they applied to (no rank, no other candidates)."""
    if upload.upload_type != "resume" or not upload.candidate_id or not upload.applied_job_id:
        return None
    row = (
        db.query(models.Ranking, models.Job.title)
        .join(models.Job, models.Job.job_id == models.Ranking.job_id)
        .filter(models.Ranking.job_id == upload.applied_job_id,
                models.Ranking.candidate_id == upload.candidate_id)
        .first()
    )
    if not row:
        return None
    ranking, job_title = row
    match = {"job_id": ranking.job_id, "job_title": job_title}
    match.update({f: getattr(ranking, f) for f in RESULT_FIELDS})
    return match


def upload_result(db: Session, upload: models.Upload, match_error: Optional[str] = None) -> dict:
    result = schemas.UploadStatus.model_validate(upload).model_dump()
    result["match"] = candidate_match(db, upload)
    if upload.applied_job_id:
        result["applied_job_title"] = db.query(models.Job.title).filter(models.Job.job_id == upload.applied_job_id).scalar()
    result["match_error"] = match_error
    result["duplicate"] = bool(getattr(upload, "duplicate", False))
    return result


def finish_resume_upload(db: Session, raw_text: str, filename: Optional[str], job_id: Optional[str],
                         user_email: Optional[str] = None) -> dict:
    """Store and clean the resume, then score this one candidate against the job they applied to."""
    upload = save_and_clean(db, "resume", raw_text, filename=filename, applied_job_id=job_id, consent=True,
                            user_email=user_email)

    match_error = None
    if upload.status == "processed" and job_id:
        job = db.query(models.Job).filter(models.Job.job_id == job_id).first()
        candidate = db.query(models.Candidate).filter(models.Candidate.candidate_id == upload.candidate_id).first()
        try:
            score_and_save(db, job, [candidate])
        except HTTPException as e:
            # The resume itself is saved; only the score is missing. Recruiters can rank the job later.
            db.rollback()
            match_error = f"Your resume was saved, but the match score could not be calculated right now ({e.detail})."
    return upload_result(db, upload, match_error)


# ---------- Frontend (Chinmay) ----------

@app.post("/uploads/resume", response_model=schemas.UploadResult, status_code=status.HTTP_201_CREATED)
async def upload_resume(file: UploadFile = File(...), job_id: Optional[str] = Form(None),
                        consent: bool = Form(False), db: Session = Depends(get_db),
                        current_user: Optional[dict] = Depends(get_optional_user)):
    """A candidate (or a recruiter on their behalf) uploads a resume PDF for a specific job. No login needed.
    job_id is required: every application is for one job, so it always gets a match score.
    If a candidate account is signed in, the application is saved to that account (GET /me/applications).
    consent=true is required: the candidate (or, for a recruiter upload, the candidate via the recruiter)
    agrees to the resume being processed and stored; the time is recorded on the upload.
    The response says whether cleaning succeeded (processed) or why it failed, and, when a job
    was chosen, includes the candidate's own match score and explanation (never their rank)."""
    if not consent:
        raise HTTPException(status_code=400, detail="Please agree to your resume being processed and stored before uploading.")
    if not job_id or not job_id.strip():
        raise HTTPException(status_code=400, detail="Please select the job you're applying for.")
    job_id = job_id.strip()
    if not db.query(models.Job).filter(models.Job.job_id == job_id).first():
        raise HTTPException(status_code=404, detail="Job not found")

    raw_text = await read_pdf_upload(file)
    # Cleaning and scoring are slow, blocking work: run them off the event loop so other requests keep flowing
    # Only a candidate's own account owns an application; a recruiter adding someone else's resume does not
    user_email = current_user["email"] if current_user and current_user.get("role") == "candidate" else None
    return await run_in_threadpool(finish_resume_upload, db, raw_text, file.filename, job_id, user_email)


@app.get("/me/applications", response_model=List[schemas.UploadResult])
def my_applications(db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    """The signed-in candidate's own applications, newest first, each with their own score (never a rank)."""
    uploads = (db.query(models.Upload)
               .filter(models.Upload.upload_type == "resume", models.Upload.user_email == current_user["email"])
               .order_by(models.Upload.created_at.desc()).limit(100).all())
    return [upload_result(db, upload) for upload in uploads]


@app.post("/uploads/job", response_model=schemas.UploadStatus, status_code=status.HTTP_201_CREATED)
async def upload_job(file: Optional[UploadFile] = File(None), text: Optional[str] = Form(None),
                     db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    """A recruiter uploads a JD as a PDF or pastes it as text. Login required."""
    if file is not None and file.filename:
        raw_text = await read_pdf_upload(file)
        filename = file.filename
    elif text and text.strip():
        raw_text = text.strip()
        filename = None
    else:
        raise HTTPException(status_code=400, detail="Upload a PDF or paste the job description text")

    return save_and_clean(db, "job", raw_text, filename=filename)


@app.get("/uploads/{upload_id}", response_model=schemas.UploadResult)
def get_upload_status(upload_id: str, db: Session = Depends(get_db)):
    """Status of an upload. The upload_id works as a private receipt: for a resume uploaded for a job,
    it also returns that candidate's own match score and explanation."""
    upload = db.query(models.Upload).filter(models.Upload.upload_id == upload_id).first()
    if not upload:
        raise HTTPException(status_code=404, detail="Upload not found")
    return upload_result(db, upload)


# ---------- Privacy: data retention ----------
# RETENTION_DAYS (environment variable) = how long uploaded resumes are kept. Unset or 0 = kept until deleted.
# When set, resumes older than that are removed at startup, together with the candidate and their rankings
# (unless the same candidate uploaded again more recently). Bulk-imported candidates have no upload and are never touched.

def retention_days() -> int:
    try:
        return max(0, int(os.getenv("RETENTION_DAYS") or 0))
    except ValueError:
        return 0


def purge_expired_resumes(db: Session, days: int, dry_run: bool = True) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    old_uploads = (db.query(models.Upload)
                   .filter(models.Upload.upload_type == "resume", models.Upload.created_at < cutoff).all())
    old_ids = {u.candidate_id for u in old_uploads if u.candidate_id}
    recent_ids = {cid for (cid,) in db.query(models.Upload.candidate_id).filter(
        models.Upload.upload_type == "resume", models.Upload.created_at >= cutoff,
        models.Upload.candidate_id.in_(old_ids))} if old_ids else set()
    expired_ids = old_ids - recent_ids
    rankings = (db.query(func.count(models.Ranking.id)).filter(models.Ranking.candidate_id.in_(expired_ids)).scalar()
                if expired_ids else 0)
    summary = {"retention_days": days, "cutoff": cutoff, "dry_run": dry_run,
               "resume_uploads": len(old_uploads), "candidates": len(expired_ids), "rankings": rankings}
    if not dry_run:
        if expired_ids:
            db.query(models.Ranking).filter(models.Ranking.candidate_id.in_(expired_ids)).delete(synchronize_session=False)
            db.query(models.Candidate).filter(models.Candidate.candidate_id.in_(expired_ids)).delete(synchronize_session=False)
        if old_uploads:
            db.query(models.Upload).filter(models.Upload.id.in_([u.id for u in old_uploads])).delete(synchronize_session=False)
        db.commit()
    return summary


@app.get("/privacy")
def privacy_settings():
    """Public: how long resumes are kept, so the upload form can tell candidates."""
    days = retention_days()
    return {"retention_days": days or None}


@app.post("/admin/retention/purge")
def purge_expired(dry_run: bool = True, days: Optional[int] = None, db: Session = Depends(get_db),
                  current_user: dict = Depends(require_recruiter)):
    """Remove resumes older than the retention period. Defaults to a dry run that only reports
    what would be deleted; send ?dry_run=false to delete. ?days= overrides RETENTION_DAYS."""
    days = days if days is not None else retention_days()
    if not days or days < 1:
        raise HTTPException(status_code=400, detail="Set RETENTION_DAYS on the server or pass ?days= (at least 1)")
    return purge_expired_resumes(db, days, dry_run=dry_run)


def purge_on_startup() -> None:
    days = retention_days()
    if not days:
        return
    db = SessionLocal()
    try:
        summary = purge_expired_resumes(db, days, dry_run=False)
        print(f"Retention: removed {summary['resume_uploads']} resume uploads and {summary['candidates']} candidates older than {days} days")
    except Exception as e:
        db.rollback()
        print(f"Retention purge skipped: {type(e).__name__}: {e}")
    finally:
        db.close()


purge_on_startup()


# ---------- Maintenance ----------

@app.get("/uploads", response_model=List[schemas.UploadStatus])
def list_uploads(upload_type: Optional[str] = None, upload_status: Optional[str] = None,
                 skip: int = 0, limit: int = 50,
                 db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    """All uploads, newest first. Filter with ?upload_type=resume|job and ?upload_status=pending|processed|failed."""
    query = db.query(models.Upload)
    if upload_type:
        query = query.filter(models.Upload.upload_type == upload_type)
    if upload_status:
        query = query.filter(models.Upload.status == upload_status)
    return query.order_by(models.Upload.created_at.desc(), models.Upload.id.desc()).offset(skip).limit(limit).all()


@app.post("/uploads/process")
def process_uploads(upload_type: Optional[str] = None, include_failed: bool = False, limit: int = 100,
                    db: Session = Depends(get_db), current_user: dict = Depends(require_recruiter)):
    """Re-run cleaning on stored raw uploads: pending ones (e.g. the cleaning code was unavailable),
    plus failed ones with ?include_failed=true (e.g. after the parser was improved)."""
    if CLEANERS is None:
        raise HTTPException(status_code=503, detail=f"Cleaning pipeline not available: {CLEANING_IMPORT_ERROR}")

    statuses = ["pending", "failed"] if include_failed else ["pending"]
    query = db.query(models.Upload).filter(models.Upload.status.in_(statuses))
    if upload_type:
        query = query.filter(models.Upload.upload_type == upload_type)
    uploads = query.order_by(models.Upload.created_at).limit(limit).all()

    counts = {"processed": 0, "failed": 0}
    for upload in uploads:
        clean_upload(db, upload)
        db.commit()
        counts[upload.status] = counts.get(upload.status, 0) + 1

    return {"checked": len(uploads), **counts}