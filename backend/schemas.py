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