# """
# Converts resume HTML to a PDF using WeasyPrint — runs entirely inside
# this app's own process, no separate PDF-conversion service required.

# This replaces an earlier Gotenberg-based approach: on a free hosting
# tier with two separate services (app + Gotenberg), the Gotenberg
# service's own sleep/wake behavior behind Render's proxy caused
# persistent, hard-to-diagnose 429 responses that never reached
# Gotenberg's own application logs. Rendering the PDF in-process removes
# that entire class of problem — there's nothing else that needs to be
# awake or reachable.
# """
# import asyncio
# import logging

# from weasyprint import HTML

# logger = logging.getLogger("resume_automation.pdf")


# class PdfError(RuntimeError):
#     pass


# def _render_sync(html: str) -> bytes:
#     return HTML(string=html).write_pdf()


# async def html_to_pdf(html: str) -> bytes:
#     logger.info("Rendering resume HTML to PDF with WeasyPrint")
#     try:
#         # WeasyPrint is synchronous/CPU-bound; run it off the event loop.
#         return await asyncio.to_thread(_render_sync, html)
#     except Exception as exc:
#         raise PdfError(f"WeasyPrint rendering failed: {exc}") from exc



"""
Converts resume HTML to a PDF using WeasyPrint.

WeasyPrint runs in a short-lived child process so that all the memory it
uses (Pango/Cairo/fonts) is returned to the OS when it finishes. Only one
PDF is rendered at a time, so concurrent submissions can't push the
instance over its memory limit.

This replaces an earlier Gotenberg-based approach: on a free hosting
tier with two separate services (app + Gotenberg), the Gotenberg
service's own sleep/wake behavior behind Render's proxy caused
persistent 429 responses. Rendering locally removes that problem.
"""
import asyncio
import logging
import subprocess
import sys

logger = logging.getLogger("resume_automation.pdf")

_RENDER_TIMEOUT_SECONDS = 90

# Created lazily so it binds to the running event loop
_pdf_sem: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _pdf_sem
    if _pdf_sem is None:
        _pdf_sem = asyncio.Semaphore(1)
    return _pdf_sem


class PdfError(RuntimeError):
    pass


# Runs inside the child process: read HTML from stdin, write PDF to stdout
_CHILD_SCRIPT = (
    "import sys; "
    "from weasyprint import HTML; "
    "sys.stdout.buffer.write(HTML(string=sys.stdin.buffer.read().decode('utf-8')).write_pdf())"
)


def _render_sync(html: str) -> bytes:
    result = subprocess.run(
        [sys.executable, "-c", _CHILD_SCRIPT],
        input=html.encode("utf-8"),
        capture_output=True,
        timeout=_RENDER_TIMEOUT_SECONDS,
        check=True,
    )
    return result.stdout


async def html_to_pdf(html: str) -> bytes:
    logger.info("Rendering resume HTML to PDF with WeasyPrint (subprocess)")
    async with _get_semaphore():
        try:
            return await asyncio.to_thread(_render_sync, html)
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode("utf-8", errors="replace")[-500:]
            raise PdfError(f"WeasyPrint rendering failed: {stderr}") from exc
        except Exception as exc:
            raise PdfError(f"WeasyPrint rendering failed: {exc}") from exc