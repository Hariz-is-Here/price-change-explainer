"""The web app.

Phase 0: only a placeholder page and a health check, to prove that the app
can be packaged into an installer and opened in the browser.
"""

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from pce import __version__

# The automatic API docs pages are switched off: users only need the app's own pages.
app = FastAPI(
    title="Price change explainer",
    version=__version__,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Price change explainer</title>
</head>
<body style="font-family: sans-serif; max-width: 40rem; margin: 3rem auto;">
  <h1>Price change explainer</h1>
  <p>Version {__version__} is running. Nothing to see yet: this page only proves the app starts.</p>
</body>
</html>"""


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}
