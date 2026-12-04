import json
import os
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

_CHAT_COMPLETIONS_URL = "https://copa.codyssey.kr/v1/chat/completions"
_TIMEOUT_SECONDS = 30
_HTTP_ERROR_MESSAGES = {
    400: "요청 형식이나 모델의 생성 옵션을 확인하세요.",
    401: "인증에 실패했습니다. AI_API_KEY를 확인하세요.",
    403: "이 API 또는 모델에 대한 사용 권한을 확인하세요.",
    404: "요청 주소 또는 모델 ID를 확인하세요.",
    429: "요청 한도 또는 남은 사용량을 확인하세요.",
}


class AIClientError(Exception):
    """API 키를 읽거나 AI 응답을 가져오는 데 실패하면 발생합니다."""


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def load_api_key() -> str:
    api_key = os.getenv("AI_API_KEY", "").strip()
    if not api_key:
        raise AIClientError(
            "AI_API_KEY 환경변수가 설정되지 않았습니다. 부트캠프 API 키를 환경변수로 설정하세요."
        )
    if not all("!" <= character <= "~" for character in api_key):
        raise AIClientError("AI_API_KEY에 공백 또는 사용할 수 없는 문자가 있습니다.")
    return api_key


def request_draft(
    prompt: str, *, api_key: str, model: str, temperature: float, max_tokens: int
) -> str:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_completion_tokens": max_tokens,
    }
    request = Request(
        _CHAT_COMPLETIONS_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    request.add_unredirected_header("Authorization", f"Bearer {api_key}")

    try:
        with build_opener(_NoRedirects()).open(request, timeout=_TIMEOUT_SECONDS) as response:
            result = json.load(response)
    except HTTPError as error:
        error.close()
        reason = _HTTP_ERROR_MESSAGES.get(error.code, "AI API가 요청을 처리하지 못했습니다.")
        raise AIClientError(f"HTTP {error.code}. {reason}") from error
    except URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise AIClientError("AI API 요청 시간이 초과됐습니다.") from error
        raise AIClientError("네트워크 오류로 AI API에 연결하지 못했습니다.") from error
    except TimeoutError as error:
        raise AIClientError("AI API 요청 시간이 초과됐습니다.") from error
    except (OSError, HTTPException) as error:
        raise AIClientError("네트워크 오류로 AI API 응답을 받지 못했습니다.") from error
    except ValueError as error:
        raise AIClientError("AI API 응답을 JSON으로 읽을 수 없습니다.") from error

    try:
        choice = result["choices"][0]
        content = choice["message"]["content"]
        finish_reason = choice.get("finish_reason")
    except (KeyError, IndexError, TypeError) as error:
        raise AIClientError("AI API 응답에서 초안을 찾을 수 없습니다.") from error

    if finish_reason == "length":
        raise AIClientError("출력 토큰 한도에 도달했습니다. --max-tokens 값을 높여주세요.")
    if finish_reason not in (None, "stop"):
        raise AIClientError("AI API가 초안 생성을 완료하지 못했습니다.")
    if not isinstance(content, str) or not content.strip():
        raise AIClientError("AI API가 빈 초안을 반환했습니다.")
    return content.strip()
