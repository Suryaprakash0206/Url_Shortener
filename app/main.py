from fastapi import FastAPI
from app.links import router as links_router

app = FastAPI(title="URL Shortener", version="0.1.0")


@app.get("/health")
def health():
    return {"service": "url-shortener", "status": "ok"}

app.include_router(links_router)