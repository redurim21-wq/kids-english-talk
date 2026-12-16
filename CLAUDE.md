# English Daily — 프로젝트 규칙

매일 KST 06시 전에 토익 독해(Part 5·6·7)와 생활 회화 퀴즈를 자동 생성해 GitHub Pages로 배포하는 무료 학습 웹앱이다.
같은 앱 안에 기존 "아이영어톡"(부모가 아이에게 할 영어 표현 추천)을 탭으로 통합한다. 기존 코드와 설명은 `legacy/kids-talk.md`에 있다.
저장소는 기존 아이영어톡 저장소 `redurim21-wq/kids-english-talk`를 그대로 쓴다. 전체 설계는 `PLAN.md`에 있다. 작업 전에 해당 단계 섹션을 반드시 읽는다.

## 확정 결정 (바꾸지 말 것)

- 배포: GitHub Pages, 공개 저장소. 서버·DB·로그인 없음.
- 풀이 기록: 브라우저 `localStorage`에만 저장. 기기 간 옮기기 기능은 1차에서 만들지 않는다.
- 음성 품질: 브라우저 기본 음성(Web Speech)은 마지막 대체 수단일 뿐이다. 문제는 `edge-tts` MP3, 아이영어톡은 Google Cloud TTS MP3를 쓴다.
- 음성: `edge-tts` MP3. 최근 30일치만 Pages에 배포하고, **MP3는 main 브랜치에 커밋하지 않는다**.
- 검증: 모든 문항을 규칙 검사 + 별도 Gemini 호출로 교차 풀이.
- 아이영어톡: 같은 앱의 탭. 앱은 Gemini를 직접 부르지 않고 **Supabase Edge Function `talk`**을 부른다. Gemini 키는 그 함수의 Secret에만 있다.
- 공유: 헤더의 "앱 공유"는 주소만 복사한다. 링크를 받은 사람은 키 입력 없이 모든 탭을 쓴다. 웹앱 어디에도 Gemini 키가 없다.

## 폴더 구조

```
.github/workflows/daily.yml
generator/   generate_daily.py, schemas.py, prompts.py, validate.py, tts.py, requirements.txt
data/        today.json, index.json, state.json, history/YYYY-MM-DD.json, reserve/
web/         index.html, config.js, app.js, quiz.js, talk.js, manifest.json, sw.js, icons/
supabase/    functions/talk/index.ts, migrations/ (talk_usage 테이블)
legacy/      kids-talk.md (예전 아이영어톡 설명서), design-preview.html (화면 디자인 미리보기). 둘 다 참고용, 수정하지 않음
tests/       pytest
```

## 핵심 규칙

- **브랜치**: 모든 작업은 `dev` 브랜치에서 한다. `main`에는 지금 서비스 중인 기존 아이영어톡(루트의 `index.html`, `manifest.json`, 아이콘 PNG)이 있으므로 4단계 전환 전까지 `main`에 커밋·푸시하지 않는다.
- **기존 파일**: 루트의 기존 `index.html`은 전환 때 `legacy/`로 옮긴다. 아이콘 PNG(`apple-touch-icon.png`, `favicon-32.png`, `icon-192.png`, `icon-512.png`)는 새 앱에서 재사용한다.

- **날짜**: 항상 `zoneinfo("Asia/Seoul")` 기준. `day_index = (오늘 - START_DATE).days`. 짝수면 Part 6, 홀수면 Part 7. `START_DATE`는 설정값.
- **예약 실행**: 하루 네 번(KST 05:17, 11:23, 14:37, 17:41) + `workflow_dispatch`(date, force 입력) + main의 `web/`·`generator/` 변경 푸시. GitHub 예약은 몇 시간씩 늦으므로 **다음 날 문제를 미리** 만든다(오늘 것이 없으면 오늘 먼저). 내일 것에 예비 문제가 있으면 그 파트만 다시 만든다.
- **보여 줄 날짜**: 앱이 `index.json`에서 한국 날짜 기준 오늘까지의 최신 문제를 고른다. 앞날 문제는 화면에 내보내지 않는다.
- **Gemini**: `google-genai` SDK. 응답은 Pydantic 모델을 `response_schema`로 지정해 JSON 강제. 모델명은 환경변수 `GEMINI_MODEL`, 붐비거나 한도를 다 쓰면 `GEMINI_FALLBACK_MODEL`(쉼표로 여러 개)을 번갈아 쓴다(코드에 하드코딩 금지).
- **비밀값**: `GEMINI_API_KEY`는 로컬 `.env`(반드시 `.gitignore`) 또는 Actions Secrets에서만 읽는다. 키를 출력·로그·커밋하지 않는다.
- **실패 처리**: 파트별로 독립 생성. 문항은 최대 3회 재시도 후 `data/reserve/`에서 채운다. TTS 실패는 해당 `audio`를 `null`로 두고 계속 진행한다(전체 중단 금지).
- **중복 실행**: 해당 날짜 파일이 있으면 건너뛴다. `--force`일 때만 덮어쓴다.

