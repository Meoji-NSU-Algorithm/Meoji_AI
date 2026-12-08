# Meoji 행사 안내·개인화 추천 서비스

개선 버전은 React 화면 → Flask API → 실제 행사 저장소 → 추천 → 서버 대화 저장까지 구현합니다.
기본 화면은 더 이상 하드코딩 샘플을 사용하지 않습니다. 이전 시연 코드는 examples/prototype-v1/src/chat에 보존했고 실행 진입점은 src/service입니다.

## 현재 상태

구현: 실제 Meoji ORM 조회, 기존 JWT 인증, 조건 필터, Top-3 추천/근거, 찜 태그 기반 추천(명시적 선택), 대화 복원/삭제, 이전 추천 상세/다른 행사, 재시도 중복 방지, API 입력 검증/요청 제한, 로컬 LLM 선택 연결.

아직 연결되지 않은 것: 운영 MySQL 접속 정보 및 실제 행사 데이터. 공개 팀 GitHub의 develop 코드와 배포 브랜치까지 확인했지만 운영 주소/접속 값은 없었습니다. 저장소 이름에 남은 CheonanOn/Merge는 이전 명칭이며 서비스명은 Meoji입니다.
실제 운영 DB 연동, 인터넷 배포, 실제 Ollama 모델 추론은 검증 완료로 주장하지 않습니다.

## 1. 실제 팀 서비스에 통합 (권장)

백엔드 기준: https://github.com/Meoji-NSU-Algorithm/Meoji_BE/tree/develop
프런트 기준: https://github.com/Meoji-NSU-Algorithm/Meoji_FE/tree/main

integration/Meoji_BE.patch와 integration/Meoji_FE.patch는 새 모듈 파일까지 포함하는 완성된 패치입니다.
팀 저장소의 작업 브랜치에서 먼저 `git apply --check`를 실행하세요. 변경 사항이 있으면 보관한 뒤 적용하고, 충돌을 무시해 덮어쓰지 마세요.

```powershell
# 각 팀 저장소 폴더에서 실행 (경로는 실제 위치로 조정)
# Meoji_BE: develop 기반 작업 브랜치
$patch = 'C:\myproject\Merge_chating_Bot_development\meoji-chatbot\integration\Meoji_BE.patch'
git apply --check $patch
git apply $patch

# Meoji_FE: 팀 프런트 작업 브랜치
$patch = 'C:\myproject\Merge_chating_Bot_development\meoji-chatbot\integration\Meoji_FE.patch'
git apply --check $patch
git apply $patch
npm run build
```

패치 변경 내용:
- BE 루트에 meoji_chat 패키지 추가, app/__init__.py에서 register_chat(app) 호출.
- 기존 Flask/SQLAlchemy/JWT를 사용. 행사 DB 스키마 및 기존 행사 데이터는 수정하지 않음.
- FE src/service 추가, Layout.tsx에서 로그인 사용자에게 플로팅 챗봇 표시.
- 기존 api/client.ts가 JWT/토큰 갱신/성공 봉투를 처리. auth:false로 인증을 우회하지 않음.
- 사용자 ID를 React key로 사용해 계정 전환 시 이전 사용자의 화면 상태를 폐기.
- 행사 상세 버튼은 기존 /events/:id 페이지로 이동.

백엔드는 기존 .env 설정과 마이그레이션/수집 절차로 실행합니다. 기존 수집기가 채운 Event/Tag 테이블을 실시간 읽습니다.
팀 모드 대화는 기존 서비스 DB에 저장합니다. 패치 적용 후 팀 마이그레이션 이력을 확인하고 `flask db upgrade`를 실행해야 합니다. 포함된 파일의 기준 리비전은 로컬 백엔드의 b8f24d671a90입니다.
회원 삭제 시 대화, 검색 조건, 요청 제한 기록도 삭제됩니다. 이전 팀 모드 SQLite 기록은 자동으로 이전하지 않습니다.
HTTPS 프록시 뒤에서는 CHAT_ALLOWED_ORIGINS에 실제 HTTPS 출처를 쉼표로 구분해 지정하세요. 팀 모드의 만료 기록 정리는 `flask chat-prune`을 매일 실행하세요.

## 2. 필수 실행 환경

