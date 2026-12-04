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
        "certifications": "cloud computing and pythin in dsa in nptel",
        "projects": "resume helper using python and jinja2",
        "skills": "python, html, css",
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
