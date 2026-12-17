# ISF AI Platform

> **ISF 멀티 LLM 프로젝트** — GPT, Claude, Gemini를 한 화면에서 선택하고 비교하며,
> 개인·그룹 대화와 파일 기반 AI 도구를 사용할 수 있는 대학생 프로젝트입니다.

## 목차

1. [프로젝트 소개](#1-프로젝트-소개)
2. [프로젝트 정보](#2-프로젝트-정보)
3. [프로젝트 결과물](#3-프로젝트-결과물)

## 1. 프로젝트 소개

### 프로젝트명

**ISF AI Platform (ISF 멀티 LLM 프로젝트)**

### 프로젝트 소개

서로 다른 생성형 AI 서비스를 별도 사이트에서 오갈 필요 없이, 한 웹 애플리케이션에서 사용하고 답변을 비교할 수 있도록 만든 프로젝트입니다.
개인 대화와 초대 링크 방식의 그룹 대화를 제공하며, 대화 기록·파일·벡터 검색을 PostgreSQL 기반으로 관리합니다.

### 주요 기능

| 구분 | 기능 |</p>
| AI 모델 | 개인 대화에서 OpenAI GPT, Anthropic Claude, Google Gemini 중 하나 또는 여러 모델 선택·비교 |</p>
| 개인 대화 | 답변 스트리밍, 대화 저장·이름 변경·삭제·고정, 프로젝트별 분류 |</p>
| 그룹 대화 | 최대 20명, 초대 링크(10분 유효), 참여자별 메시지, `@AI` 호출, 그룹별 대화 문맥 검색 |</p>
| 파일 | 이미지·PDF·텍스트·Office·한글·음성 파일 첨부 및 내용 분석 |</p>
| AI 도구 | 계산, 시각·날씨·환율 조회, 웹 검색, 과거 대화 검색, 문서 생성·수정, 이미지 생성 |</p>
| 계정 | 이메일·비밀번호 및 선택적 Google OAuth 로그인, 개인 설정 |</p>
| 관리자 | 사용자·1:1 대화·그룹 대화 확인, 내보내기, 키워드·의미 기반 메시지 검색 |</p>

모델 API 키와 일부 선택 기능에 필요한 키는 서버 환경에 설정해야 합니다. 선택한 모델로 질문이나 파일 내용이 전송되므로 각 제공자의 API 정책과 사용 요금을 확인하세요.

### 디렉터리 구조

```text
isf-ai-platform/
├── app.py                 # Flask 앱 생성, 설정, 라우트 등록
├── models.py              # 사용자·대화·프로젝트·그룹·임베딩 DB 모델
├── extensions.py          # SQLAlchemy와 Flask-Migrate 초기화
├── create_admin.py        # 관리자 계정 생성
├── *.html                 # Jinja 템플릿 (프로젝트 루트)
├── routes/                # 로그인, 채팅, 그룹, 관리자 등 HTTP 라우트
├── services/              # LLM 연결, 도구, 파일, 임베딩 등 서비스 로직
├── migrations/            # Alembic/Flask-Migrate DB 변경 이력
├── database/              # DB 초기화·업그레이드 SQL 참고 자료
├── static/
│   ├── css/               # 화면 스타일
│   ├── js/                # 브라우저 동작
│   ├── icons/             # PWA 아이콘
│   └── manifest.json      # 웹 앱 설치 정보
├── docs/screenshots/      # README에 추가할 화면 캡처
├── requirements.txt       # Python 의존성
└── .env.example           # 환경 변수 예시
```

### 간단한 구조

```mermaid
flowchart LR
    Browser[브라우저 HTML/CSS/JavaScript] --> Flask[Flask routes]
    Flask --> Services[AI·파일·도구 services]
    Services --> LLM[OpenAI / Anthropic / Google Gemini]
    Flask --> DB[(PostgreSQL + pgvector)]
    Flask --> Files[서버 파일 저장소]
```

## 2. 프로젝트 정보

### 사용 기술

- **Backend:** Python, Flask, SQLAlchemy, Flask-Migrate
- **Database:** PostgreSQL, `pgvector` 확장
- **Frontend:** HTML, CSS, JavaScript, Jinja 템플릿
- **LLM SDK:** OpenAI, Anthropic, Google Gen AI
- **파일 처리:** pypdf, PyMuPDF, Pillow, openpyxl, python-docx, python-hwpx, ReportLab 등

### 설치 및 실행

#### 준비물

- Python **3.10 이상** (권장: 3.11 이상)
- `pgvector` 확장을 설치할 수 있는 PostgreSQL 서버
- 사용할 AI 모델의 API 키 한 개 이상
- Git

이 저장소에는 `docker-compose.yml`이 포함되어 있지 않습니다. PostgreSQL 서버와 `pgvector` 확장은 별도로 준비해 주세요.
마이그레이션이 `vector` 확장을 활성화하므로, DB 서버에 pgvector가 설치되어 있고 DB 계정에 확장 생성 권한이 있어야 합니다.

#### Windows PowerShell

프로젝트 폴더에서 실행합니다.

```powershell
git clone https://github.com/ililvi/isf-ai-platform.git
cd isf-ai-platform

py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env`를 열어 PostgreSQL 주소와 사용할 API 키를 입력합니다. API 키가 없는 모델은 사용할 수 없습니다. Google 로그인은 선택 기능이며, 사용하려면 Google OAuth Client ID와 Secret도 설정해야 합니다.

```dotenv
SECRET_KEY=긴_임의_문자열로_변경
DATABASE_URL=postgresql://isf_user:비밀번호@127.0.0.1:5432/isf

OPENAI_API_KEY=
ANTHROPIC_API_KEY=
GEMINI_API_KEY=

# 선택 기능
EMBEDDING_API_KEY=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
TAVILY_API_KEY=
GOOGLE_MAPS_API_KEY=
```

`EMBEDDING_API_KEY`가 비어 있으면 벡터 임베딩 생성에 `OPENAI_API_KEY`를 사용합니다. 둘 다 없으면 의미 검색은 비활성화되고 키워드 검색만 사용할 수 있습니다. Gemini 키는 환경 변수에 넣거나 로그인 후 계정 설정에서 등록할 수 있습니다.

Google OAuth를 로컬에서 사용할 경우 Google Cloud OAuth 설정의 승인된 리디렉션 URI에 아래 주소를 추가합니다.

```text
http://127.0.0.1:5000/auth/google/callback
```

HTTPS 도메인이나 Tailscale Funnel로 접속한다면 실제 접속 주소에 `/auth/google/callback`을 붙인 주소도 Google OAuth 설정에 추가해야 합니다.

DB 테이블을 만들거나 업데이트하고 Flask 서버를 시작합니다.

```powershell
.\.venv\Scripts\python.exe -m flask --app app db upgrade
.\.venv\Scripts\python.exe app.py
```

브라우저에서 [http://127.0.0.1:5000](http://127.0.0.1:5000)을 엽니다.
처음 실행 후 관리자 화면이 필요하면 별도 터미널에서 실행하고 안내에 따라 관리자 아이디와 비밀번호를 입력합니다.

```powershell
.\.venv\Scripts\python.exe create_admin.py
```

데이터베이스 연결 상태는 [http://127.0.0.1:5000/api/db-check](http://127.0.0.1:5000/api/db-check)에서 확인할 수 있습니다.

#### macOS / Linux

```bash
git clone https://github.com/ililvi/isf-ai-platform.git
cd isf-ai-platform
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

`.env`와 DB를 준비한 다음 실행합니다.

```bash
python -m flask --app app db upgrade
python app.py
```

#### 컴파일과 프론트엔드 빌드

프론트엔드는 별도 Node.js 빌드 과정을 사용하지 않습니다. Flask가 HTML/Jinja, CSS, JavaScript 파일을 직접 제공합니다. 따라서 별도의 `npm run build` 명령은 없습니다.

#### 브라우저 지원

최신 Chrome 또는 Edge 사용을 권장합니다. 화면은 Fetch, 스트리밍 응답, localStorage, Service Worker 등 최신 브라우저 기능을 사용합니다. Firefox와 Safari의 전체 기능은 현재 별도 호환성 테스트가 완료되지 않았습니다.

### 간단한 사용 방법

1. 이메일 또는 Google 계정으로 가입·로그인합니다.
2. 개인 대화 상단 모델 메뉴에서 GPT, Claude, Gemini 중 하나 이상을 선택합니다. 여러 모델을 고르면 같은 질문의 답변을 비교할 수 있습니다. 그룹 대화에서는 각 `@AI` 요청에 사용할 모델 하나를 선택합니다.
3. 질문을 입력해 전송합니다. 필요한 경우 파일을 첨부하거나 이미지 생성 모드를 선택합니다.
4. 왼쪽 사이드바에서 프로젝트를 만들고 대화를 분류하거나, 이전 대화를 고정·이름 변경·삭제합니다.
5. 그룹 대화는 사이드바의 **그룹 대화**에서 만들 수 있습니다. 초대 링크는 발급 후 10분 동안 유효하며, 링크를 받은 사용자는 로그인 후 초대 링크를 입력해 참여합니다. 그룹에서 AI를 부를 때는 메시지를 `@AI`로 시작합니다.
6. 관리자 계정은 `/admin`에서 사용자와 대화 내역을 확인할 수 있습니다.

### 파일 지원과 저장 방식

- 첨부 파일: JPEG, PNG, GIF, WEBP, PDF, TXT, Markdown, CSV, JSON, XML, DOCX, XLSX, PPTX, HWP, HWPX 및 지원되는 음성 형식
- 업로드 크기 제한: 파일당 최대 10 MB
- 음성 파일 전사에는 `OPENAI_API_KEY`가 필요합니다.
- 생성 파일: TXT, Markdown, CSV, JSON, PDF, DOCX, XLSX, HWPX
- 개인 대화는 PostgreSQL의 JSONB 문서에 저장되고, 의미 검색용 텍스트 임베딩은 `conversation_embeddings` 테이블에 저장됩니다.
- 그룹 대화는 방·참여자·초대·메시지·첨부 테이블로 관리하며, 의미 검색용 임베딩은 `group_message_embeddings`에 저장됩니다.
- 파일 바이너리는 PostgreSQL에 직접 넣지 않고 서버 파일 저장소에 두며, DB에는 파일 이름과 경로 등의 메타데이터를 보관합니다. 기본 저장 위치는 `instance/generated_media/`입니다.

데이터를 백업할 때는 PostgreSQL DB뿐 아니라 `GENERATED_MEDIA_DIR` 또는 기본 파일 저장 폴더도 함께 백업해야 합니다. 사용자가 선택한 LLM을 호출할 때 질문과 첨부 내용이 해당 AI 제공자에게 전송될 수 있습니다.

## 3. 프로젝트 결과물

### 기능별 화면

아래 파일 이름으로 캡처를 `docs/screenshots/`에 저장한 뒤 README의 주석 처리된 이미지 링크를 해제하면 화면이 표시됩니다. 캡처에는 API 키, 이메일, 초대 토큰 등 민감한 정보가 보이지 않도록 확인해 주세요.

[로그인 및 회원가입]
<p align="center">
<img width="1340" height="713" alt="01-login" src="https://github.com/user-attachments/assets/1bc156ce-5fd2-4a08-84ef-57d067fb3979" /></p>

[개인 대화와 모델 선택]
<p align="center">
<img width="1919" height="1020" alt="02-personal-chat" src="https://github.com/user-attachments/assets/fd977038-7b82-4b0d-8325-e134ed23d6bd" /></p>

[다중 모델 답변 비교]
<p align="center">
<img width="1280" height="662" alt="KakaoTalk_20261216_110932308" src="https://github.com/user-attachments/assets/6e6647c7-6415-4baa-8445-708407d6d75d" />
</p>

[파일 첨부 및 AI 도구]
<p align="center">
<img width="661" height="450" alt="04-files-and-tools" src="https://github.com/user-attachments/assets/0ac84ed0-ed09-400e-bdb6-2bdb5a92fd16" /></p>

[프로젝트와 대화 기록]
<p align="center">
<img width="271" height="505" alt="05-projects-and-history" src="https://github.com/user-attachments/assets/fc2b67d4-122a-46d7-bc29-9bee7b2f26e1" /></p>

[초대 링크 그룹 대화]
<p align="center">
<img width="267" height="336" alt="06-group-chat" src="https://github.com/user-attachments/assets/19411abe-47a6-4b34-a9f2-9e1c5e1e19e0" /></p>

[관리자 대화 모니터링]
<p align="center">
<img width="1099" height="515" alt="07-admin-console" src="https://github.com/user-attachments/assets/1615844d-cdf6-4d1b-b8cc-3e38d57db16c" /></p>

[관리자 키워드·의미 검색]
<p align="center">
<img width="658" height="166" alt="8" src="https://github.com/user-attachments/assets/aee16122-fc99-450b-a32b-cee39094802a" /></p>


### 코드 설명

- `routes/`는 웹 페이지와 로그인, 채팅, 프로젝트, 그룹 대화, 관리자 API 요청을 처리합니다.
- `services/`는 모델별 API 어댑터와 공통 도구 실행, 파일 분석·생성, 임베딩 검색을 담당합니다.
- `models.py`는 SQLAlchemy 데이터 구조를 정의하고, `migrations/`는 DB 변경 내역을 관리합니다.
- `static/js/`와 `static/css/`는 브라우저 화면 동작과 스타일을 담당합니다.
- 개인 대화의 AI 응답은 스트리밍 방식으로 표시됩니다. 그룹 메시지는 서버 API를 주기적으로 확인해 새 메시지를 반영하고, 그룹 AI 작업은 DB 작업 상태로 관리됩니다.

### 프로젝트 회고 초안

이 프로젝트를 통해 여러 LLM을 연결할 때 모델마다 다른 API 형식과 기능을 공통 화면에 맞추는 구조가 필요하다는 점을 다뤘습니다.
대화 저장, 파일 처리, 그룹 초대, 권한 확인, 벡터 검색도 함께 구현하면서 AI 답변 외에 데이터와 사용 흐름을 설계하는 일이 중요하다는 것을 확인했습니다.
다음 개선 단계로 자동화 테스트 확대, 배포 환경 정리, 브라우저별 검증을 진행할 수 있습니다.

오픈소스 공개를 원한다면 MIT를 후보로 검토할 수 있습니다. 이 경우 팀원들의 동의를 확인하고 저장소 루트에 실제 MIT `LICENSE` 파일을 추가해야 합니다.
또한 아래 외부 라이브러리 라이선스, 특히 PyMuPDF의 조건과 프로젝트 라이선스가 함께 적용될 수 있는지 배포 전에 확인해야 합니다.

