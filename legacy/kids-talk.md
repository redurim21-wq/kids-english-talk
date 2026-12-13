# 💬 아이와 영어로 말해요 (아이영어톡) 개발 가이드 및 전체 코드

> **프로젝트 요약:** NGSL 721 핵심 어휘와 초등 저학년 기초 영어를 활용해, 부모의 영어 표현(3가지 톤)과 아이의 예상 답변(3가지 시나리오) 및 후속 대꾸를 즉시 추천해 주는 부부 공용 모바일 웹앱(PWA)입니다.

---

## 1. 핵심 기획 및 기술 구조

### 1.1 어휘 설계 기준
* **NGSL-Spoken (721단어):** 원어민 일상 구어체에서 출현 빈도가 가장 높은 상위 721개 핵심 단어를 기본 골격으로 사용합니다.
* **초등 저학년 기초 어휘 결합:** 아이와의 대화에 필수적인 구체적 명사와 동사(*toys, snack, brush teeth, wash hands, homework, YouTube* 등)를 포함하고, 어려운 숙어나 추상어는 배제합니다.

### 1.2 기술 스택 및 비용
* **AI 모델:** `gemini-3.8-flash` (`thinkingConfig: { thinkingBudget: 0 }` 적용으로 1~2초 내 빠른 응답)
* **API 비용:** Google AI Studio 무료 등급(Free Tier) 사용으로 **0원**
* **배포 방식:** GitHub Pages 무료 정적 호스팅 + PWA(아이폰 Safari & 갤럭시 Chrome 홈 화면에 추가)
* **음성 기능:** 브라우저 내장 Web Speech API(`speechSynthesis` / `SpeechRecognition`) 활용으로 추가 비용 없이 원어민 발음 듣기 및 한국어 음성 입력 지원

---

## 2. 배포 및 기기 등록 순서 (Step-by-Step)

### 1단계: 무료 Gemini API 키 발급
1. **Google AI Studio** (`aistudio.google.com`) 접속 후 Google 계정으로 로그인합니다.
2. **Get API key** → **Create API key** 버튼을 눌러 `AIzaSy...`로 시작하는 API 키를 발급받습니다.

### 2단계: GitHub 저장소 생성 및 파일 업로드
1. GitHub에서 **New repository**를 생성합니다. (무료 Pages 배포를 위해 **Public** 선택)
2. 저장소 최상단(루트)에 아래 **3번 항목의 `manifest.json`과 `index.html`** 두 파일을 생성(또는 업로드)하고 `Commit changes`를 누릅니다.

### 3단계: GitHub Pages 배포
1. 저장소 상단 **Settings** → 좌측 **Pages** 메뉴로 이동합니다.
2. `Build and deployment` → `Branch`에서 `None`을 **`main`**으로 변경한 뒤 **Save**를 누릅니다.
3. 1~2분 후 생성되는 `https://[깃허브아이디].github.io/[저장소이름]/` 주소로 접속합니다.

### 4단계: 아이폰 & 갤럭시 세팅
1. **아이폰 (남편):**
   * Safari로 웹앱 주소 접속 → 초기 팝업창(`🔑 Gemini API 키 설정`)에 발급받은 API 키 입력 후 저장.
   * Safari 하단 `공유(□↑)` 버튼 → **홈 화면에 추가**.
2. **갤럭시 (아내):**
   * 남편 앱 상단의 **`🔗 배우자 공유`** 버튼을 눌러 복사된 전용 링크를 카카오톡으로 전송.
   * 아내 갤럭시 Chrome에서 링크를 열면 API 키가 자동 저장됨.
   * Chrome 우측 상단 `⋮` 메뉴 → **홈 화면에 추가**(또는 앱 설치).

---

## 3. 소스 코드

### 3.1 `manifest.json`

```json
{
  "name": "아이와 영어로 말해요 (NGSL 721)",
  "short_name": "아이영어톡",
  "description": "NGSL 721 핵심 어휘와 초등 기초 영어로 아이와 대화하는 부부 공용 영어 코치",
  "start_url": "./index.html",
  "display": "standalone",
  "background_color": "#f8fafc",
  "theme_color": "#4f46e5",
  "orientation": "portrait",
  "icons": [
    {
      "src": "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 512 512'%3E%3Crect width='512' height='512' rx='112' fill='%234f46e5'/%3E%3Ctext x='50%25' y='54%25' dominant-baseline='middle' text-anchor='middle' font-size='260'%3E💬%3C/text%3E%3C/svg%3E",
      "sizes": "512x512",
      "type": "image/svg+xml",
      "purpose": "any maskable"
    }
  ]
}
```

