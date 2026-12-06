"""Single source of truth for Google Sheets tab schemas."""

FORM_FIELDS = (
    "full_name",
    "email",
    "phone",
    "linkedin",
    "github",
    "portfolio",
    "career_objective",
    "education",
    "skills",
    "projects",
    "certifications",
    "internships",
    "achievements",
    "languages",
)

RESUME_DATA_FIELDS = ("mode", *FORM_FIELDS)

SUBMISSIONS_HEADERS = [
    "submission_id",
    "submitted_at",
    "mode",
    "status",
    "failed_step",
    "model_used",
    *FORM_FIELDS,
    "form_json",
]

EVENTS_HEADERS = [
    "submission_id",
    "timestamp",
    "step",
    "result",
    "detail",
]

SHEET_HEADERS = {
    "Submissions": SUBMISSIONS_HEADERS,
    "Events": EVENTS_HEADERS,
}
