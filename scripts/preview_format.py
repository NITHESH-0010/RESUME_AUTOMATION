import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.renderer import render_resume_html
from app.resume_builder import build_resume_from_form


def main() -> None:
    sample_form = {
        "full_name": "Casey Example",
        "email": "casey@example.com",
        "phone": "+1 555 010 2020",
        "linkedin": "linkedin.com/in/casey-example",
        "skills": "Python, SQL, HTML",
        "career_objective": "Seeking a software development role.",
        "education": "B.Tech in Computer Science",
        "projects": "Sample web application",
        "certifications": "Python Fundamentals; Database Basics",
        "achievements": "Completed a sample project",
        "languages": "English, Spanish",
    }
    resume = build_resume_from_form(sample_form)
    html = render_resume_html(resume)
    preview_path = PROJECT_ROOT / "preview.html"
    preview_path.write_text(html, encoding="utf-8")
    print(f"Wrote {preview_path}")


if __name__ == "__main__":
    main()