### 3.2 `index.html` (최종 완성본)

```html
<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>아이와 영어로 말해요 (NGSL 721)</title>
  <link rel="manifest" href="./manifest.json" />
  <meta name="theme-color" content="#4f46e5" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="default" />
  <meta name="apple-mobile-web-app-title" content="아이영어톡" />
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap');
    body {
      font-family: 'Noto Sans KR', sans-serif;
      background-color: #f8fafc;
      -webkit-tap-highlight-color: transparent;
    }
    .no-scrollbar::-webkit-scrollbar { display: none; }
    .no-scrollbar { -ms-overflow-style: none; scrollbar-width: none; }
  </style>
</head>
<body class="text-slate-800 pb-16">

  <!-- 상단 헤더 -->
  <header class="sticky top-0 z-20 bg-white/90 backdrop-blur border-b border-slate-200 px-4 py-3">
    <div class="max-w-lg mx-auto flex items-center justify-between">
      <div class="flex items-center gap-2">
        <span class="text-2xl">💬</span>
        <div>
          <h1 class="font-bold text-base text-slate-900 leading-tight">아이영어톡</h1>
          <p class="text-[11px] text-indigo-600 font-medium">NGSL 721 · 초등 기초 회화</p>
        </div>
      </div>
      <div class="flex items-center gap-1.5">
        <button onclick="shareApiKey()" class="text-xs bg-indigo-50 text-indigo-700 font-semibold px-2.5 py-1.5 rounded-lg active:scale-95 transition">
          🔗 배우자 공유
        </button>
        <button onclick="toggleModal(true)" class="text-xs bg-slate-100 text-slate-700 font-semibold px-2.5 py-1.5 rounded-lg active:scale-95 transition">
          ⚙️ 키 설정
        </button>
      </div>
    </div>
  </header>

  <!-- 메인 컨테이너 -->
  <main class="max-w-lg mx-auto px-4 pt-4 space-y-4">

    <!-- 입력 카드 -->
    <section class="bg-white rounded-2xl shadow-sm border border-slate-200 p-4 space-y-3">
      <div class="flex items-center justify-between">
        <label for="situationInput" class="text-xs font-bold text-slate-500">아이에게 어떤 말을 하고 싶나요?</label>
        <button id="micBtn" onclick="startVoiceInput()" class="text-xs flex items-center gap-1 text-indigo-600 font-semibold bg-indigo-50 px-2.5 py-1 rounded-full active:scale-95">
          <span>🎙️</span> <span id="micLabel">말로 입력</span>
        </button>
      </div>

      <textarea id="situationInput" rows="2"
        placeholder="예: 유튜브 20분만 보고 영어 숙제 먼저 하자"
        class="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none"></textarea>

      <!-- 퀵 상황 버튼 -->
      <div class="flex gap-1.5 overflow-x-auto no-scrollbar pb-1">
        <button onclick="quickFill('유튜브 20분만 보고 영어 숙제 먼저 하자')" class="shrink-0 text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-full">📺 유튜브 약속</button>
        <button onclick="quickFill('장난감 정리하고 손 씻고 밥 먹자')" class="shrink-0 text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-full">🍽️ 식사·정리</button>
        <button onclick="quickFill('이제 양치하고 잘 시간이야. 책 한 권만 읽을까?')" class="shrink-0 text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-full">🌙 양치·취침</button>
        <button onclick="quickFill('오늘 학교에서 뭐가 제일 재미있었어?')" class="shrink-0 text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-full">🎒 하교 후 대화</button>
      </div>

      <button id="generateBtn" onclick="generateExpressions()"
        class="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-3 rounded-xl shadow-sm active:scale-[0.99] transition flex items-center justify-center gap-2 text-sm">
        <span>✨ 영어 표현 & 아이 답변 추천받기</span>
      </button>
    </section>

    <!-- 로딩 표시 -->
    <div id="loadingBox" class="hidden py-10 text-center space-y-2">
      <div class="inline-block w-7 h-7 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin"></div>
      <p class="text-xs text-slate-500 font-medium">아이 눈높이에 맞는 쉬운 영어를 고르고 있어요...</p>
    </div>

    <!-- 에러 메시지 -->
    <div id="errorBox" class="hidden bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-xl p-3.5 leading-relaxed"></div>

    <!-- 결과 영역 -->
    <div id="resultArea" class="hidden space-y-5">

      <!-- 상황 요약 -->
      <div class="bg-indigo-50/70 border border-indigo-100 rounded-xl px-3.5 py-2.5 text-xs text-indigo-900 font-medium">
        📌 <span id="situationSummary"></span>
      </div>

      <!-- 1. 부모 표현 3가지 -->
      <section class="space-y-2.5">
        <h2 class="text-sm font-bold text-slate-800 flex items-center gap-1.5">
          <span>🗣️</span> 이렇게 말해 보세요 (3가지 톤)
        </h2>
        <div id="parentCards" class="space-y-2.5"></div>
      </section>

      <!-- 2. 핵심 단어 (NGSL 721 표시) -->
      <section class="bg-white rounded-2xl border border-slate-200 p-4 space-y-2.5">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-bold text-slate-800">📚 핵심 어휘</h2>
          <span class="text-[11px] text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full font-semibold">NGSL 721 포함 표시</span>
        </div>
        <div id="wordChips" class="flex flex-wrap gap-2"></div>
      </section>

      <!-- 3. 아이의 예상 답변 3가지 -->
      <section class="space-y-2.5">
        <h2 class="text-sm font-bold text-slate-800 flex items-center gap-1.5">
          <span>🧒</span> 아이는 이렇게 대답할 수 있어요
        </h2>
        <div id="childCards" class="space-y-3"></div>
      </section>

    </div>
  </main>

  <!-- API 키 설정 모달 -->
  <div id="apiModal" class="fixed inset-0 z-50 hidden bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4">
    <div class="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-xl">
      <div class="flex items-center justify-between">
        <h3 class="font-bold text-base text-slate-900">🔑 Gemini API 키 설정</h3>
        <button onclick="toggleModal(false)" class="text-slate-400 hover:text-slate-600 text-lg">✕</button>
      </div>
      <p class="text-xs text-slate-600 leading-relaxed">
        Google AI Studio에서 발급받은 무료 API 키를 입력해 주세요. 키는 현재 스마트폰 브라우저에만 안전하게 저장됩니다.
      </p>
      <input id="apiKeyInput" type="password" placeholder="AIzaSy..."
        class="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
      <div class="flex gap-2">
        <button onclick="saveApiKey()" class="flex-1 bg-indigo-600 text-white font-bold py-2.5 rounded-xl text-sm">저장하기</button>
        <button onclick="toggleModal(false)" class="px-4 bg-slate-100 text-slate-700 font-semibold py-2.5 rounded-xl text-sm">닫기</button>
      </div>
    </div>
  </div>

  <!-- 토스트 알림 -->
  <div id="toast" class="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 hidden bg-slate-900 text-white text-xs font-medium px-4 py-2.5 rounded-full shadow-lg"></div>

  <script>
    const STORAGE_KEY = 'kids_english_gemini_api_key';
    let cachedEnglishVoice = null;

    const SYSTEM_INSTRUCTION = `You are a bilingual parenting coach helping Korean parents speak easy English with their 7-to-8-year-old child.
