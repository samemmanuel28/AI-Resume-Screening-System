from datetime import datetime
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
    uploaded_at: Optional[datetime] = None   # when the candidate uploaded their resume (None for bulk-imported records)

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
    uploaded_at: Optional[datetime] = None   # when the candidate uploaded their resume (None for bulk-imported records)
    status: str = "new"                      # recruiter's decision: new / shortlisted / rejected


class StatusUpdate(BaseModel):
    status: str                              # new / shortlisted / rejected


class RankRequest(BaseModel):
    candidate_ids: Optional[List[str]] = None   # None = rank every candidate in the database


# ---------- Users / auth ----------

class UserCreate(BaseModel):
    email: str
    password: str
    invite_code: Optional[str] = None     # recruiters only: must match RECRUITER_INVITE_CODE on the server
    role: str = "recruiter"               # "recruiter" (needs the invite code) or "candidate" (open sign-up)


class LoginRequest(BaseModel):
    email: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UserResponse(BaseModel):
    id: int
    email: str
    role: str

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str
    role: str = "recruiter"               # lets the frontend show the candidate or the recruiter view




# ---------- Raw uploads ----------


class UploadStatus(BaseModel):
    """What the frontend sees about an upload (no raw text)."""
    upload_id: str
    upload_type: str
    filename: Optional[str] = None
    status: str
    error: Optional[str] = None
    applied_job_id: Optional[str] = None
    candidate_id: Optional[str] = None
    job_id: Optional[str] = None
    created_at: datetime
    processed_at: Optional[datetime] = None
    consent_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PendingUpload(BaseModel):
    """What Sannidhi's cleaning script receives."""
    upload_id: str
    upload_type: str
    filename: Optional[str] = None
    raw_text: str
    applied_job_id: Optional[str] = None

    class Config:
        from_attributes = True


# ---------- What a candidate sees about their own application ----------

class CandidateMatch(BaseModel):
    """A candidate's own score for the job they applied to: Sam's output without rank or other candidates."""
    job_id: str
    job_title: str
    overall_score: float
    score_breakdown: ScoreBreakdown
    matched_required_skills: List[str]
    missing_required_skills: List[str]
    matched_preferred_skills: List[str]
    missing_preferred_skills: List[str]
    candidate_experience: Optional[float] = None
    required_experience: Optional[float] = None
    explanation: Explanation


class UploadResult(UploadStatus):
    """Upload status plus, for a resume uploaded for a job, the candidate's own match."""
    match: Optional[CandidateMatch] = None
    match_error: Optional[str] = None     # why no match could be calculated (e.g. ML pipeline unavailable)
    duplicate: bool = False               # this resume matched an existing candidate, whose profile was updated
    applied_job_title: Optional[str] = None   # title of the job applied for, for the candidate's list of applications
