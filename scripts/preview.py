"""Run a prebuilt, text-only rehearsal on loopback without Next or Docker."""

import uvicorn
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from backend.paths import ROOT, RUNTIME
from backend.api import app, local, voice

if voice or not local:
    raise RuntimeError("Preview requires MODE=text and SQLite")
app.mount("/assets", StaticFiles(directory=RUNTIME / "preview"), name="assets")
app.mount(
    "/diagrams",
    StaticFiles(directory=ROOT / "frontend" / "public" / "diagrams"),
    name="diagrams",
)


@app.get("/{path:path}", response_class=HTMLResponse)
def page(path: str):
    return """<!doctype html><html><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Follow-up • Local preview</title>
    </head><body><script src="/assets/preview.js"></script></body></html>"""


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=3000, access_log=False)