머지 챗봇의 서비스 DB는 **MySQL**입니다. 팀 Flask 백엔드에 챗봇 모듈을 등록하면 기존 MySQL 연결을 재사용해 행사 조회와 대화 저장을 처리합니다.

| 항목 | 설정 위치 | 요건 |
|---|---|---|
| MySQL | 팀 백엔드 환경 | 행사 데이터와 팀 서비스 스키마가 있는 개발 DB |
| DB 접속 | 팀 백엔드의 `SQLALCHEMY_DATABASE_URI` | 팀에서 제공하는 MySQL 접속 설정을 로컬 환경에 등록 |
| 챗봇 테이블 | 팀 백엔드 | 통합 패치 적용 후 개발 DB에 `flask db upgrade` 실행 |
| 프런트 실행 | 팀 프런트 저장소 | 팀 프로젝트의 Node.js 환경과 API 주소 사용 |
| LLM | 백엔드 호스트 | Ollama 실행 및 `gemma4:e2b` 설치. 규칙 검색만 사용하려면 `MEOJI_DISABLE_LLM=1` |

`python server/run.py`는 독립 시연용 진입점입니다. MySQL 연동을 실행하거나 검증할 때는 팀 백엔드의 실행 명령을 사용하세요.

## 3. 대화와 추천

- `천안 이번 주말 무료 축제 추천` → 모든 조건 AND, 실제 한국 날짜 사용
- `가격 무관`, `전체 지역`, `전체 장르`, `날짜 무관`, `장소 무관` → 해당 조건 해제
- `데이트 추천`, `가족 추천` → 명시 취향 누적
- `찜 기반 추천` → 로그인 사용자의 최근 찜 50개 태그를 추가 사용
- `찜 사용 안 함` → 찜 기반 가중치 해제
- `다른 행사` → 이미 보여 준 행사 제외
- `1번 자세히`, `1번 가격 얼마야` → 마지막 추천의 실제 DB 정보 재조회
- `초기화` → 조건 초기화, 대화 삭제 버튼 → 서버 대화/취향 삭제
- 날짜: 오늘/내일/이번 주말/다음 주말/ISO 날짜 또는 날짜 범위

종료 행사는 제외하며 여러 날 행사도 조회 기간과 겹치면 포함합니다.
명시 취향 일치당 3점, 선택한 찜 태그 일치당 1점, 동점은 시작일/ID 순입니다. 추천 근거에는 실제 일치한 소개/태그를 표시합니다.
요금 미상은 무료로 취급하지 않습니다. 팀의 price는 최소 대표 금액이므로 UI에 “원부터”라고 표시합니다.
현재 팀 Event 모델에는 실내/야외 필드가 없어 이 조건은 확인 불가로 처리합니다. 장소 이름에서 추측하지 않습니다.
대화와 추천 순서는 서버 상태가 기준입니다. 클라이언트가 context나 다른 사용자 ID를 주입할 수 없습니다.

## 4. 선택: 실제 로컬 LLM 연결

기본 모델은 Gemma 4 E2B (`gemma4:e2b`)입니다. Ollama를 실행한 뒤 모델을 내려받습니다.

```powershell
ollama pull gemma4:e2b
```

규칙 검색만 사용하려면 서버 환경 변수 `MEOJI_DISABLE_LLM=1`을 설정합니다.

http://127.0.0.1:11434/api/chat에 JSON Schema structured output으로 검색 조건을 요청합니다.
모델은 검색 조건을 추출하고, 추천 후보가 있으면 후보 ID와 답변 형식만 고릅니다. 서버는 ID와 형식을 검증한 후 원본 행사 데이터로 한국어 답변을 구성합니다. 검증 실패 시 기본 답변을 사용합니다. 행사 카드의 값과 순서는 서버의 검색 결과를 사용합니다. 반환값은 다시 검증하고 명시적인 규칙 조건을 우선합니다.
8초 제한/오류/형식 위반 시 규칙 검색으로 돌아가며 UI에 안내합니다. 모델 없이도 서비스는 동작하지만 자유로운 자연어 이해에는 한계가 있습니다.
실제 LLM 응답 품질 평가는 모델과 운영 데이터를 연결한 후 별도로 필요합니다.
공식 API 참고: https://docs.ollama.com/api/chat 및 https://docs.ollama.com/capabilities/structured-outputs
RAG/LangChain은 llm.extract 또는 catalog 저장소 경계를 교체해 확장할 수 있으나 현재 벡터 검색/LangChain 실행을 구현했다고 주장하지 않습니다.

