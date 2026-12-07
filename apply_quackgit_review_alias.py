from pathlib import Path

ROOT = Path(__file__).resolve().parent
GITHUB = ROOT / "backend/pr_agent/servers/github_app.py"
GITLAB = ROOT / "backend/pr_agent/servers/gitlab_webhook.py"
TESTS = ROOT / "backend/tests/unittest/test_webhook_logic_core.py"

def replace_once(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected one anchor, found {count}; refusing unsafe edit")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")

helper = (
    "def normalize_quack_review_command(body: str) -> str:\n"
    "    # Translate only the exact public quackGIT review command.\n"
    '    if isinstance(body, str) and body.strip().casefold() == "/quack review":\n'
    '        return "/review"\n'
    "    return body\n\n\n"
)

replace_once(
    GITHUB,
    "async def handle_comments_on_pr(body: Dict[str, Any],",
    helper + "async def handle_comments_on_pr(body: Dict[str, Any],",
)
replace_once(
    GITHUB,
    '    comment_body = body.get("comment", {}).get("body")\n',
    '    comment_body = normalize_quack_review_command(body.get("comment", {}).get("body"))\n',
)

replace_once(
    GITLAB,
    '@router.post("/webhook")\nasync def gitlab_webhook',
    helper + '@router.post("/webhook")\nasync def gitlab_webhook',
)
replace_once(
    GITLAB,
    "                body = data.get('object_attributes', {}).get('note')\n",
    "                body = normalize_quack_review_command(data.get('object_attributes', {}).get('note'))\n",
)

test_block = """
@pytest.mark.parametrize(
    "comment, expected",
    [
        ("/quack review", "/review"),
        ("  /QUACK REVIEW  ", "/review"),
        ("/quack review please", "/quack review please"),
        ("Please run /quack review", "Please run /quack review"),
        ("/review", "/review"),
    ],
)
def test_github_quack_review_command_alias(comment, expected):
    from pr_agent.servers.github_app import normalize_quack_review_command
    assert normalize_quack_review_command(comment) == expected


@pytest.mark.parametrize(
    "comment, expected",
    [
        ("/quack review", "/review"),
        ("  /QUACK REVIEW  ", "/review"),
        ("/quack review please", "/quack review please"),
        ("Please run /quack review", "Please run /quack review"),
        ("/review", "/review"),
    ],
)
def test_gitlab_quack_review_command_alias(gitlab_webhook_module, comment, expected):
    assert gitlab_webhook_module.normalize_quack_review_command(comment) == expected

"""
replace_once(
    TESTS,
    "\ndef test_bitbucket_server_should_process_pr_logic_ignores_author_title_and_branch():\n",
    test_block + "\ndef test_bitbucket_server_should_process_pr_logic_ignores_author_title_and_branch():\n",
)

print("Applied /quack review alias to both webhook adapters.")
print("Run from backend: python -m pytest tests/unittest/test_webhook_logic_core.py -q")
