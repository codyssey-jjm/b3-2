# 내가 고친 코드 설명을 AI가 대신 써주는 도우미 만들기

## 1. 프로젝트 개요

Git 변경 내역을 읽고 AI로 커밋 메시지와 PR 초안을 만드는 파이썬 CLI 도구

- 변경 파일 목록과 스테이징 전후의 diff 수집
- 부트캠프 AI API로 커밋 제목·본문과 PR 제목·본문 생성
- 커밋 제목에 접두사 포함, 한 줄·최대 72자 검증
- 커밋 본문에 변경 파일이나 모듈과 핵심 변경 사항을 불릿 1~2개로 요약
- PR 제목 한 줄·최대 80자 검증
- PR 본문을 `Why`, `What`, `How to Test`와 섹션별 불릿으로 구성
- 전송 전 API 키·토큰 패턴·이메일 마스킹, 안전 모드에서 diff 합계 최대 200줄 제한
- 명령당 API 요청 최대 1회, 요청 횟수와 오류 원인 표시

## 2. 디렉터리 구조

```text
.
├── main.py                        # 프로그램 실행 진입점
├── gitgen/
│   ├── __init__.py                # 파이썬 패키지 초기화 파일
│   ├── cli.py                     # 명령 처리와 터미널 출력
│   ├── git_changes.py             # Git 상태와 diff 수집
│   ├── safe_mode.py               # 민감정보 마스킹과 diff 줄 수 제한
│   ├── ai_client.py               # API 키 확인과 부트캠프 API 호출
│   └── drafts.py                  # 프롬프트 구성과 초안 형식 검증
├── .gitignore                     # 로컬 문서와 캐시 등을 Git 추적에서 제외
└── README.md                      # 프로젝트 소개와 사용법
```

## 3. 코드 흐름

```mermaid
flowchart TD
    input["사용자 입력<br/>commit 또는 pr"] --> entry["main.py<br/>CLI 실행"]
    entry --> cli["cli.py<br/>명령과 옵션 확인"]
    cli --> git["git_changes.py<br/>변경 파일과 diff 수집"]
    git --> changes{"변경 사항 확인"}
    changes -->|없음| clean["cli.py<br/>변경 없음 안내 · API 요청 0회"]
    changes -->|있음| key["ai_client.py<br/>AI_API_KEY 읽기"]
    key -->|누락 또는 형식 오류| missing["cli.py<br/>키 설정 안내 · API 요청 0회"]
    key -->|유효한 입력| safe["safe_mode.py<br/>마스킹과 diff 제한 적용"]
    safe --> prompt["drafts.py<br/>명령별 프롬프트 구성"]
    prompt --> api["ai_client.py<br/>부트캠프 API 요청 1회"]
    api -->|응답 성공| draft["drafts.py<br/>응답 해석과 출력 형식 검증"]
    api -->|요청 실패| failure["cli.py<br/>오류와 API 요청 횟수 표시"]
    draft -->|형식 오류| failure
    draft -->|검증 성공| output["cli.py<br/>커밋 메시지 또는 PR 초안 출력"]
```

- `cli.py`에서 명령별 처리 순서 제어
- 스테이징된 diff와 스테이징 전 diff를 각각 수집한 뒤 민감정보 처리
- 모델이 반환한 JSON을 검사한 뒤 제목과 Markdown 본문 조립
- 변경 없음이나 키 누락 시 API 호출 전 종료

## 4. 모듈별 설명

### 4.1. `main.py` - 실행 진입점

- `gitgen.cli.main()` 호출
- CLI의 반환값을 `SystemExit`로 전달

### 4.2. `__init__.py` - 패키지 초기화

- `gitgen/`을 파이썬 패키지로 구성
- `cli.py` 등 하위 모듈 임포트의 기준 경로 제공

### 4.3. `cli.py` - 명령과 옵션 처리

- `argparse`로 하위 명령과 옵션 확인
- Git 수집, 민감정보 처리, API 요청, 초안 검증 순서 제어
- 초안·오류·요청 횟수 출력
- 실행 환경은 Python 3.10 이상, Git, 부트캠프 API 키와 인터넷 연결
- Git으로 복제한 저장소 루트에서 Python 표준 라이브러리로 실행

| 인자 | 기본값 | 역할 |
| --- | --- | --- |
| `commit` | 필수 하위 명령 중 하나 | 접두사가 있는 제목과 핵심 변경 불릿 생성 |
| `pr` | 필수 하위 명령 중 하나 | PR 제목과 본문 생성 |
| `--model` | `gpt-5.4-mini` | 부트캠프에서 사용 가능한 채팅 모델 선택 |
| `--temperature` | `0.2` | 생성 온도 지정 · 0 이상 2 이하 |
| `--max-tokens` | `512` | 최대 출력 토큰 수 지정 · 1 이상의 정수 |
| `--safe-mode` | 꺼짐 | 두 diff의 전송량을 합계 200줄로 제한 |

하위 명령 뒤에 옵션 입력

```bash
python main.py commit --safe-mode
python main.py pr --safe-mode
python main.py pr --help
```

### 4.4. `git_changes.py` - Git 변경 사항 수집

- 저장소 루트의 `.git` 확인
- `git status`로 변경 파일 수집
- `git diff`와 `git diff --cached`로 스테이징 전후의 diff 수집
- 미추적 파일은 상태 목록에 포함, 파일 내용은 스테이징 후 diff에 포함

| 함수 | 인자 | 역할 |
| --- | --- | --- |
| `_run_git()` | `*arguments` | Git 하위 명령과 옵션 전달 |

### 4.5. `safe_mode.py` - 민감정보 처리와 diff 제한

