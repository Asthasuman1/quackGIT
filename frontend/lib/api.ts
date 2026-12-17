
import type { AuthProvider } from "./auth";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "/api/backend"
).replace(/\/+$/, "");

async function handleResponse(response: Response, fallback: string) {
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.detail || data.message || fallback);
  }

  return data;
}

export async function getRepositories(provider: AuthProvider) {
  const endpoint =
    provider === "gitlab"
      ? "/gitlab/projects"
      : "/github/repos";

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    credentials: "include",
    cache: "no-store",
  });

  return handleResponse(response, "Failed to load repositories");
}

export async function getPullRequests(
  provider: AuthProvider,
  repoName: string
) {
  const endpoint =
    provider === "gitlab"
      ? `/gitlab/merge-requests/${encodeURIComponent(repoName)}`
      : `/github/pulls/${encodeURIComponent(repoName)}`;

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    credentials: "include",
    cache: "no-store",
  });

  return handleResponse(
    response,
    provider === "gitlab"
      ? "Failed to load merge requests"
      : "Failed to load pull requests"
  );
}

export async function predictPullRequest(
  provider: AuthProvider,
  repoName: string,
  prNumber: number
) {
  const endpoint =
    provider === "gitlab"
      ? `/gitlab/predict/${repoName
          .split("/")
          .map((segment) => encodeURIComponent(segment))
          .join("/")}/${prNumber}`
      : `/github/predict/${encodeURIComponent(repoName)}/${prNumber}`;

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    credentials: "include",
  });

  return handleResponse(
    response,
    provider === "gitlab"
      ? "Failed to analyze merge request"
      : "Failed to analyze pull request"
  );
}
