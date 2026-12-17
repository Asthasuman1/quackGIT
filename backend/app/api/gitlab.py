from fastapi import APIRouter, HTTPException, Request

from app.auth.session import get_session
from app.gitlab.gitlab_service import GitLabService
from app.services.pr_prediction_service import PRPredictionService

router = APIRouter(
    prefix="/gitlab",
    tags=["GitLab"],
)


def get_gitlab_service(request: Request) -> GitLabService:
    """Build a GitLabService from the authenticated application session."""
    session_id = request.cookies.get("ai_reviewer_session")

    if not session_id:
        raise HTTPException(401, "Not authenticated")

    session = get_session(session_id)

    if not session:
        raise HTTPException(401, "Invalid or expired session")

    if session.get("provider") != "gitlab":
        raise HTTPException(
            403,
            "Please log in using GitLab to access GitLab projects",
        )

    access_token = session.get("access_token")
    if not access_token:
        raise HTTPException(401, "GitLab access token unavailable")

    return GitLabService(access_token)


@router.get("/projects")
async def get_projects(request: Request):
    try:
        gitlab = get_gitlab_service(request)
        return gitlab.get_projects()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            502,
            f"Unable to fetch GitLab projects: {exc}",
        ) from exc


@router.get("/merge-requests/{project_path:path}")
async def get_merge_requests(project_path: str, request: Request):
    try:
        gitlab = get_gitlab_service(request)
        return gitlab.get_merge_requests(project_path)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            502,
            f"Unable to fetch GitLab merge requests: {exc}",
        ) from exc


@router.post("/predict/{project_path:path}/{mr_iid}")
async def predict_merge_request(
    project_path: str,
    mr_iid: int,
    request: Request,
):
    """Run the shared AI analysis pipeline against a GitLab Merge Request."""
    try:
        gitlab = get_gitlab_service(request)

        # GitLabService implements the same repository interface as GitHubService.
        # Inject it so the existing analysis pipeline can be reused unchanged.
        prediction_service = PRPredictionService(
            gitlab.access_token,
            repository_service=gitlab,
        )

        result = await prediction_service.predict_pr(project_path, mr_iid)

        return {
            "status": "success",
            "result": result.model_dump(),
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(
            400,
            f"Unable to analyze GitLab merge request: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            500,
            f"GitLab merge request analysis failed: {exc}",
        ) from exc
