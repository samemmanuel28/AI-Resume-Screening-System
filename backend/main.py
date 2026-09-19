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