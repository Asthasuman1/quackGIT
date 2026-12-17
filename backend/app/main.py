from dotenv import load_dotenv

# Load environment variables before importing modules that read settings.
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware import Middleware
from starlette_context.middleware import RawContextMiddleware

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.github import router as github_router
from app.api.gitlab import router as gitlab_router
from app.api.review import router as review_router
from app.api.prediction import router as prediction_router

# PR-Agent GitHub and GitLab webhook routers
from pr_agent.servers.github_app import router as github_webhook_router
from pr_agent.servers.gitlab_webhook import router as gitlab_webhook_router


app = FastAPI(
    title="AI Reviewer",
    version="1.0",
    middleware=[Middleware(RawContextMiddleware)],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://quackgit.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Existing application API routes
app.include_router(auth_router)
app.include_router(health_router)
app.include_router(github_router)
app.include_router(gitlab_router)
app.include_router(review_router)
app.include_router(prediction_router)

# PR-Agent webhook routes
app.include_router(github_webhook_router)
app.include_router(gitlab_webhook_router)


@app.get("/")
async def root():
    return {"message": "quackGIT Backend Running"}