## 5. API

팀 통합 모드에서는 아래 모든 경로에 기존 Bearer JWT가 필요합니다.

| 메서드 | 경로 | 동작 |
|---|---|---|
| GET | /api/chat/status | 저장소 연결/진행 중·예정 행사 수 |
| GET | /api/chat/history | 현재 사용자 대화/조건 복원 |
| POST | /api/chat | message와 request_id로 질문 |
| DELETE | /api/chat/history | 현재 사용자 대화/조건 삭제 |

성공: `{success:true,data:...}`. 실패: `{success:false,code,message}`와 HTTP 400/401/403/409/429/503 등.
request_id는 16~80자 영숫자/밑줄/하이픈(브라우저 UUID 권장). 같은 ID/질문은 같은 응답을 반환하고 중복 저장하지 않습니다.
다른 질문에 같은 ID를 재사용하면 409입니다. 요청 중 대화가 삭제되거나 다른 탭에서 먼저 변경되면 409로 재동기화를 요구합니다.
질문 최대 500자, JSON 최대 8KB, 사용자당 분당 20회. 최근 대화 30회만 유지합니다.

## 6. 운영 실행과 보관

- 팀 서비스는 기존 백엔드 실행 환경을 사용합니다.
- 30일 지난 대화는 조회에서 제외됩니다. 팀 백엔드에서 `flask chat-prune`으로 만료 기록을 정리합니다.
- 여러 서버, 대규모 행사 데이터(10,000개 초과), 의미 기반 벡터 검색은 추가 설계가 필요합니다. 현재 상한 초과를 조용히 잘라 추천하지 않고 오류로 처리합니다.

## 7. 테스트

```powershell
npm test
npm run build
python server/test.py
# 팀 ORM까지 검증할 때: 해당 백엔드 의존성이 설치된 Python 사용
$env:MEOJI_BE_PATH = 'C:\path\to\Meoji_BE'
python server/test.py
```

통합 테스트는 팀 앱과 실제 ORM을 사용하되 SQLite 메모리 DB만 생성합니다. 운영/개발 MySQL에는 연결하거나 테이블을 삭제하지 않습니다.
테스트의 가상 행사는 server/tests에만 있으며 서비스 기동 시 로딩되지 않습니다.

## 개발 원칙 가정

별도 정의가 없는 ‘소프트웨어 개발 3원칙’은 KISS, DRY, YAGNI로 해석합니다.
KISS: Flask와 기존 ORM, 작은 서비스 계층. DRY: 인증/행사 모델/API 클라이언트 재사용. YAGNI: 실제 필요가 확인되지 않은 별도 벡터 DB·에이전트 프레임워크는 추가하지 않습니다.
`meoji_chat_v04` 마이그레이션은 MySQL/MariaDB의 추천 응답 컬럼을 MEDIUMTEXT로 확장합니다. 팀 서버에서는 패치 적용 후 기존 절차로 `flask db upgrade`를 실행하세요.

## 8. 기능별 코드와 처리 흐름

브라우저는 질문과 요청 ID를 전송합니다. Flask는 사용자 식별 → 이전 대화 조회 → 행사 목록 조회 → 필요한 경우 모델로 조건 추출 → 필터·순위 계산 → 답변 저장 순서로 처리합니다. 화면은 갱신된 기록에서 답변과 행사 카드를 렌더링합니다.

| 기능 | 진입점 | 구현 |
|---|---|---|
| 질문 전송 | [ServiceChat.tsx](src/service/ServiceChat.tsx) 의 `send()` | [api.ts](src/service/api.ts)에서 POST 요청을 보냅니다. 재시도에 같은 요청 ID를 사용합니다. |
| 이전 조건 유지 및 변경 | [engine.py](server/meoji_chat/engine.py) 의 `parse()` | 저장된 조건을 복사한 뒤 이번 질문에 해당하는 조건을 추가, 교체 또는 해제합니다. |
| 행사 검색과 추천 | [engine.py](server/meoji_chat/engine.py) 의 `matches()`, `rank_events()` | 선택한 지역 중 하나와 일치해야 하며, 지역 외 필터도 모두 만족해야 합니다. 상위 3건과 근거를 반환합니다. |
| 다음 추천과 상세 | [engine.py](server/meoji_chat/engine.py) 의 `respond()` | “다른 행사”는 이미 표시한 IDs를 빼고, “1번 자세히”는 마지막 추천 배열의 첫 ID를 찾아 현재 행사 정보로 답합니다. |
| 대화 복원과 삭제 | [api.py](server/meoji_chat/api.py) 의 `history()`, `clear()` | 현재 사용자 범위의 기록을 조회·삭제합니다. UI는 행사 상태 요청과 별개로 기록을 표시합니다. |
| 행사 카드 | [ChatParts.tsx](src/service/ChatParts.tsx) 의 `EventCards()` | DB에서 받은 일정, 장소, 요금, 추천 이유를 표시합니다. 팀 모드에서는 기존 상세 페이지로 연결합니다. |

