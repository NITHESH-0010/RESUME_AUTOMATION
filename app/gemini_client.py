"""
Builds the same prompt the n8n "Build Gemini Prompt" node built, sends it to
Gemini, and extracts/validates the returned HTML — same logic as the
"Extract & Validate Resume HTML" Code node.
"""
import logging

import httpx
from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type

from app.config import settings

logger = logging.getLogger("resume_automation.gemini")

GEMINI_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


class GeminiError(RuntimeError):
    pass


def build_prompt(data: dict) -> str:
    return f"""You are a world-class ATS Resume Writer, Senior Technical Recruiter, Hiring Manager, Career Coach, and Professional Resume Designer.

Your task is to create an exceptionally professional, ATS-optimized, recruiter-friendly resume using the candidate information provided below.

OBJECTIVE:
Create a premium-quality resume suitable for internships and entry-level roles in Artificial Intelligence, Data Science, Machine Learning, Software Development, Data Analytics, and related technology domains.

CONTENT INSTRUCTIONS:
1. Create a powerful Professional Summary that highlights technical strengths, problem-solving ability, learning mindset, and career aspirations.
2. Rewrite and enhance all provided content professionally. Do not simply copy raw user input.
3. Make project descriptions highly professional by including: Project Objective, Technologies Used, Key Features, Impact and Outcomes.
4. Organize the resume into this exact order: Header, Contact Information, Professional Summary, Education, Technical Skills, Projects, Certifications, Internships / Experience, Achievements, Leadership & Extracurricular Activities, Languages.
5. If Certifications, Experience, or Achievements are missing, intelligently create professional placeholders.
6. Use strong action verbs (Developed, Designed, Implemented, Built, Optimized, Engineered, Automated, Analyzed, Created, Integrated, Deployed).
7. ATS OPTIMIZATION: naturally include keywords common in AI Engineer, Data Scientist, ML Engineer, Data Analyst, and Software Developer job descriptions.
8. Keep the whole resume to roughly 1-2 A4 pages — be concise, not padded.

DESIGN INSTRUCTIONS:
9. Modern, clean, corporate appearance: white background, one accent color (#2563EB) used only for the name and section heading underlines, black/dark-gray body text, generous whitespace, clear visual hierarchy between section headings and body text.
10. Section headings: use a heading tag (h2) followed by a thin colored bottom border (border-bottom: 2px solid #2563EB; padding-bottom: 4px) — do not use colored background boxes behind headings.
11. Lists: use plain <ul><li> bullet lists for skills, achievements, and project bullet points — do not build custom bullets with flexbox or icons/emoji.

RENDERING & ATS-SAFETY CONSTRAINTS (CRITICAL — read carefully, violating these WILL break the output):
This HTML is rendered to PDF by WeasyPrint (not a browser) and may later be parsed by real ATS software when a recruiter uploads it. Both of those have limited/strict layout support, so the entire document must use a SINGLE-COLUMN, top-to-bottom layout with no exceptions:
12. FONTS: use ONLY "Arial", "Helvetica", "Georgia", "Times New Roman", or generic "sans-serif"/"serif". Never link, @import, or reference Google Fonts or any external stylesheet/font file — external resources are unreliable in this renderer and cause fallback-font width mismatches that make text overlap.
13. NO multi-column layout anywhere, including in Skills or Education sections — no CSS flexbox (display:flex), no CSS grid (display:grid), and no <table> elements used for visual layout. Tables can reorder text unpredictably when parsed by real ATS software, so avoid them even though this is being rendered to PDF, not just for the renderer's sake. Stack every section strictly top-to-bottom, full width.
14. HEADER STRUCTURE: put the candidate's name in one <h1> on its own line. Immediately below it, put ALL contact details (phone, email, LinkedIn, GitHub, portfolio) as plain text inside a SINGLE <p>, separated by " | " (space, pipe, space) — no nested divs, no flexbox, no columns. This is the only header layout guaranteed not to overlap.
15. SPACING: never set a fixed pixel `height` on any element containing text — text length varies and a fixed height causes overflow/overlap. Use `padding`/`margin` for spacing; let height be automatic everywhere.
16. POSITIONING: never use `position: absolute` or `position: fixed`. Every element must sit in normal top-to-bottom document flow.
17. Return ONLY a complete, valid HTML document with CSS inside a single <style> tag. No markdown, no code fences, no explanations before or after — the entire response must be valid HTML starting with <!DOCTYPE html> or <html>.

Candidate Information:
Name: {data['full_name']}
Email: {data['email']}
Phone: {data['phone']}
LinkedIn: {data['linkedin']}
GitHub: {data['github']}
Portfolio: {data['portfolio']}
Career Objective: {data['career_objective']}
Education: {data['education']}
Skills: {data['skills']}
Projects: {data['projects']}
Certifications: {data['certifications']}
Internships: {data['internships']}
Achievements: {data['achievements']}
Languages: {data['languages']}"""

@retry(
    stop=stop_after_attempt(3),
    wait=wait_fixed(3),
    retry=retry_if_exception_type((httpx.HTTPError, GeminiError)),
    reraise=True,
)
async def _call_gemini(prompt: str) -> dict:
    if not settings.gemini_api_key:
        raise GeminiError("GEMINI_API_KEY is not set.")

    url = GEMINI_URL_TEMPLATE.format(model=settings.gemini_model)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4},
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": settings.gemini_api_key,
    }

    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        if response.status_code >= 400:
            raise GeminiError(f"Gemini API error {response.status_code}: {response.text[:500]}")
        return response.json()


def _extract_html(response: dict) -> str:
    try:
        html = response["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise GeminiError(
            f"Gemini API did not return valid resume content: {str(response)[:500]}"
        )

    html = html.strip()
    # Strip accidental markdown code fences if the model adds them.
    if html.lower().startswith("```html"):
        html = html[7:]
    if html.endswith("```"):
        html = html[:-3]
    html = html.strip()

    if "<html" not in html.lower():
        raise GeminiError("Gemini response did not contain a valid HTML document.")

    return html


async def generate_resume_html(data: dict) -> str:
    prompt = build_prompt(data)
    logger.info("Calling Gemini for submission %s", data["submission_id"])
    response = await _call_gemini(prompt)
    return _extract_html(response)
