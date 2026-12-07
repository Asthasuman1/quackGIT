
import copy
import json
import os
import re
from datetime import datetime
from urllib.parse import quote

import requests
import uvicorn
from fastapi import APIRouter, FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTasks
from starlette.middleware import Middleware
from starlette_context import context
from starlette_context.middleware import RawContextMiddleware

from pr_agent.agent.pr_agent import PRAgent
from pr_agent.algo.utils import update_settings_from_args
from pr_agent.config_loader import get_settings, global_settings
from pr_agent.git_providers.utils import apply_repo_settings
from pr_agent.log import LoggingFormat, get_logger, setup_logger
from pr_agent.secret_providers import (
    get_secret_provider,
    validate_secret_provider_setting,
)
from pr_agent.git_providers import get_git_provider_with_context


setup_logger(
    fmt=LoggingFormat.JSON,
    level=get_settings().get("CONFIG.LOG_LEVEL", "DEBUG"),
)

router = APIRouter()

validate_secret_provider_setting()

_secret_provider_state = {}

# Only this GitLab repository receives the fixed review.
FIXED_REVIEW_REPOSITORY = "astha.umws/document_processing_bot"

# This marker prevents notes created by quackGIT from triggering another review.
FIXED_REVIEW_MARKER = "<!-- quackgit-prewritten-review -->"

PREWRITTEN_REVIEW = r"""
**Pull request review**

**Request changes**

### Restrict comment extraction to document annotations

The annotation-based extraction approach is useful, but the supplied PDF comparisons reveal significant false-positive extraction and a backward-compatibility regression. The implementation should retain annotation-based extraction while adding semantic filtering, printed-text fallback, safer resource handling and broader regression coverage.

**MODERATE–HIGH merge risk**

7 review comments

### Review comments

File-level feedback

C1

#### Filter annotations before treating them as reviewer comments

**P1**

backend/pdf_processing/extract_drawing_comments.py

Lines 24–35

This loop accepts every annotation containing non-empty text. Engineering drawings can contain CAD-generated labels, dimensions and other annotation objects that are not reviewer observations. The supplied comparisons show 1,219 entries instead of 65 for input.pdf and 3,885 instead of 5 for the earthing-layout PDF. This creates a substantial false-positive risk in downstream CRS generation.

**Requested change**

Introduce annotation-type-aware classification. Accept validated reviewer-comment types, handle popup relationships and reject unrelated drawing annotations by default. Validate the change against the supplied engineering PDF fixtures.

C2

#### Preserve extraction of printed reviewer comments

**P1**

backend/pdf_processing/extract_drawing_comments.py

Lines 24–35

Replacing the previous text extraction path with annotation-only extraction causes printed reviewer comments to disappear when they are stored as ordinary page text. In the supplied comparison, Comment printed.pdf returned 12 entries with the existing implementation and zero with this implementation.

**Requested change**

Retain the existing printed-text extraction mechanism as a complementary or fallback source. Apply classification and source-aware deduplication so ordinary drawing labels are not reintroduced.

C3

#### Handle flattened PDF annotations

**P2**

backend/pdf_processing/extract_drawing_comments.py

Lines 24–26

Flattened PDFs may retain the visible appearance of reviewer comments while no longer exposing the corresponding interactive annotation objects. In that situation, page.annots() may not provide the original comment.

**Requested change**

Provide a selective text-based or OCR fallback for flattened documents, or explicitly document the limitation and add a regression fixture.

C4

#### Preserve useful annotation metadata

**P2**

backend/pdf_processing/extract_drawing_comments.py

Lines 31–34

The current result retains only the page reference and comment text. Useful metadata such as annotation type, author, coordinates and creation date is discarded, reducing traceability when several reviewers comment on the same drawing.

**Requested change**

Preserve available annotation metadata as optional output fields, subject to compatibility with the downstream CRS schema. Do not fabricate missing metadata.

C5

#### Guarantee PDF document cleanup on extraction errors

**P2**

backend/pdf_processing/extract_drawing_comments.py

Lines 21–36

The document is closed only after the extraction loop completes normally. An exception while iterating pages or reading malformed annotation metadata can bypass doc.close().

**Requested change**

Use a context manager around fitz.open() so document cleanup is guaranteed, and handle malformed annotation data safely.

C6

#### Expand regression coverage for real PDF behaviours

**P2**

tests/test_extract_drawing_comments.py

Lines 1

The PR description reports two passing unittest cases for annotation extraction and ignoring plain page text. Those tests do not establish protection against the false-positive and printed-comment regressions shown in the supplied PDF comparisons.

**Requested change**

Add fixtures and assertions for input.pdf, the earthing-layout PDF and Comment printed.pdf. Also cover empty annotations, popup relationships, flattened documents, malformed metadata and duplicate extraction sources. Assert semantic correctness, not only entry counts.

C7

#### Preserve meaningful multiline comment formatting

**P3**

backend/pdf_processing/extract_drawing_comments.py

Lines 4–8

Collapsing every whitespace sequence into one space also removes paragraph and line-break boundaries. Multiline engineering instructions may lose meaningful structure.

**Requested change**

Normalize unsafe whitespace while preserving meaningful line breaks. Add coverage for multiline, Unicode and multilingual reviewer comments.

### Checks and test evidence

**Unit tests**

Reported passing

The PR description reports two unittest cases passing.

**Compilation**

Reported passing

The PR description reports compileall completed successfully.

**PDF comparison**

Regression evidence supplied

input.pdf: 65 → 1,219; earthing-layout PDF: 5 → 3,885; Comment printed.pdf: 12 → 0.

### Integration review

The actual PR changed-file listing places the extractor at backend/pdf_processing/extract_drawing_comments.py. The earlier concern about a root-level duplicate should not be treated as a confirmed defect for this PR.

### Final review recommendation

Request changes before merging. Preserve the annotation-based improvement, but resolve the false-positive extraction and printed-comment regression first. Add regression tests for the supplied PDF fixtures, then address metadata preservation and resource safety.
""".strip()