예를 들어 **“천안 이번 주말 행사 추천” → “무료만”**은 지역·날짜를 유지한 채 무료 조건을 추가합니다. **“가격 무관”**은 가격 조건만 지웁니다. 여러 지역을 함께 지정하면 합집합으로 검색합니다. 예를 들어 **“서울과 인천은 제외하고 아산 추천”**의 검색 지역은 아산입니다.

## 9. API 요청·응답 상세

`POST /api/chat` 요청 예시입니다. 서버는 이 두 필드만 받으며, 이전 대화 조건은 서버에서 조회합니다.

```json
{
  "message": "천안 이번 주말 무료 행사 추천",
  "request_id": "a0f18136-b514-4e93-8d70-1b14e6db8a6c"
}
```

| 응답 | data 필드 |
|---|---|
| 추천 | `message`, `context`, `recommendations`, `total`, `as_of`, `engine`, `source`. 모델 호출 실패 시 `notice`가 추가될 수 있습니다. |
| 기록 | `context`, `version`, `exchanges`. 각 기록은 `question`과 `response`를 포함합니다. |
| 상태 | `ready`, `event_count`, `engine`, `model`, `source`. `model`은 선택된 모델을 나타내며 실제 Ollama 기동 확인을 뜻하지 않습니다. |
| 삭제 | `cleared: true` |

추천 항목은 `{event, reasons}` 형태입니다. `total`은 추천 카드 수가 아니라 이번 추천에서 조건을 통과한 후보 수입니다. 상세 조회는 지정한 행사 한 건을 반환합니다. 조건에 맞는 행사가 없으면 성공 응답과 빈 추천 배열을 반환합니다.

| 실패 코드 | 의미 |
|---|---|
| `CHAT_INPUT` | 입력 형식, 메시지 길이 또는 요청 ID 오류 |
| `CHAT_ORIGIN` | 브라우저 요청 출처가 허용 범위 밖임 |
| `CHAT_TOO_LARGE` | 요청 본문 한도 초과 |
| `CHAT_CONFLICT` | 같은 ID에 다른 질문을 보냈거나, 처리 도중 대화 상태가 바뀜 |
| `CHAT_RATE_LIMIT` | 분당 요청 제한 도달 |
| `CHAT_CATALOG_UNAVAILABLE` | 행사 저장소 조회 실패 |
| `CHAT_STORE_UNAVAILABLE` | 대화 저장소 처리 실패 |
| `CHAT_ENGINE_ERROR` | 추천 계산 중 오류 |

## 10. MySQL 연결 확인

`integration.py`의 `register_chat(app)`이 팀 Flask 앱에 챗봇을 등록합니다. `MeojiRepository`는 팀 MySQL의 행사 테이블을 조회하고, `SQLStore`는 같은 DB에 대화와 검색 조건을 저장합니다.

- `chat_conversations`에는 검색 조건과 대화 버전을 저장합니다.
- `chat_exchanges`에는 질문과 답변을 저장합니다.
- `chat_limits`에는 요청 횟수를 저장합니다.

팀 백엔드에 로그인한 상태로 `GET /api/chat/status`를 확인하세요. `source: meoji-db`는 팀 연동 경로를 뜻합니다. `event_count: 0`이면 조회 가능한 행사가 없는 상태이고, `503 CHAT_CATALOG_UNAVAILABLE`이면 행사 저장소 조회가 실패한 상태입니다. 실제 MySQL 접속 및 운영 마이그레이션은 아직 검증되지 않았습니다.

## 대화 개인정보 최소화