Use primarily NGSL-Spoken top 721 words and basic elementary concrete nouns/verbs (4 to 9 words per sentence). Avoid idioms or hard words.
Output concise JSON only:
1. parent_expressions (3 tones: "다정한 톤", "짧고 명확한 톤", "재미있는 톤") with short Korean pronunciation tip.
2. key_words (3-4 words) with Korean meaning and is_ngsl_721 boolean.
3. child_responses (3 types: "긍정적 반응", "망설임·협상", "엉뚱·호기심") with child's easy English reply and parent's 1-sentence follow-up.`;

    const RESPONSE_SCHEMA = {
      type: "OBJECT",
      properties: {
        situation_summary: { type: "STRING" },
        parent_expressions: {
          type: "ARRAY",
          items: {
            type: "OBJECT",
            properties: {
              tone: { type: "STRING" },
              english: { type: "STRING" },
              korean: { type: "STRING" },
              pronunciation_tip: { type: "STRING" }
            },
            required: ["tone", "english", "korean", "pronunciation_tip"]
          }
        },
        key_words: {
          type: "ARRAY",
          items: {
            type: "OBJECT",
            properties: {
              word: { type: "STRING" },
              meaning: { type: "STRING" },
              is_ngsl_721: { type: "BOOLEAN" }
            },
            required: ["word", "meaning", "is_ngsl_721"]
          }
        },
        child_responses: {
          type: "ARRAY",
          items: {
            type: "OBJECT",
            properties: {
              type: { type: "STRING" },
              child_english: { type: "STRING" },
              child_korean: { type: "STRING" },
              parent_reply_en: { type: "STRING" },
              parent_reply_ko: { type: "STRING" }
            },
            required: ["type", "child_english", "child_korean", "parent_reply_en", "parent_reply_ko"]
          }
        }
      },
      required: ["situation_summary", "parent_expressions", "key_words", "child_responses"]
    };

    // 영어 음성 미리 로드
    function loadEnglishVoice() {
      if (!('speechSynthesis' in window)) return;
      const voices = window.speechSynthesis.getVoices();
      if (voices.length > 0) {
        cachedEnglishVoice =
          voices.find(v => v.lang === 'en-US' && (v.name.includes('Samantha') || v.name.includes('Google') || v.name.includes('Natural'))) ||
          voices.find(v => v.lang.startsWith('en-US')) ||
          voices.find(v => v.lang.startsWith('en'));
      }
    }

    if ('speechSynthesis' in window) {
      loadEnglishVoice();
      window.speechSynthesis.onvoiceschanged = loadEnglishVoice;
    }

    // 모든 스피커 버튼 통합 이벤트 (작은따옴표 오류 완벽 방지)
    document.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-speak]');
      if (!btn) return;
      const text = btn.getAttribute('data-speak');
      const rate = parseFloat(btn.getAttribute('data-rate') || '1.0');
      speakText(text, rate, btn);
    });

    function speakText(text, rate = 1.0, btnEl = null) {
      if (!('speechSynthesis' in window)) {
        showToast('이 브라우저에서는 음성 듣기를 지원하지 않습니다.');
        return;
      }

      if (!cachedEnglishVoice) loadEnglishVoice();
      window.speechSynthesis.cancel();

      if (btnEl) {
        btnEl.classList.add('ring-2', 'ring-indigo-400', 'bg-indigo-50');
        setTimeout(() => btnEl.classList.remove('ring-2', 'ring-indigo-400', 'bg-indigo-50'), 1200);
      }

      // 모바일 Safari/Chrome에서 cancel 직후 speak 호출 시 씹히는 현상 방지
      setTimeout(() => {
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = 'en-US';
        if (cachedEnglishVoice) utterance.voice = cachedEnglishVoice;
        utterance.rate = rate;
        utterance.volume = 1.0;
        window.speechSynthesis.speak(utterance);
      }, 40);
    }

    // 초기 실행: URL 해시(#key=...)로 공유받은 키 자동 등록
    window.addEventListener('DOMContentLoaded', () => {
      const hash = window.location.hash;
      if (hash && hash.startsWith('#key=')) {
        const sharedKey = decodeURIComponent(hash.replace('#key=', '')).trim();
        if (sharedKey) {
          localStorage.setItem(STORAGE_KEY, sharedKey);
          history.replaceState(null, '', window.location.pathname + window.location.search);
          showToast('배우자가 공유한 API 키가 자동 등록되었습니다!');
        }
      }

      const savedKey = localStorage.getItem(STORAGE_KEY);
      if (!savedKey) {
        toggleModal(true);
      } else {
        document.getElementById('apiKeyInput').value = savedKey;
      }
    });

    function toggleModal(show) {
      const modal = document.getElementById('apiModal');
      if (show) {
        document.getElementById('apiKeyInput').value = localStorage.getItem(STORAGE_KEY) || '';
        modal.classList.remove('hidden');
      } else {
        modal.classList.add('hidden');
      }
    }

    function saveApiKey() {
      const val = document.getElementById('apiKeyInput').value.trim();
      if (!val) {
        showToast('API 키를 입력해 주세요.');
        return;
      }
      localStorage.setItem(STORAGE_KEY, val);
      toggleModal(false);
      showToast('API 키가 저장되었습니다.');
    }

    async function shareApiKey() {
      const savedKey = localStorage.getItem(STORAGE_KEY);
      if (!savedKey) {
        showToast('먼저 [키 설정]에서 API 키를 저장해 주세요.');
        toggleModal(true);
        return;
      }
      const shareUrl = `${window.location.origin}${window.location.pathname}#key=${encodeURIComponent(savedKey)}`;
      try {
        await navigator.clipboard.writeText(shareUrl);
        showToast('전용 공유 링크가 복사되었습니다! 카톡으로 보내주세요.');
      } catch {
        prompt('아래 링크를 복사해서 배우자에게 보내주세요:', shareUrl);
      }
    }

    function quickFill(text) {
      document.getElementById('situationInput').value = text;
      generateExpressions();
    }

    function startVoiceInput() {
      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRecognition) {
        showToast('이 브라우저에서는 음성 인식을 지원하지 않습니다.');
        return;
      }
      const recognition = new SpeechRecognition();
      recognition.lang = 'ko-KR';
      recognition.interimResults = false;

      const micLabel = document.getElementById('micLabel');
      micLabel.textContent = '듣는 중...';

      recognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        document.getElementById('situationInput').value = transcript;
        micLabel.textContent = '말로 입력';
        generateExpressions();
      };

      recognition.onerror = () => {
        micLabel.textContent = '말로 입력';
        showToast('음성을 인식하지 못했습니다. 다시 시도해 주세요.');
      };

      recognition.onend = () => {
        micLabel.textContent = '말로 입력';
      };

      recognition.start();
    }

    async function generateExpressions() {
      const apiKey = localStorage.getItem(STORAGE_KEY);
      if (!apiKey) {
        toggleModal(true);
        showToast('먼저 Gemini API 키를 설정해 주세요.');
        return;
      }

      const userText = document.getElementById('situationInput').value.trim();
      if (!userText) {
        showToast('아이에게 하고 싶은 말을 입력해 주세요.');
        return;
      }

      const btn = document.getElementById('generateBtn');
      const loadingBox = document.getElementById('loadingBox');
      const errorBox = document.getElementById('errorBox');
      const resultArea = document.getElementById('resultArea');

      btn.disabled = true;
      btn.classList.add('opacity-60');
      loadingBox.classList.remove('hidden');
      errorBox.classList.add('hidden');
      resultArea.classList.add('hidden');

      try {
        const url = `https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=${encodeURIComponent(apiKey)}`;
        const response = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            systemInstruction: {
              parts: [{ text: SYSTEM_INSTRUCTION }]
            },
            contents: [
              { role: "user", parts: [{ text: userText }] }
            ],
            generationConfig: {
              temperature: 0.6,
              thinkingConfig: { thinkingBudget: 0 },
              responseMimeType: "application/json",
              responseSchema: RESPONSE_SCHEMA
            }
          })
        });

        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.error?.message || 'API 호출 중 오류가 발생했습니다.');
        }

        const rawJsonText = data.candidates?.[0]?.content?.parts?.[0]?.text;
        if (!rawJsonText) throw new Error('응답 데이터를 해석할 수 없습니다.');

        const parsed = JSON.parse(rawJsonText);
        renderResult(parsed);
      } catch (err) {
        errorBox.textContent = `오류: ${err.message}`;
        errorBox.classList.remove('hidden');
      } finally {
        btn.disabled = false;
        btn.classList.remove('opacity-60');
        loadingBox.classList.add('hidden');
      }
    }

    function escapeHtml(str) {
      return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function renderResult(data) {
      document.getElementById('situationSummary').textContent = data.situation_summary;

      // 1. 부모 표현 카드
      const parentCards = document.getElementById('parentCards');
      parentCards.innerHTML = data.parent_expressions.map(item => `
        <div class="bg-white rounded-2xl border border-slate-200 p-4 shadow-2xs space-y-2">
          <div class="flex items-center justify-between">
            <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700">${escapeHtml(item.tone)}</span>
            <div class="flex gap-1.5">
              <button type="button" data-speak="${escapeHtml(item.english)}" data-rate="1.0" class="text-xs bg-slate-100 active:bg-indigo-100 text-slate-700 px-2.5 py-1 rounded-lg font-medium transition">🔊 1.0x</button>
              <button type="button" data-speak="${escapeHtml(item.english)}" data-rate="0.8" class="text-xs bg-slate-100 active:bg-indigo-100 text-slate-700 px-2.5 py-1 rounded-lg font-medium transition">🐢 0.8x</button>
            </div>
          </div>
          <p class="text-base font-bold text-slate-900 leading-snug">${escapeHtml(item.english)}</p>
          <p class="text-xs text-slate-600">${escapeHtml(item.korean)}</p>
          <p class="text-[11px] text-amber-700 bg-amber-50/80 rounded-lg px-2.5 py-1.5">💡 ${escapeHtml(item.pronunciation_tip)}</p>
        </div>
      `).join('');

      // 2. 핵심 단어 칩
      const wordChips = document.getElementById('wordChips');
      wordChips.innerHTML = data.key_words.map(w => `
        <button type="button" data-speak="${escapeHtml(w.word)}" data-rate="0.9" class="flex items-center gap-1.5 bg-slate-50 active:bg-indigo-50 border border-slate-200 rounded-xl px-3 py-1.5 transition">
          <span class="text-xs font-bold text-slate-900">🔊 ${escapeHtml(w.word)}</span>
          <span class="text-xs text-slate-600">${escapeHtml(w.meaning)}</span>
          ${w.is_ngsl_721 ? '<span class="text-[10px] font-bold bg-emerald-100 text-emerald-800 px-1.5 py-0.5 rounded">721</span>' : ''}
        </button>
      `).join('');

      // 3. 아이 예상 답변 카드
      const childCards = document.getElementById('childCards');
      childCards.innerHTML = data.child_responses.map(c => `
        <div class="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
          <div class="space-y-1.5">
            <div class="flex items-center justify-between">
              <span class="text-[11px] font-bold text-sky-700 bg-sky-50 px-2.5 py-0.5 rounded-full">${escapeHtml(c.type)}</span>
              <button type="button" data-speak="${escapeHtml(c.child_english)}" data-rate="0.95" class="text-xs bg-slate-100 active:bg-indigo-100 text-slate-700 px-2.5 py-1 rounded-lg font-medium transition">🔊 아이 발음</button>
            </div>
            <p class="text-sm font-bold text-slate-900">"${escapeHtml(c.child_english)}"</p>
            <p class="text-xs text-slate-500">${escapeHtml(c.child_korean)}</p>
          </div>

          <div class="bg-slate-50 rounded-xl p-3 border border-slate-100 space-y-1">
            <div class="flex items-center justify-between">
              <span class="text-[11px] font-bold text-indigo-600">↳ 부모 후속 반응</span>
              <button type="button" data-speak="${escapeHtml(c.parent_reply_en)}" data-rate="0.95" class="text-[11px] text-indigo-700 font-semibold px-2 py-0.5 rounded">🔊 듣기</button>
            </div>
            <p class="text-xs font-bold text-slate-800">${escapeHtml(c.parent_reply_en)}</p>
            <p class="text-[11px] text-slate-500">${escapeHtml(c.parent_reply_ko)}</p>
          </div>
        </div>
      `).join('');

      document.getElementById('resultArea').classList.remove('hidden');
    }

    function showToast(msg) {
      const toast = document.getElementById('toast');
      toast.textContent = msg;
      toast.classList.remove('hidden');
      clearTimeout(window._toastTimer);
      window._toastTimer = setTimeout(() => {
        toast.classList.add('hidden');
      }, 2800);
    }
  </script>
</body>
</html>
```

---

## 4. 트러블슈팅 메모

* **GitHub Pages에 `main` 브랜치가 안 보일 때:** 저장소에 파일이 하나도 없으면 `main`이 생성되지 않습니다. `index.html`과 `manifest.json`을 먼저 업로드(Commit)하면 `main` 브랜치가 나타납니다.
* **아이폰에서 소리가 안 날 때:** 아이폰 왼쪽 측면의 **무음 모드 스위치**가 켜져 있으면 웹 브라우저 TTS 소리가 차단됩니다. 무음 모드를 해제한 뒤 스피커 버튼을 눌러 주세요.