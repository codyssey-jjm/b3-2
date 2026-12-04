import argparse
import sys

from .ai_client import AIClientError, load_api_key, request_draft
from .drafts import DraftFormatError, build_prompt, parse_draft
from .git_changes import GitChangesError, collect_changes
from .safe_mode import MAX_DIFF_LINES, prepare_changes


def main() -> int:
    parser = argparse.ArgumentParser(description="Git 변경 사항으로 커밋과 PR 초안을 생성합니다.")
    commands = parser.add_subparsers(dest="command", required=True)
    commit = commands.add_parser("commit", help="커밋 메시지 초안을 생성합니다.")
    pr = commands.add_parser("pr", help="PR 제목과 본문 초안을 생성합니다.")
    for command in (commit, pr):
        command.add_argument("--model", "-model", default="gpt-5.4-mini", help="채팅 모델 ID")
        command.add_argument(
            "--temperature", "-temperature", type=float, default=0.2, help="생성 온도 (0~2)"
        )
        command.add_argument(
            "--max-tokens", "-max-tokens", type=int, default=512, help="최대 출력 토큰 수"
        )
        command.add_argument(
            "--safe-mode", "-safe-mode", action="store_true", help=f"diff를 최대 {MAX_DIFF_LINES}줄 전송"
        )
    args = parser.parse_args()
    if not args.model.strip():
        parser.error("--model에 채팅 모델 ID를 입력하세요.")
    if not 0 <= args.temperature <= 2:
        parser.error("--temperature는 0 이상 2 이하여야 합니다.")
    if args.max_tokens < 1:
        parser.error("--max-tokens는 1 이상이어야 합니다.")

    try:
        changes = collect_changes()
    except GitChangesError as error:
        return _report_failure(error, request_count=0)

    if not changes.status:
        print("[INFO] 변경 사항이 없습니다.")
        print("[INFO] API 요청 횟수: 0회")
        return 0

    try:
        api_key = load_api_key()
    except AIClientError as error:
        return _report_failure(error, request_count=0)

    prepared, truncated = prepare_changes(changes, api_key, safe_mode=args.safe_mode)
    print("[INFO] 변경 파일 목록")
    print(prepared.status.rstrip("\n"))
    print(f"[INFO] 스테이징 전 diff: {len(changes.unstaged_diff.splitlines())}줄")
    print(f"[INFO] 스테이징된 diff: {len(changes.staged_diff.splitlines())}줄")
    if truncated:
        print(f"[INFO] 안전 모드로 API에 보내는 diff를 {MAX_DIFF_LINES}줄로 제한합니다.")

    prompt = build_prompt(args.command, prepared, truncated=truncated)
    print("[INFO] AI API 요청 중...")
    try:
        response = request_draft(
            prompt,
            api_key=api_key,
            model=args.model.strip(),
            temperature=args.temperature,
            max_tokens=args.max_tokens,
        )
        draft = parse_draft(args.command, response)
    except (AIClientError, DraftFormatError) as error:
        return _report_failure(error, request_count=1)

    print("[INFO] API 요청 횟수: 1회")
    print("\n--- 변경 요약 ---")
    for item in draft.summary:
        print(f"- {item}")
    title_label = "커밋 제목" if args.command == "commit" else "PR 제목"
    print(f"\n--- {title_label} ---")
    print(draft.title)
    if draft.body:
        print("\n--- PR 본문 ---")
        print(draft.body)
    return 0


def _report_failure(error: Exception, *, request_count: int) -> int:
    print(f"[ERROR] {error}", file=sys.stderr)
    print(f"[INFO] API 요청 횟수: {request_count}회")
    return 1