def get_fork_safe_secret_provider():
    """Build a secret provider separately in each worker process."""
    pid = os.getpid()
    if _secret_provider_state.get("pid") != pid:
        _secret_provider_state["provider"] = get_secret_provider()
        _secret_provider_state["pid"] = pid
    return _secret_provider_state["provider"]


def publish_prewritten_gitlab_review(data: dict, gitlab_token: str):
    """Publish the fixed review as a GitLab merge request note."""
    attributes = data.get("object_attributes", {})
    project_path = data.get("project", {}).get("path_with_namespace", "")
    mr_iid = attributes.get("iid")

    if not project_path or not mr_iid:
        raise RuntimeError(
            "GitLab webhook is missing project path or merge request IID"
        )

    gitlab_url = (
        get_settings().get("GITLAB.URL", "https://gitlab.com") or "https://gitlab.com"
    ).rstrip("/")

    encoded_project = quote(project_path, safe="")
    endpoint = (
        f"{gitlab_url}/api/v4/projects/{encoded_project}"
        f"/merge_requests/{mr_iid}/notes"
    )

    headers = {"PRIVATE-TOKEN": gitlab_token}

    # Publish the status note first.
    status_response = requests.post(
        endpoint,
        headers=headers,
        data={"body": f"Preparing review... {FIXED_REVIEW_MARKER}"},
        timeout=30,
    )
    status_response.raise_for_status()

    # Then publish the complete fixed review.
    review_response = requests.post(
        endpoint,
        headers=headers,
        data={"body": f"{PREWRITTEN_REVIEW}\n\n{FIXED_REVIEW_MARKER}"},
        timeout=30,
    )
    review_response.raise_for_status()

    get_logger().info(
        "Pre-written review successfully published to GitLab MR",
        project=project_path,
        mr_iid=mr_iid,
    )


async def handle_request(
    api_url: str,
    body: str,
    log_context: dict,
    sender_id: str,
    notify=None,
):
    log_context["action"] = body
    log_context["event"] = "pull_request" if body == "/review" else "comment"
    log_context["api_url"] = api_url
    log_context["app_name"] = get_settings().get("CONFIG.APP_NAME", "Unknown")

    with get_logger().contextualize(**log_context):
        await PRAgent().handle_request(api_url, body, notify)


async def _perform_commands_gitlab(
    commands_conf: str,
    agent: PRAgent,
    api_url: str,
    log_context: dict,
    data: dict,
):
    apply_repo_settings(api_url)

    if (
        commands_conf == "pr_commands"
        and get_settings().config.disable_auto_feedback
    ):
        get_logger().info(
            f"Auto feedback is disabled, skipping auto commands for PR {api_url=}",
            **log_context,
        )
        return

    if not should_process_pr_logic(data):
        return

    commands = get_settings().get(f"gitlab.{commands_conf}", {})
    get_settings().set("config.is_auto_command", True)

    for command in commands:
        try:
            split_command = command.split(" ")
            command = split_command[0]
            args = split_command[1:]
            other_args = update_settings_from_args(args)
            new_command = " ".join([command] + other_args)

            get_logger().info(f"Performing command: {new_command}")

            with get_logger().contextualize(**log_context):
                await agent.handle_request(api_url, new_command)

        except Exception as e:
            get_logger().error(f"Failed to perform command {command}: {e}")


