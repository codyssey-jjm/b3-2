import argparse
import sys

from .git_changes import GitChangesError, collect_changes


def main() -> int:
    parser = argparse.ArgumentParser(description="Git 변경 사항을 수집합니다.")
    commands = parser.add_subparsers(required=True)
    commands.add_parser("commit", help="커밋 메시지용 변경 사항을 수집합니다.")
    commands.add_parser("pr", help="PR 초안용 변경 사항을 수집합니다.")
    parser.parse_args()

    try:
        changes = collect_changes()
    except GitChangesError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1

    if not changes.status:
        print("[INFO] 변경 사항이 없습니다.")
        return 0

    print("[INFO] 변경 파일 목록")
    print(changes.status.rstrip("\n"))
    print(f"[INFO] 스테이징 전 diff: {len(changes.unstaged_diff.splitlines())}줄")
    print(f"[INFO] 스테이징된 diff: {len(changes.staged_diff.splitlines())}줄")
    return 0
