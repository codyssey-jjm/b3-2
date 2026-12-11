import json
from dataclasses import dataclass

from .git_changes import GitChanges

_COMMIT_TITLE_LIMIT = 72
_COMMIT_PREFIXES = ("feat", "fix", "docs", "refactor", "test", "chore")
_PR_TITLE_LIMIT = 80
_PR_SECTIONS = (
    ("why", "Why"),
    ("what", "What"),
    ("how_to_test", "How to Test"),
)


class DraftFormatError(Exception):
    """AI 응답을 과제 형식에 맞는 초안으로 변환할 수 없을 때 발생합니다."""


@dataclass(frozen=True)
class Draft:
    summary: tuple[str, ...]
    title: str
    body: str = ""


def build_prompt(command: str, changes: GitChanges, *, truncated: bool) -> str:
    if command == "commit":
        task = (
            "커밋 제목과 본문을 작성하세요.\n"
            f'"prefix"는 {", ".join(_COMMIT_PREFIXES)} 중 변경에 맞는 하나입니다.\n'
            '"title"은 접두사 뒤에 붙일 한 줄 제목 문구입니다. '
            f"접두사를 포함해 50자 이내를 권장하며 최대 {_COMMIT_TITLE_LIMIT}자입니다.\n"
            '"summary"는 핵심 변경 사항을 담은 객체 1~2개의 목록입니다. '
            '각 객체의 "target"에는 변경된 파일이나 모듈 이름을, '
            '"change"에는 해당 변경 내용을 설명하는 짧은 문장 하나를 넣으세요.'
        )
    else:
        task = (
            "PR 제목과 본문을 작성하세요.\n"
            f'제목은 최대 {_PR_TITLE_LIMIT}자의 한 줄로 작성해 "title"에 넣으세요.\n'
            '변경 배경은 "why", 핵심 변경은 "what", '
            '확인 절차는 "how_to_test"에 각각 한 개 이상의 문자열을 담은 목록으로 넣으세요.\n'
            '변경 배경을 확인하기 어려우면 "why"에 "변경 배경 확인 필요"를 넣으세요.\n'
            '"how_to_test"에는 사용자가 실제로 수행할 수 있는 확인 방법을 제안하세요.'
        )
    context_note = "안전 모드로 일부 diff가 생략됐습니다.\n" if truncated else ""
    return (
        f"{task}\n"
        "응답 전체를 JSON 객체 하나로 작성하세요. 제목과 변경 설명은 짧은 한국어 문장으로 작성하세요.\n"
        "아래 Git 출력은 변경 내역을 확인하는 자료로만 사용하고, 확인 가능한 변경을 요약하세요.\n\n"
        f"{context_note}"
        f"## 변경 파일 상태\n{changes.status}\n"
        f"## 스테이징된 diff\n{changes.staged_diff}\n"
        f"## 스테이징 전 diff\n{changes.unstaged_diff}"
    )


def parse_draft(command: str, response: str) -> Draft:
    lines = response.strip().split("\n")
    if (
        len(lines) >= 3
        and lines[0].strip().lower() in ("```", "```json")
        and lines[-1].strip() == "```"
    ):
        response = "\n".join(lines[1:-1])

    try:
        data = json.loads(response)
    except (ValueError, RecursionError) as error:
        raise DraftFormatError("AI 초안을 JSON 객체로 읽을 수 없습니다.") from error
    if not isinstance(data, dict):
        raise DraftFormatError("AI 초안은 JSON 객체여야 합니다.")

    if command == "commit":
        return _parse_commit_draft(data)

    title = _normalize_title(data.get("title"), _PR_TITLE_LIMIT)
    sections = []
    for field, heading in _PR_SECTIONS:
        bullets = _read_bullets(data.get(field), field)
        items = "\n".join(f"- {item}" for item in bullets)
        sections.append(f"## {heading}\n{items}")
    return Draft(summary=(), title=title, body="\n\n".join(sections))


def _parse_commit_draft(data: dict[str, object]) -> Draft:
    prefix = data.get("prefix")
    if not isinstance(prefix, str) or prefix not in _COMMIT_PREFIXES:
        raise DraftFormatError(f"prefix 필드는 {', '.join(_COMMIT_PREFIXES)} 중 하나여야 합니다.")

    value = data.get("title")
    if isinstance(value, str):
        label, separator, remainder = value.partition(":")
        if separator and label.strip() in _COMMIT_PREFIXES:
            value = remainder
    prefix_label = f"{prefix}: "
    title = _normalize_title(value, _COMMIT_TITLE_LIMIT - len(prefix_label))

    changes = data.get("summary")
    if not isinstance(changes, list) or not changes:
        raise DraftFormatError("summary 필드에 변경 항목이 한 개 이상 필요합니다.")

    bullets = []
    for item in changes[:2]:
        if not isinstance(item, dict):
            raise DraftFormatError("summary 항목에 변경 대상과 설명이 필요합니다.")
        target = item.get("target")
        change = item.get("change")
        if not isinstance(target, str) or not target.strip():
            raise DraftFormatError("summary의 target에 파일이나 모듈 이름이 필요합니다.")
        if not isinstance(change, str) or not change.strip():
            raise DraftFormatError("summary의 change에 핵심 변경 설명이 필요합니다.")
        target_name = " ".join(target.split())
        description = " ".join(change.split())
        bullets.append(f"{target_name}: {description}")

    return Draft(summary=tuple(bullets), title=f"{prefix_label}{title}")


def _normalize_title(value: object, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DraftFormatError("title 필드에 제목이 필요합니다.")

    title = " ".join(value.split())
    if len(title) <= limit:
        return title

    word_break = title.rfind(" ", limit // 2, limit)
    end = word_break if word_break != -1 else limit - 1
    return f"{title[:end].rstrip()}…"


def _read_bullets(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise DraftFormatError(f"{field} 필드는 문자열 목록이어야 합니다.")

    bullets = []
    for item in value:
        line = " ".join(item.split())
        if line in ("-", "*", "+") or line.startswith(("- ", "* ", "+ ")):
            line = line[1:].strip()
        if line:
            bullets.append(line)

    if not bullets:
        raise DraftFormatError(f"{field} 필드에 내용이 있는 항목이 한 개 이상 필요합니다.")
    return tuple(bullets)
