from pydantic import BaseModel
from typing import List, Optional

class JobBase(BaseModel):
    job_id: str
    title: str
    required_skills: List[str]
    preferred_skills: Optional[List[str]] = None
    required_experience: Optional[int] = None
    education: Optional[List[str]] = None
    description: Optional[str] = None

class JobCreate(JobBase):
    pass

class JobResponse(JobBase):
    id: int

    class Config:
        from_attributes = True

class CandidateBase(BaseModel):
    candidate_id: str
    name: str
    summary: Optional[str] = None
    skills: List[str]
    education: Optional[List[dict]] = None
    experience: Optional[List[dict]] = None
    projects: Optional[List[dict]] = None
    certifications: Optional[List[dict]] = None
    

class CandidateCreate(CandidateBase):
    pass

class CandidateResponse(CandidateBase):
    id: int
    class Config:
        from_attributes = True


class RankingBase(BaseModel):
    job_id: str
    candidate_id: str
    required_matched_skills: Optional[List[str]] = None
    required_missing_skills: Optional[List[str]] = None
    required_match_percentage: Optional[int] = None
    preferred_matched_skills: Optional[List[str]] = None
    preferred_missing_skills: Optional[List[str]] = None
    preferred_match_percentage: Optional[int] = None
    experience_score: Optional[int] = None
    candidate_experience_years: Optional[int] = None
    required_experience_years: Optional[int] = None
    tfidf_similarity: Optional[int] = None
    final_score: Optional[int] = None

class RankingCreate(RankingBase):
    pass

class RankingResponse(RankingBase):
    id: int
    class Config:
        from_attributes = True

class UserCreate(BaseModel):
    email: str
    password: str
    role: str = "recruiter"

class UserResponse(BaseModel):
    id: int
    email: str
    role: str

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str