새 요청부터 질문 원문은 기록에 저장하지 않습니다. 서버는 동일 요청 재시도를 판별하기 위한 키 기반 해시와 추천에 필요한 조건·응답만 저장합니다. 화면 기록에는 질문 원문 대신 “행사 검색 요청”이 표시됩니다. 모델이 반환한 지역·취향은 서비스가 지원하는 목록으로 제한합니다.

기존 질문 원문은 조회 화면에 반환하지 않으며 기존 DB 행은 만료 삭제 대상입니다. 대화 삭제 기능으로 현재 사용자의 기록을 즉시 지울 수 있습니다. 팀 백엔드의 만료 기록은 `flask --app wsgi chat-prune`으로 정리합니다. 운영에서는 배포 환경에 맞는 주기 실행, 백업 보관·삭제 및 개인정보 처리방침 검토가 필요합니다.

## 챗봇 담당자용 로컬 개발 실행

카카오 키 없이 챗봇을 검증하려면 아래 두 터미널을 사용합니다.
필수 요건은 팀 백엔드의 가상환경과 의존성, 로컬 MySQL, 팀 .env의 MySQL 접속 설정,
적용된 챗봇 마이그레이션입니다. Ollama는 기존 MEOJI_OLLAMA_MODEL 설정을 사용합니다.

터미널 1에서 개발 API를 실행합니다.

~~~powershell
cd 'C:\myproject\Merge_chating_Bot_development\meoji-chatbot'
..\Meoji_BE\.venv\Scripts\python.exe .\server\dev.py
~~~

터미널 2에서 챗봇 UI를 실행합니다.

~~~powershell
cd 'C:\myproject\Merge_chating_Bot_development\meoji-chatbot'
$env:MEOJI_API_PROXY = 'http://127.0.0.1:5002'
npm.cmd run dev -- --port 5174 --strictPort
~~~

브라우저에서 http://127.0.0.1:5174/ 를 엽니다.
행사 조회와 대화 저장은 팀 MySQL 모델과 기존 챗봇 구현을 사용합니다.
MEOJI_BE_PATH를 설정하면 다른 로컬 백엔드 체크아웃을 지정할 수 있습니다.

개발 API는 127.0.0.1:5002에 바인딩하고 로컬 MySQL 주소만 허용합니다.
이 프로세스에 전용 임시 사용자를 만들며 모든 탭은 그 개발 대화를 공유합니다.
실제 회원의 찜은 사용하지 않습니다. 여러 계정의 격리 검증은 팀 인증 통합에서 수행합니다.
대화 삭제 버튼으로 개발 대화를 지울 수 있고 정상 종료 시 임시 사용자와 대화도 정리합니다.
강제 종료나 전원 차단 시 임시 사용자가 남을 수 있으며 이메일 도메인은 local-chat.invalid입니다.
팀 서비스의 JWT 인증 설정은 별도로 유지되며 이 실행 파일은 로컬 개발 용도로 사용합니다.

개발 서버는 시작 시 gemma4:e2b를 최대 60초 동안 미리 불러옵니다.
모델 요청은 GPU 사용 여부를 Ollama가 자동 선택하도록 합니다.
개발 모드는 MEOJI_OLLAMA_KEEP_ALIVE=-1을 기본으로 사용해 모델을 메모리에 유지합니다.
GPU와 RAM을 계속 사용하므로 개발을 끝내면 개발 서버를 종료하고 필요하면 ollama stop gemma4:e2b로 모델을 내립니다.
개발 서버는 60초마다 모델 로딩을 재확인합니다. 모델이 내려갔거나 Ollama가 재시작되면 다시 준비합니다.
Ollama 프로세스가 종료된 경우에는 Ollama를 실행해야 하며, 개발 서버는 실행 후 재연결을 시도합니다.
팀 서비스의 기본 유지 시간은 15분이며 MEOJI_OLLAMA_KEEP_ALIVE로 조정할 수 있습니다.
모델 사전 로딩 실패 시 로그에 실패 유형을 남기고 기존 규칙 검색으로 계속 실행합니다.
모델 변경 없이 측정한 연속 요청 3회의 소요 시간은 1.78초, 0.70초, 0.55초였습니다.
이 값은 해당 로컬 실행의 측정치이며 동시 요청이나 장시간 유휴 후의 응답 시간을 보장하지 않습니다.
