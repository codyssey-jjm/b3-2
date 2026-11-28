from dataclasses import dataclass
from pathlib import Path
import subprocess


class GitChangesError(Exception):
    """Git 변경 사항을 수집하지 못하면 발생합니다."""


@dataclass(frozen=True)
class GitChanges:
    status: str
    unstaged_diff: str = ""
    staged_diff: str = ""


def collect_changes() -> GitChanges:
    if not Path(".git").exists():
        raise GitChangesError("Git 저장소 루트에서 실행하세요.")

    status = _run_git("status", "--porcelain=v1", "--untracked-files=all")
    if not status:
        return GitChanges(status=status)

    diff_command = ("diff", "--no-color", "--no-ext-diff", "--no-textconv")
    return GitChanges(
        status=status,
        unstaged_diff=_run_git(*diff_command),
        staged_diff=_run_git(*diff_command, "--cached"),
    )


def _run_git(*arguments: str) -> str:
    try:
        result = subprocess.run(
            ("git", "-c", "core.quotePath=false", *arguments),
            check=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as error:
        raise GitChangesError("Git 실행 파일을 찾을 수 없습니다.") from error
    except subprocess.CalledProcessError as error:
        reason = error.stderr.strip() or f"종료 코드 {error.returncode}"
        raise GitChangesError(f"Git 명령이 실패했습니다. {reason}") from error
    except OSError as error:
        raise GitChangesError(f"Git을 실행하지 못했습니다. {error}") from error

    return result.stdout