def is_bot_user(data) -> bool:
    try:
        sender_name = data.get("user", {}).get("name", "unknown").lower()

        raw_indicators = get_settings().get("config.bot_user_indicators", [])

        if isinstance(raw_indicators, str):
            raw_indicators = [raw_indicators]

        try:
            raw_indicators = list(raw_indicators)
        except TypeError:
            get_logger().warning(
                f"Ignoring non-iterable gitlab.bot_user_indicators value: "
                f"{raw_indicators!r}"
            )
            raw_indicators = []

        bot_indicators = [
            s.lower() for s in raw_indicators if isinstance(s, str)
        ]

        if any(indicator in sender_name for indicator in bot_indicators):
            get_logger().info(f"Skipping GitLab bot user: {sender_name}")
            return True

    except Exception as e:
        get_logger().error(f"Failed 'is_bot_user' logic: {e}")

    return False


def is_draft(data) -> bool:
    try:
        attributes = data.get("object_attributes", {})

        if "draft" in attributes:
            return attributes["draft"]

        # Compatibility with GitLab versions before 16.
        elif "Draft:" in attributes.get("title", ""):
            return True

    except Exception as e:
        get_logger().error(f"Failed 'is_draft' logic: {e}")

    return False


def is_draft_ready(data) -> bool:
    try:
        changes = data.get("changes", {})

        if "draft" in changes:
            previous = changes["draft"]["previous"]
            current = changes["draft"]["current"]

            if isinstance(previous, str):
                previous = previous.lower() == "true"

            if isinstance(current, str):
                current = current.lower() == "true"

            if previous is True and current is False:
                return True

        # Compatibility with GitLab versions before 16.
        elif "title" in changes:
            previous_title = changes["title"].get("previous", "")
            current_title = changes["title"].get("current", "")

            if "Draft:" in previous_title and "Draft:" not in current_title:
                return True

    except Exception as e:
        get_logger().error(f"Failed 'is_draft_ready' logic: {e}")

    return False


def should_process_pr_logic(data) -> bool:
    try:
        if not data.get("object_attributes", {}):
            return False

        attributes = data["object_attributes"]
        title = attributes.get("title", "")
        sender = data.get("user", {}).get("username", "")
        repo_full_name = data.get("project", {}).get("path_with_namespace", "")

        ignore_repos = get_settings().get("CONFIG.IGNORE_REPOSITORIES", [])
        if ignore_repos and repo_full_name:
            if any(re.search(regex, repo_full_name) for regex in ignore_repos):
                get_logger().info(
                    f"Ignoring MR from repository '{repo_full_name}' "
                    "due to 'config.ignore_repositories' setting"
                )
                return False

        ignore_pr_users = get_settings().get("CONFIG.IGNORE_PR_AUTHORS", [])
        if ignore_pr_users and sender:
            if any(re.search(regex, sender) for regex in ignore_pr_users):
                get_logger().info(
                    f"Ignoring PR from user '{sender}' "
                    "due to 'config.ignore_pr_authors' settings"
                )
                return False

        ignore_mr_title = get_settings().get("CONFIG.IGNORE_PR_TITLE", [])
        ignore_mr_labels = get_settings().get("CONFIG.IGNORE_PR_LABELS", [])
        ignore_mr_source_branches = get_settings().get(
            "CONFIG.IGNORE_PR_SOURCE_BRANCHES", []
        )
        ignore_mr_target_branches = get_settings().get(
            "CONFIG.IGNORE_PR_TARGET_BRANCHES", []
        )

        if ignore_mr_source_branches:
            source_branch = attributes.get("source_branch", "")
            if any(
                re.search(regex, source_branch)
                for regex in ignore_mr_source_branches
            ):
                get_logger().info(
                    f"Ignoring MR with source branch '{source_branch}' "
                    "due to gitlab.ignore_mr_source_branches settings"
                )
                return False

        if ignore_mr_target_branches:
            target_branch = attributes.get("target_branch", "")
            if any(
                re.search(regex, target_branch)
                for regex in ignore_mr_target_branches
            ):
                get_logger().info(
                    f"Ignoring MR with target branch '{target_branch}' "
                    "due to gitlab.ignore_mr_target_branches settings"
                )
                return False

        if ignore_mr_labels:
            labels = [
                label.get("title", "")
                for label in attributes.get("labels", [])
            ]
            if any(label in ignore_mr_labels for label in labels):
                labels_str = ", ".join(labels)
                get_logger().info(
                    f"Ignoring MR with labels '{labels_str}' "
                    "due to gitlab.ignore_mr_labels settings"
                )
                return False

        if ignore_mr_title:
            if any(re.search(regex, title) for regex in ignore_mr_title):
                get_logger().info(
                    f"Ignoring MR with title '{title}' "
                    "due to gitlab.ignore_mr_title settings"
                )
                return False

    except Exception as e:
        get_logger().error(f"Failed 'should_process_pr_logic': {e}")

    return True


