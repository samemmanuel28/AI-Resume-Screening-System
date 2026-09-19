from fastapi import FastAPI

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

@app.post("/jobs", response_model=schemas.JobResponse)
def create_job(job: schemas.JobCreate, db: Session = Depends(get_db)):
    db_job = models.Job(**job.dict())
    db.add(db_job)
    db.commit()
    db.refresh(db_job)
    return db_job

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
    db_candidate = models.Candidate(**candidate.dict())
    db.add(db_candidate)
    db.commit()
    db.refresh(db_candidate)
    return db_candidate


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


@app.get("/rankings", response_model=List[schemas.RankingResponse])
def get_all_rankings(db: Session = Depends(get_db)):
    return db.query(models.Ranking).all()


@app.get("/rankings/{ranking_id}", response_model=schemas.RankingResponse)
def get_ranking_by_id(ranking_id: int, db: Session = Depends(get_db)):
    ranking = db.query(models.Ranking).filter(models.Ranking.id == ranking_id).first()
    if not ranking:
        raise HTTPException(status_code=404, detail="Ranking not found")
    return ranking