## 출제 기준 (토익 650~750점, 초중급)

| 영역 | 분량 | 기준 |
| --- | --- | --- |
| Part 5 | 매일 4 | 12~16단어. 기초 문법 3(조동사·시제·수일치·전치사/접속사·관계사, 겹치지 않게) + 어휘 1 |
| Part 6 | 격일 1세트 4 | 공지·안내 이메일·일정 변경, 100~130단어. 문법 2 + 문맥 어휘 1 + 문장 고르기 1. 빈칸 `[[1]]`~`[[4]]` |
| Part 7 | 격일 1세트 3 | 예약 확인서·일정표·영수증/쿠폰·짧은 기사, 120~160단어 단일 지문. 목적 1 + 세부 정보 2 |
| 회화 | 매일 5 | 가족·가정 2, 여행·외출 1~2, 직장·동료 1~2. 아래 패턴 중 3개 이상 |

회화 패턴 (pattern_id): 1 Do you want me to + R / 2 How come + S + V / 3 When did you + R / 4 Have you ever + p.p. /
5 Do you know + Wh- + S + V / 6 Do you want to + R / 7 Are you gonna + R / 8 How was(were) + 명사 /
9 Did you + R / 10 Are you still + V-ing·형용사 / 11 How long does it take to + R.
`state.json`의 누적 출제 횟수가 가장 적은 3개를 매일 필수로 배정한다.
회화 예문은 구어체(gonna 등)를 허용하되 해설에 표준형을 함께 적는다.

해설 규칙: 한 줄 공식(약어는 R, S, V, p.p.만) → 정답 이유 1~2문장 → 가장 헷갈리는 오답이 틀린 이유 1문장 → 단어 2~3개.

## 규칙 검사 (validate.py)

보기 4개·중복 없음·answer_index 0~3 / 빈칸 `-------` 정확히 1개 / 빈칸에 정답을 넣은 문장 == completed_sentence /
단어 수 범위(Part 5는 ±2 허용) / 해설·오답 팁·단어 필드 비어 있지 않음 / 필수 회화 패턴 포함.
교차 풀이: 정답을 가린 문항을 별도 호출로 풀게 하고 "정답이 하나뿐인가"도 묻는다. 불일치면 그 문항만 재생성.

## 웹앱 규칙

- 화면 구성·색·카드 모양은 `legacy/design-preview.html`을 기준으로 한다.

- 빌드 도구 없는 HTML/JS + Tailwind CDN(기존 아이영어톡 디자인에 맞춤). 휴대폰 세로 기준, PC에서는 최대 폭 720px.
- 아래쪽 탭 5개: 오늘 / 독해 / 복습 / 아이영어톡 / 설정. 탭 해시 `#quiz` `#review` `#talk` `#settings`.
- 사용자에게 보이는 문자열을 HTML에 넣을 때는 반드시 escape한다(기존 `escapeHtml` 재사용).
- `<audio>` 요소 하나를 재사용하고, 재생은 항상 사용자 터치 핸들러 안에서 시작한다(iOS Safari).
- 속도 0.75/1.0/1.2는 `playbackRate` + `preservesPitch`. MP3가 없을 때만 Web Speech로 대체하고, 그때도 이름에 Natural·Online·Neural·Google·Samantha가 든 영어 음성을 먼저 고른다.
- 서비스 워커는 화면 파일만 캐시. `data/*.json`은 network-first.