- 파일 상태와 두 diff에 있는 API 키, 일부 키·토큰 패턴, 이메일을 `[REDACTED]`로 마스킹
- 안전 모드 활성 시 스테이징된 diff 우선 포함, 두 diff 합계 최대 200줄로 제한
- 전송 전 변경 내역에 기밀이나 개인정보가 있는지 사용자 확인

| `prepare_changes()` 인자 | 역할 |
| --- | --- |
| `changes` | 파일 상태와 두 diff를 담은 수집 결과 |
| `api_key` | 변경 내용에서 실제 키와 일치하는 값을 마스킹하는 데 사용 |
| `safe_mode` | diff 줄 수 제한 여부 |

### 4.6. `ai_client.py` - API 요청과 응답 처리

- 환경변수 `AI_API_KEY` 읽기
- 부트캠프 Chat Completions API에 생성 요청
- `choices[0].message.content`에서 초안 텍스트 추출
- 인증 오류, 네트워크 오류, 토큰 한도 도달 안내

| `request_draft()` 인자 | 역할 |
| --- | --- |
| `prompt` | 작성 지시와 가공된 Git 변경 내역 |
| `api_key` | 부트캠프 API 인증 헤더에 사용하는 키 |
| `model` | 요청할 채팅 모델 ID |
| `temperature` | 모델에 전달할 생성 온도 |
| `max_tokens` | API의 `max_completion_tokens`에 전달할 값 |

### 4.7. `drafts.py` - 프롬프트와 초안 검증

- 마스킹된 Git 변경 내역으로 명령별 프롬프트 구성
- 모델 응답의 JSON과 필수 필드 확인
- 제목의 줄바꿈 정리와 길이 제한 적용
- PR 본문에 `Why`, `What`, `How to Test`와 각 섹션의 불릿 추가

| 함수 | 인자 | 역할 |
| --- | --- | --- |
| `build_prompt()` | `command` | 커밋과 PR 작성 양식 선택 |
| `build_prompt()` | `changes` | 마스킹과 전송 한도를 적용한 변경 내역 |
| `build_prompt()` | `truncated` | 안전 모드에서 diff 일부를 생략했는지 표시 |
| `parse_draft()` | `command` | 명령별 제목 길이와 필수 필드 선택 |
| `parse_draft()` | `response` | 검증할 모델 응답 문자열 |

<a name="출력-예시"></a>

## 5. 결과

<a name="api-키-설정"></a>

### 5.1. API 키 설정 여부와 키 누락 확인

**API 키 설정 여부 확인**

환경변수에 값이 있으면 `설정됨`, 비어 있으면 `설정 안 됨` 표시. 키 값은 숨김 처리

```bash
python -c "import os; print('설정됨' if os.getenv('AI_API_KEY', '').strip() else '설정 안 됨')"
```

**API 키 설정**

Windows Git Bash에서 아래 명령 실행 후 발급받은 키를 붙여넣고 Enter 입력  
입력한 키는 화면에서 숨김 처리, 환경변수는 현재 터미널에 적용

```bash
read -rsp 'AI API 키: ' AI_API_KEY && export AI_API_KEY && printf '\n'
```

스크린샷 조건 · 키를 설정하기 전, Git 변경 사항이 있는 상태에서 `python main.py commit --safe-mode` 실행  
확인 · 키 설정 안내와 API 요청 `0회` 표시

> 스크린샷 추가 위치

<!-- ![API 키 누락 결과](images/missing-api-key.png) -->

### 5.2. 변경 사항이 없을 때

조건 · `git status --short`의 출력이 비어 있는 상태  
확인 · 변경 없음 안내와 API 요청 `0회`

```bash
python main.py commit --safe-mode
```

> 스크린샷 추가 위치

<!-- ![변경 사항 없음 결과](images/no-changes.png) -->

### 5.3. 커밋 메시지 생성

조건 · 유효한 API 키와 Git 변경 사항  
확인 · `== 커밋 생성 ==` 구획, 접두사를 포함한 제목 한 줄, 핵심 변경 불릿 1~2개, API 요청 `1회`

```bash
python main.py commit --safe-mode
```

```text
== 커밋 생성 ==
feat: 커밋 메시지 출력 형식 개선

- gitgen/drafts.py: 제목 접두사와 파일별 변경 설명 검증
- gitgen/cli.py: 제목과 본문을 한 구획에 출력
```

> 스크린샷 추가 위치

<!-- ![커밋 메시지 생성 결과](images/commit-draft.png) -->

### 5.4. PR 제목·본문 생성

조건 · 유효한 API 키와 Git 변경 사항  
확인 · PR 제목 한 줄, `Why`·`What`·`How to Test`와 각 섹션의 불릿, API 요청 `1회`

```bash
python main.py pr --safe-mode
```

> 스크린샷 추가 위치

<!-- ![PR 제목 및 본문 생성 결과](images/pr-draft.png) -->

### 5.5. `temperature` 값 비교

조건 · 같은 모델과 Git 변경 사항에서 온도만 변경  
비교 · 커밋 제목과 본문 불릿의 표현 차이

```bash
python main.py commit --safe-mode --temperature 0.0
```
```bash
python main.py commit --safe-mode --temperature 1.0
```

> `temperature 0.0` 스크린샷 추가 위치

<!-- ![temperature 0.0 결과](images/temperature-0.png) -->

> `temperature 1.0` 스크린샷 추가 위치

<!-- ![temperature 1.0 결과](images/temperature-1.png) -->

### 5.6. `max-tokens` 제한 시

조건 · 유효한 API 키와 Git 변경 사항  
확인 · 토큰 한도 도달 시 한도 안내와 API 요청 `1회`

```bash
python main.py pr --safe-mode --max-tokens 32
```

> 스크린샷 추가 위치

<!-- ![최대 출력 토큰 제한 결과](images/max-tokens-limit.png) -->