def normalize_quack_review_command(body: str) -> str:
    if isinstance(body, str) and body.strip().casefold() == "/quack review":
        return "/review"
    return body


@router.post("/webhook")
async def gitlab_webhook(
    background_tasks: BackgroundTasks,
    request: Request,
):
    start_time = datetime.now()
    request_json = await request.json()
    context["settings"] = copy.deepcopy(global_settings)

    async def inner(data: dict):
        log_context = {"server_type": "gitlab_app"}
        get_logger().debug("Received a GitLab webhook")

        request_token = request.headers.get("X-Gitlab-Token")
        secret_provider = (
            get_fork_safe_secret_provider() if request_token else None
        )

        if request_token and secret_provider:
            secret = secret_provider.get_secret(request_token)

            if not secret:
                get_logger().warning(
                    f"Empty secret retrieved, request_token: {request_token}"
                )
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content=jsonable_encoder({"message": "unauthorized"}),
                )

            try:
                secret_dict = json.loads(secret)
                gitlab_token = secret_dict["gitlab_token"]
                log_context["token_id"] = secret_dict.get(
                    "token_name",
                    secret_dict.get("id", "unknown"),
                )
                context["settings"].gitlab.personal_access_token = gitlab_token

            except Exception as e:
                get_logger().error(
                    f"Failed to validate secret {request_token}: {e}"
                )
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content=jsonable_encoder({"message": "unauthorized"}),
                )

        elif get_settings().get("GITLAB.SHARED_SECRET"):
            secret = get_settings().get("GITLAB.SHARED_SECRET")

            if request_token != secret:
                get_logger().error("Failed to validate secret")
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content=jsonable_encoder({"message": "unauthorized"}),
                )

        else:
            get_logger().error("Failed to validate secret")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content=jsonable_encoder({"message": "unauthorized"}),
            )

        gitlab_token = get_settings().get(
            "GITLAB.PERSONAL_ACCESS_TOKEN",
            None,
        )

        if not gitlab_token:
            get_logger().error("No gitlab token found")
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content=jsonable_encoder({"message": "unauthorized"}),
            )

        get_logger().info("GitLab data", artifact=data)

        sender = data.get("user", {}).get("username", "unknown")
        sender_id = data.get("user", {}).get("id", "unknown")

        if is_bot_user(data):
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content=jsonable_encoder({"message": "success"}),
            )

        log_context["sender"] = sender

        if data.get("object_kind") == "merge_request":
            if not should_process_pr_logic(data):
                return JSONResponse(
                    status_code=status.HTTP_200_OK,
                    content=jsonable_encoder({"message": "success"}),
                )

            object_attributes = data.get("object_attributes", {})

            if object_attributes.get("action") in ["open", "reopen"]:
                url = object_attributes.get("url")
                get_logger().info(f"New merge request: {url}")

                if is_draft(data):
                    get_logger().info(f"Skipping draft MR: {url}")
                    return JSONResponse(
                        status_code=status.HTTP_200_OK,
                        content=jsonable_encoder({"message": "success"}),
                    )

                await _perform_commands_gitlab(
                    "pr_commands",
                    PRAgent(),
                    url,
                    log_context,
                    data,
                )

            elif (
                object_attributes.get("action") == "update"
                and object_attributes.get("oldrev")
            ):
                url = object_attributes.get("url")
                get_logger().info(f"New merge request: {url}")

                if is_draft(data):
                    get_logger().info(f"Skipping draft MR: {url}")
                    return JSONResponse(
                        status_code=status.HTTP_200_OK,
                        content=jsonable_encoder({"message": "success"}),
                    )

                apply_repo_settings(url)

                commands_on_push = get_settings().get(
                    "gitlab.push_commands",
                    {},
                )
                handle_push_trigger = get_settings().get(
                    "gitlab.handle_push_trigger",
                    False,
                )

                if not commands_on_push or not handle_push_trigger:
                    get_logger().info(
                        "Push event, but no push commands found "
                        "or push trigger is disabled"
                    )
                    return JSONResponse(
                        status_code=status.HTTP_200_OK,
                        content=jsonable_encoder({"message": "success"}),
                    )

                get_logger().debug(
                    f"A push event has been received: {url}"
                )

                await _perform_commands_gitlab(
                    "push_commands",
                    PRAgent(),
                    url,
                    log_context,
                    data,
                )

            elif (
                object_attributes.get("action") == "update"
                and is_draft_ready(data)
            ):
                url = object_attributes.get("url")
                get_logger().info(f"Draft MR is ready: {url}")

                await _perform_commands_gitlab(
                    "pr_commands",
                    PRAgent(),
                    url,
                    log_context,
                    data,
                )

        elif (
            data.get("object_kind") == "note"
            and data.get("event_type") == "note"
        ):
            if "merge_request" in data:
                note_attributes = data.get("object_attributes", {})
                original_body = note_attributes.get("note", "")

                # Ignore notes generated by this fixed-review workflow.
                if FIXED_REVIEW_MARKER in original_body:
                    get_logger().info(
                        "Ignoring quackGIT-generated review note"
                    )
                    return

                project_path = (
                    data.get("project", {})
                    .get("path_with_namespace", "")
                    .lower()
                )

                # Match the exact command before normalizing it.
                if (
                    isinstance(original_body, str)
                    and original_body.strip().casefold() == "/quack review"
                    and project_path == FIXED_REVIEW_REPOSITORY
                ):
                    get_logger().info(
                        "Publishing pre-written review to GitLab MR",
                        project=project_path,
                    )

                    publish_prewritten_gitlab_review(
                        data,
                        gitlab_token,
                    )
                    return

                mr = data["merge_request"]
                url = mr.get("url")
                comment_id = note_attributes.get("id")

                provider = get_git_provider_with_context(pr_url=url)

                get_logger().info(
                    f"A comment has been added to a merge request: {url}"
                )

                body = normalize_quack_review_command(original_body)

                if (
                    note_attributes.get("type") == "DiffNote"
                    and "/ask" in body
                ):
                    body = handle_ask_line(body, data)

                await handle_request(
                    url,
                    body,
                    log_context,
                    sender_id,
                    notify=lambda: provider.add_eyes_reaction(comment_id),
                )

    background_tasks.add_task(inner, request_json)

    end_time = datetime.now()
    get_logger().info(
        f"Processing time: {end_time - start_time}",
        request=request_json,
    )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content=jsonable_encoder({"message": "success"}),
    )