## 아이영어톡 탭 규칙

- **기준 코드는 `main` 브랜치 루트의 `index.html`(지금 서비스 중인 최신판)**이다. `legacy/kids-talk.md`는 그보다 오래된 설명서라 참고만 한다. 두 내용이 다르면 루트 `index.html`을 따른다.
- 루트 `index.html`의 프롬프트·응답 스키마·화면을 그대로 옮긴다. 바뀌는 것은 아래 항목뿐이다.
- **삭제**: API 키 입력 창, "배우자 공유" 버튼, `#key=` 링크 처리, localStorage의 키 저장.
- **호출 경로**: 앱 → `TALK_ENDPOINT`(config.js, Supabase 함수 주소) → Gemini. 앱이 보내는 것은 `{ text, device_id }`뿐이다.
- **Edge Function `talk`** (Deno/TypeScript):
    - Secret `GEMINI_API_KEY`, 환경변수 `TALK_MODEL`(기존 코드의 모델명을 기본값으로 쓰되 하드코딩 금지).
    - 시스템 지시문과 응답 스키마는 함수 안에 둔다(앱에서 바꿀 수 없게).
    - CORS는 GitHub Pages 주소와 `http://localhost:8000`만 허용한다.
    - 입력 200자 제한, 빈 입력 거절.
    - 사용량 제한: `talk_usage(day date, device_id text, count int)` 테이블로 기기당 하루 30회, 전체 하루 500회. 넘으면 429와 한국어 안내 문구.
    - 테이블은 RLS를 켜고 정책을 두지 않는다(함수만 service role로 접근).
- `device_id`는 앱이 처음 열릴 때 만든 임의 UUID(localStorage). 로그인 아님.
- 오류 시 탭 안에 한국어 안내: 사용량 초과, 네트워크 오류, 응답 해석 실패를 구분한다.
- **아이영어톡 음성 (Google Cloud TTS)**:
    - `talk` 함수가 Gemini 응답을 받은 뒤, 부모 표현 3개·아이 답변 3개·부모 후속 반응 3개·핵심 단어의 MP3를 Google Cloud TTS로 만들어 URL을 함께 돌려준다.
    - Secret `GOOGLE_TTS_API_KEY`(Text-to-Speech API만 허용하도록 제한한 키), 환경변수 `TTS_VOICE`(en-US 고품질 음성, 기본값은 함수에서 정하고 하드코딩 금지).
    - 캐시: Supabase Storage 공개 버킷 `talk-audio`에 `sha256(문장+음성)`.mp3로 저장하고, 같은 문장은 다시 만들지 않는다.
    - 월 사용 글자 수를 `tts_usage(month text, chars int)`에 기록하고, 설정값 `TTS_MONTHLY_CHAR_LIMIT`을 넘으면 MP3 없이 응답한다(앱은 브라우저 음성으로 대체).
    - 0.8x 버튼은 같은 MP3를 `playbackRate`로 느리게 재생한다(따로 만들지 않음).
- 앱 전체에서 `<audio>` 요소 하나를 함께 쓴다. 문제 탭과 아이영어톡이 동시에 소리 내지 않는다.

## 작업 방식

- `PLAN.md` 로드맵의 **한 단계씩** 진행하고, 완료 기준을 확인한 뒤 멈춰서 결과를 보고한다.
- `validate.py`와 날짜 계산은 pytest로 테스트한다.
- 새 의존성을 추가하면 `requirements.txt`에 버전을 고정한다.

## Python 버전

- PC와 GitHub Actions 모두 **Python 3.14**. 가상환경은 `py -3.14 -m venv .venv`로 만들고, 항상 `.venv` 안의 Python만 쓴다(이 PC에는 3.10도 있다).

## 명령어

```
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r generator/requirements.txt
python -m generator.generate_daily --date 2026-12-14 --dry-run   # 생성만, 커밋 없음
python -m generator.generate_daily --date 2026-12-14 --force
pytest -q
python -m http.server 8000                           # 저장소 루트에서 실행, 웹앱 확인: http://localhost:8000/web/
```
