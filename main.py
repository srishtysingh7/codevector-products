"""
Entry point for running the FastAPI app.
Render will run: uvicorn main:app --host 0.0.0.0 --port $PORT
"""
import os
from dotenv import load_dotenv

load_dotenv()

from app.main import app  # noqa: F401 — imported for Render/uvicorn to find

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
