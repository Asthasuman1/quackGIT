
import base64
from urllib.parse import quote

import httpx


class GitLabService:
    """GitLab API adapter compatible with the shared PR analysis pipeline."""

    BASE_URL = "https://gitlab.com/api/v4"
    PAGE_SIZE = 100

    def __init__(self, access_token: str):
        if not access_token:
            raise ValueError("GitLab access token is required")

        self.access_token = access_token
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

    @staticmethod
    def _project_id(project_path: str) -> str:
        if not project_path or not project_path.strip():
            raise ValueError("GitLab project path is required")
        return quote(project_path.strip(), safe="")

    def _get(self, endpoint: str, params=None):
        response = httpx.get(
            f"{self.BASE_URL}{endpoint}",
            headers=self.headers,
            params=params or {},
            timeout=60,
        )
        response.raise_for_status()
        return response.json()

    def _get_paginated(self, endpoint: str, params=None):
        results = []
        page = 1
        base_params = dict(params or {})

        while True:
            page_params = {
                **base_params,
                "per_page": self.PAGE_SIZE,
                "page": page,
            }
            batch = self._get(endpoint, page_params)
            if not isinstance(batch, list) or not batch:
                break

            results.extend(batch)
            if len(batch) < self.PAGE_SIZE:
                break
            page += 1

        return results

    def get_projects(self):
        projects = self._get_paginated(
            "/projects",
            {
                "membership": "true",
                "simple": "true",
                "order_by": "last_activity_at",
                "sort": "desc",
            },
        )
        return [
            {
                "name": project["name"],
                "full_name": project["path_with_namespace"],
                "private": project.get("visibility") != "public",
                "web_url": project["web_url"],
                "default_branch": project.get("default_branch"),
            }
            for project in projects
        ]

    def get_merge_requests(self, project_path: str):
        project_id = self._project_id(project_path)
        return self._get_paginated(
            f"/projects/{project_id}/merge_requests",
            {
                "state": "opened",
                "order_by": "updated_at",
                "sort": "desc",
            },
        )

    def get_pull_request_metadata(self, project_path: str, mr_iid: int):
        project_id = self._project_id(project_path)
        mr = self._get(
            f"/projects/{project_id}/merge_requests/{int(mr_iid)}"
        )

        target_project = mr.get("target_project") or {}
        source_project = mr.get("source_project") or {}
        diff_refs = mr.get("diff_refs") or {}
        author = mr.get("author") or {}

        merge_status = (
            mr.get("detailed_merge_status")
            or mr.get("merge_status")
        )

        mergeable = None
        if merge_status in {"mergeable", "can_be_merged"}:
            mergeable = True
        elif merge_status in {
            "cannot_be_merged",
            "not_mergeable",
            "cannot_be_merged_recheck",
        }:
            mergeable = False

        return {
            "number": mr.get("iid", int(mr_iid)),
            "title": mr.get("title") or "",
            "body": mr.get("description") or "",
            "state": mr.get("state") or "opened",
            "draft": bool(
                mr.get("draft") or mr.get("work_in_progress")
            ),
            "author": author.get("username") or author.get("name") or "",
            "base_branch": mr.get("target_branch") or "",
            "base_sha": diff_refs.get("base_sha") or "",
            "base_repo_full_name": (
                target_project.get("path_with_namespace")
                or project_path
            ),
            "head_branch": mr.get("source_branch") or "",
            "head_sha": diff_refs.get("head_sha") or mr.get("sha") or "",
            "head_repo_full_name": (
                source_project.get("path_with_namespace")
                or target_project.get("path_with_namespace")
                or project_path
            ),
            "mergeable": mergeable,
            "url": mr.get("web_url") or "",
        }

    @staticmethod
    def _count_diff_lines(diff_text: str):
        additions = 0
        deletions = 0

        for line in (diff_text or "").splitlines():
            if line.startswith(("+++ ", "--- ", "*** ")):
                continue
            if line.startswith("+"):
                additions += 1
            elif line.startswith("-"):
                deletions += 1

        return additions, deletions

    def get_pull_request_files(self, project_path: str, mr_iid: int):
        project_id = self._project_id(project_path)
        payload = self._get(
            f"/projects/{project_id}/merge_requests/{int(mr_iid)}/changes"
        )
        changes = (
            payload.get("changes", [])
            if isinstance(payload, dict)
            else []
        )

        files = []
        for item in changes:
            if not isinstance(item, dict):
                continue

            patch = item.get("diff") or ""
            additions, deletions = self._count_diff_lines(patch)

            if item.get("new_file"):
                status = "added"
            elif item.get("deleted_file"):
                status = "deleted"
            elif item.get("renamed_file"):
                status = "renamed"
            else:
                status = "modified"

            files.append(
                {
                    "filename": (
                        item.get("new_path")
                        or item.get("old_path")
                        or ""
                    ),
                    "status": status,
                    "additions": additions,
                    "deletions": deletions,
                    "changes": additions + deletions,
                    "patch": patch,
                    "previous_filename": item.get("old_path"),
                }
            )

        return files

    def get_repository_tree(self, project_path: str, ref: str):
        project_id = self._project_id(project_path)
        items = self._get_paginated(
            f"/projects/{project_id}/repository/tree",
            {
                "ref": ref,
                "recursive": "true",
            },
        )

        return [
            {
                **item,
                "type": (
                    "blob"
                    if item.get("type") == "file"
                    else item.get("type")
                ),
            }
            for item in items
            if isinstance(item, dict)
        ]

    def get_file_content(self, project_path: str, path: str, ref: str):
        project_id = self._project_id(project_path)
        encoded_path = quote(path, safe="")

        try:
            payload = self._get(
                f"/projects/{project_id}/repository/files/{encoded_path}",
                {"ref": ref},
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (404, 400):
                return None
            raise

        content = payload.get("content")
        if not content:
            return ""

        try:
            raw = base64.b64decode(content, validate=False)
            return raw.decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None

    def get_repository_file_contents(
        self, project_path: str, paths, ref: str
    ):
        contents = []

        for path in paths or []:
            content = self.get_file_content(project_path, path, ref)

            if content is not None:
                contents.append({
                    "path": path,
                    "content": content,
                })

        return contents

    def search_repository_references(
        self, project_path: str, paths, search_terms, ref: str
    ):
        results = []
        terms = [
            term.lower()
            for term in (search_terms or [])
            if term
        ]

        if not terms:
            return results

        contents = self.get_repository_file_contents(
            project_path, paths, ref
        )

        # IMPORTANT: contents is a list of dictionaries, not a dictionary.
        for file_record in contents:
            if not isinstance(file_record, dict):
                continue

            path = file_record.get("path")
            content = file_record.get("content") or ""

            if not path:
                continue

            lines = content.splitlines()
            matching_lines = []

            for index, line in enumerate(lines):
                if any(term in line.lower() for term in terms):
                    start = max(0, index - 2)
                    end = min(len(lines), index + 3)

                    matching_lines.append({
                        "line": index + 1,
                        "text": "\n".join(lines[start:end]),
                    })

            if matching_lines:
                results.append({
                    "path": path,
                    "matches": matching_lines,
                })

        return results

    def get_authenticated_clone_url(self, project_path: str):
        safe_path = quote(
            project_path.strip().strip("/"),
            safe="/",
        )
        safe_token = quote(self.access_token, safe="")

        return (
            f"https://oauth2:{safe_token}"
            f"@gitlab.com/{safe_path}.git"
        )