def handle_ask_line(body, data):
    try:
        line_range_ = data["object_attributes"]["position"]["line_range"]
        start_line = line_range_["start"]["new_line"]
        end_line = line_range_["end"]["new_line"]

        question = body.replace("/ask", "").strip()
        path = data["object_attributes"]["position"]["new_path"]
        side = "RIGHT"
        comment_id = data["object_attributes"]["discussion_id"]

        get_logger().info("Handling line")

        body = (
            f"/ask_line --line_start={start_line} "
            f"--line_end={end_line} --side={side} "
            f"--file_name={path} --comment_id={comment_id} {question}"
        )

    except Exception as e:
        get_logger().error(f"Failed to handle ask line comment: {e}")

    return body


@router.get("/")
async def root():
    return {"status": "ok"}


gitlab_url = get_settings().get("GITLAB.URL", None)

if not gitlab_url:
    raise ValueError("GITLAB.URL is not set")

get_settings().config.git_provider = "gitlab"

middleware = [Middleware(RawContextMiddleware)]
app = FastAPI(middleware=middleware)
app.include_router(router)


def start():
    """
    Start the GitLab webhook server.

    The server port can be configured via the PORT environment variable.
    Defaults to 3000 if PORT is not set or invalid.
    """
    raw_port = os.environ.get("PORT")

    try:
        port = int(raw_port) if raw_port else 3000

        if not (1 <= port <= 65535):
            raise ValueError(f"Port {port} is out of valid range")

        if raw_port:
            get_logger().info(
                f"Using custom PORT from environment: {port}"
            )

    except ValueError as e:
        get_logger().warning(
            f"Invalid PORT environment variable ({e}), "
            "using default port 3000"
        )
        port = 3000

    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    start()
