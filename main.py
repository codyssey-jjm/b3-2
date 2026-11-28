import argparse
from pathlib import Path
import subprocess
import sys


def run_git(*arguments: str) -> str:
    result = subprocess.run(
        ("git", "-c", "core.quotePath=false", *arguments),
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Git 변경 사항을 수집합니다.")
    commands = parser.add_subparsers(required=True)
    commands.add_parser("commit", help="커밋 메시지용 변경 사항을 수집합니다.")
    commands.add_parser("pr", help="PR 초안용 변경 사항을 수집합니다.")
    parser.parse_args()

    if not Path(".git").exists():
        print("[ERROR] Git 저장소 루트에서 실행하세요.", file=sys.stderr)
        return 1

    try:
        status = run_git("status", "--porcelain=v1", "--untracked-files=all")
        if not status:
            print("[INFO] 변경 사항이 없습니다.")
            return 0

        diff_command = ("diff", "--no-color", "--no-ext-diff", "--no-textconv")
        unstaged_diff = run_git(*diff_command)
        staged_diff = run_git(*diff_command, "--cached")
    except FileNotFoundError:
        print("[ERROR] Git 실행 파일을 찾을 수 없습니다.", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        reason = error.stderr.strip() or f"종료 코드 {error.returncode}"
        print(f"[ERROR] Git 명령이 실패했습니다. {reason}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"[ERROR] Git을 실행하지 못했습니다. {error}", file=sys.stderr)
        return 1

    print("[INFO] 변경 파일 목록")
    print(status.rstrip("\n"))
    print(f"[INFO] 스테이징 전 diff: {len(unstaged_diff.splitlines())}줄")
    print(f"[INFO] 스테이징된 diff: {len(staged_diff.splitlines())}줄")
    return 0


if __name__ == "__main__":
    sys.exit(main())
