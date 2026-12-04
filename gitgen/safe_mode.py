import re

from .git_changes import GitChanges

MAX_DIFF_LINES = 200
_REDACTED = "[REDACTED]"
_KEY_ASSIGNMENT = re.compile(
    r"""(\b[\w.-]*(?:api[_-]?key|access[_-]?token|secret[_-]?key)\b["']?[ \t]*[:=][ \t]*)"""
    r"""(?:"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|\[REDACTED\]|[^ \t\r\n,;}\]]+)""",
    re.IGNORECASE,
)
_KEY_TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|"
    r"AIza[A-Za-z0-9_-]{35}|(?:ghp_|github_pat_)[A-Za-z0-9_]{12,})"
)
_BEARER_TOKEN = re.compile(r"(\bBearer[ \t]+)[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.%+-]+@(?:[\w-]+\.)+[\w-]{2,}")


def _mask(text: str, api_key: str) -> str:
    if api_key:
        text = text.replace(api_key, _REDACTED)
    text = _KEY_ASSIGNMENT.sub(rf"\g<1>{_REDACTED}", text)
    text = _BEARER_TOKEN.sub(rf"\g<1>{_REDACTED}", text)
    text = _KEY_TOKEN.sub(_REDACTED, text)
    return _EMAIL.sub(_REDACTED, text)


def prepare_changes(
    changes: GitChanges, api_key: str, *, safe_mode: bool
) -> tuple[GitChanges, bool]:
    status = _mask(changes.status, api_key)
    staged_diff = _mask(changes.staged_diff, api_key)
    unstaged_diff = _mask(changes.unstaged_diff, api_key)

    if not safe_mode:
        return GitChanges(
            status=status, unstaged_diff=unstaged_diff, staged_diff=staged_diff
        ), False

    staged_lines = staged_diff.splitlines(keepends=True)
    unstaged_lines = unstaged_diff.splitlines(keepends=True)
    remaining_lines = max(0, MAX_DIFF_LINES - len(staged_lines))
    truncated = len(staged_lines) + len(unstaged_lines) > MAX_DIFF_LINES
    return GitChanges(
        status=status,
        staged_diff="".join(staged_lines[:MAX_DIFF_LINES]),
        unstaged_diff="".join(unstaged_lines[:remaining_lines]),
    ), truncated
