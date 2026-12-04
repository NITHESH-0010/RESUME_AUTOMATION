from pydantic import BaseModel, Field


class Contact(BaseModel):
    full_name: str
    email: str
    phone: str | None = None
    linkedin: str | None = None
    github: str | None = None
    portfolio: str | None = None


class EducationItem(BaseModel):
    degree: str | None = None
    institution: str | None = None
    years: str | None = None
    cgpa: str | None = None


class ProjectItem(BaseModel):
    name: str
    description: str | None = None
    tools: list[str] = Field(default_factory=list)


class InternshipItem(BaseModel):
    role: str | None = None
    company: str | None = None
    duration: str | None = None
    description: str | None = None


class CertificationItem(BaseModel):
    name: str
    issuer: str | None = None
    year: str | None = None
    details: str | None = None


class ResumeData(BaseModel):
    contact: Contact
    career_objective: str = ""
    education: list[EducationItem] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    internships: list[InternshipItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
