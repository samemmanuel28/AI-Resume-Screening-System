from pydantic import BaseModel
from typing import List, Optional


# ---------- Shared pieces of Sannidhi's format ----------

class Skill(BaseModel):
    raw: str
    normalized: str


class RequiredExperience(BaseModel):
    min_years: Optional[float] = None     # null when the JD doesn't state years
    raw_text: str = ""


# ---------- Jobs ----------

class JobBase(BaseModel):
    job_id: str
    title: str
    required_skills: List[Skill] = []
    preferred_skills: List[Skill] = []
    required_experience: RequiredExperience = RequiredExperience()
    education: List[dict] = []
    description: str = ""


class JobCreate(JobBase):
    error: Optional[str] = None           # from Sannidhi's parser; must be null to be saved


class JobResponse(JobBase):
    id: int

    class Config:
        from_attributes = True


# ---------- Candidates ----------

class CandidateBase(BaseModel):
    candidate_id: str
    name: str
    summary: str = ""
    skills: List[Skill] = []
    education: List[dict] = []
    experience: List[dict] = []
    projects: List[dict] = []
    certifications: List[dict] = []


class CandidateCreate(CandidateBase):
    error: Optional[str] = None           # from Sannidhi's parser; must be null to be saved


class CandidateResponse(CandidateBase):
    id: int

    class Config:
        from_attributes = True


# ---------- Ranking results: exactly the shape of Sam's run_resume_screening() output ----------

class ScoreBreakdown(BaseModel):
    required_skills: float
    preferred_skills: float
    experience: float
    education: float
    tfidf_similarity: float
    semantic_similarity: float


class Explanation(BaseModel):
    strengths: List[str]
    skill_gaps: List[str]
    matched_required_skills: List[str]
    missing_required_skills: List[str]
    matched_preferred_skills: List[str]
    missing_preferred_skills: List[str]


class PipelineOutput(BaseModel):
    """One item of the list returned by Sam's run_resume_screening(). Used to check his output before saving."""
    candidate_id: str
    job_id: str
    overall_score: float
    score_breakdown: ScoreBreakdown
    matched_required_skills: List[str]
    missing_required_skills: List[str]
    matched_preferred_skills: List[str]
    missing_preferred_skills: List[str]
    candidate_experience: Optional[float] = None
    required_experience: Optional[float] = None
    explanation: Explanation
    candidate_name: Optional[str] = None
    rank: Optional[int] = None


class RankingResult(PipelineOutput):
    """What the frontend receives: the same fields, with name and rank always filled in."""
    candidate_name: str
    rank: int


class RankRequest(BaseModel):
    candidate_ids: Optional[List[str]] = None   # None = rank every candidate in the database


# ---------- Users / auth ----------

class UserCreate(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    role: str

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str
