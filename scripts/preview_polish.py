import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.renderer import render_resume_html
from app.resume_service import build_resume


async def main() -> None:
    sample_form = {
        "full_name": "NITHESH p",
        "email": "nithesh@example.com",
        "career_objective": "want internship in software development and ai",
        "education": "btech ai and ds velammal engineering college 2024-2028 cgpa 8.02",
        "skills": "pyhton, sql, c, java, javascript, html css, flask basic, git github, n8n",
        "projects": (
            "resume maker - fastapi gemini google sheets telegram sends resume by email\n"
            "cancer prediction ml flask\n"
            "daily motivator n8n telegram quotes 6am 6pm"
        ),
        "certifications": "nptel cloud computing 12 week; python dsa nptel",
        "internships": "none",
        "achievements": "",
        "languages": "tamil native, english",
    }
    resume, info = await build_resume(sample_form)
    print("Build info:")
    print(json.dumps(info, ensure_ascii=False, indent=2))
    print("Verifier problems:")
    print(json.dumps(info.get("problems", {}), ensure_ascii=False, indent=2))

    preview_path = PROJECT_ROOT / "preview_polish.html"
    preview_path.write_text(render_resume_html(resume), encoding="utf-8")
    print(f"Wrote {preview_path}")


if __name__ == "__main__":
    asyncio.run(main())