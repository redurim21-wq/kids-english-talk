// 아이영어톡 탭. 기존 앱의 화면을 옮기고, Gemini 대신 Supabase 함수(TALK_ENDPOINT)를 부른다.
(() => {
  const { $, esc, store, toast, stop, playButton } = App;
  const input = $('situationInput');
  const CACHE_KEY = 'talk_result_cache_v3';
  const CACHE_LIMIT = 40;
  const TIMEOUT_MS = 70000; // 함수 쪽 제한(Gemini 40초 + 음성)보다 길게

  // 탭이나 문장을 바꾸고 싶으면 이 목록만 고치면 됩니다.
  const SCENES = [
    { tab: '🌅 아침 준비', items: [
      '일어날 시간이야. 5분만 더 자고 일어나자',
      '옷 입고 양말도 신자. 오늘은 뭐 입을래?',
      '아침 먹고 가방 다 챙겼는지 확인하자',
      '늦겠다! 신발 신고 빨리 나가자'
    ]},
    { tab: '🍚 식사', items: [
      '손 씻고 와. 밥 먹을 시간이야',
      '채소도 딱 한 입만 먹어 볼까?',
      '밥 먹을 때는 TV 끄고 먹자',
      '다 먹은 그릇은 싱크대에 갖다 놓자'
    ]},
    { tab: '📚 공부·숙제', items: [
      '오늘 숙제 뭐 있는지 같이 볼까?',
      '10분만 집중해서 하고 쉬자',
      '모르는 문제 있으면 엄마한테 물어봐',
      '숙제 다 했네! 정말 잘했어'
    ]},
    { tab: '📺 놀이·미디어', items: [
      '유튜브는 20분만 보고 끄기로 약속하자',
      '타이머 울리면 게임 그만하는 거야',
      '밖에 나가서 자전거 탈래?',
      '같이 보드게임 할 사람?'
    ]},
    { tab: '🧸 정리정돈', items: [
      '놀고 난 장난감은 제자리에 넣자',
      '누가 더 빨리 치우나 시합하자',
      '벗은 옷은 빨래 바구니에 넣어 줘',
      '책상 정리하고 내일 준비물 챙기자'
    ]},
    { tab: '🛁 씻기·잠자리', items: [
      '목욕할 시간이야. 장난감은 하나만 가져가자',
      '이 닦고 잠옷 갈아입자',
      '책 한 권만 읽고 불 끄자',
      '잘 자. 사랑해. 내일 또 재미있게 놀자'
    ]},
    { tab: '🛒 외출', items: [
      '마트에서 과자는 하나만 고르는 거야',
      '차 타면 안전벨트부터 매자',
      '길 건널 때는 손 꼭 잡자',
      '놀이터에서 10분만 더 놀고 집에 가자'
    ]},
    { tab: '💛 마음·대화', items: [
      '오늘 학교에서 뭐가 제일 재미있었어?',
      '속상했구나. 무슨 일 있었는지 말해 줄래?',
      '동생한테 먼저 미안하다고 말해 볼까?',
      '끝까지 해낸 거 정말 자랑스러워'
    ]}
  ];

  const LEVELS = {
    1: { name: 'Level 1 · 첫걸음', hint: '부모 3~7단어, 아이 1~4단어. 영어를 막 시작한 아이용' },
    2: { name: 'Level 2 · 한 단계 위', hint: '부모 5~10단어, 아이 3~7단어. 이유·시간·간단한 과거도 사용' }
  };

  let sceneIndex = Math.min(parseInt(store.get('scene_tab') || '0', 10) || 0, SCENES.length - 1);
  let controller = null; // 진행 중인 요청
  let timerId = null;
  let startedAt = 0;
  let recognition = null;
  let listening = false;

  // ───────── 기기 id (로그인 아님, 사용량 제한용) ─────────
  let deviceId = store.get('device_id');
  if (!deviceId) {
    deviceId = newId();
    store.set('device_id', deviceId);
  }
  function newId() {
    if (crypto.randomUUID) return crypto.randomUUID(); // https와 localhost에서만 있다
    const hex = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');
    return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, '$1-$2-$3-$4-$5');
  }

  // ───────── 결과 저장 (같은 상황은 바로 표시) ─────────
  function readCache() { try { return JSON.parse(store.get(CACHE_KEY) || '{}'); } catch (e) { return {}; } }
  function writeCache(key, data) {
    const cache = readCache();
    cache[key] = { data, t: Date.now() };
    Object.keys(cache).sort((a, b) => cache[b].t - cache[a].t).slice(CACHE_LIMIT).forEach((k) => delete cache[k]);
    store.set(CACHE_KEY, JSON.stringify(cache));
  }

  // ───────── 상황과 수준 고르기 ─────────
  function renderScenes() {
    $('sceneTabs').innerHTML = SCENES.map((s, i) => `
      <button type="button" data-scene="${i}" aria-pressed="${i === sceneIndex}" class="shrink-0 text-xs font-semibold px-3 py-1.5 rounded-full border ${i === sceneIndex
        ? 'bg-indigo-600 text-white border-indigo-600' : 'bg-white text-slate-600 border-slate-200 active:bg-slate-100'}">${esc(s.tab)}</button>`).join('');
    $('sceneList').innerHTML = SCENES[sceneIndex].items.map((text, i) => `
      <button type="button" data-scene-item="${i}" class="w-full text-left text-sm text-slate-700 bg-slate-50 active:bg-indigo-50 border border-slate-200 rounded-xl px-3.5 py-2.5 flex items-center justify-between gap-2">
        <span>${esc(text)}</span><span class="text-indigo-500 shrink-0" aria-hidden="true">✨</span></button>`).join('');
  }
  $('sceneTabs').addEventListener('click', (event) => {
    const button = event.target.closest('[data-scene]');
    if (!button) return;
    sceneIndex = Number(button.dataset.scene);
    store.set('scene_tab', String(sceneIndex));
    renderScenes();
  });
  $('sceneList').addEventListener('click', (event) => {
    const button = event.target.closest('[data-scene-item]');
    if (!button) return;
    input.value = SCENES[sceneIndex].items[Number(button.dataset.sceneItem)];
    generate();
  });

  const getLevel = () => (store.get('talk_level') === '2' ? 2 : 1);
  function renderLevel() {
    const level = getLevel();
    $('levelSeg').innerHTML = [1, 2].map((n) => {
      const [name, label] = LEVELS[n].name.split(' · ');
      return `<button type="button" data-level="${n}" aria-pressed="${n === level}" class="text-xs font-semibold py-2 rounded-lg ${n === level ? 'bg-white text-indigo-700 shadow-sm' : 'text-slate-500'}">${name} <span class="font-normal">· ${label}</span></button>`;
    }).join('');
    $('levelHint').textContent = LEVELS[level].hint;
  }
  $('levelSeg').addEventListener('click', (event) => {
    const button = event.target.closest('[data-level]');
    const level = Number(button?.dataset.level);
    if (!level || level === getLevel()) return;
    store.set('talk_level', String(level));
    renderLevel();
    // 결과를 보던 중이면 같은 상황을 새 수준으로 바로 다시 보여 준다.
    if (!$('resultArea').classList.contains('hidden') && input.value.trim()) generate();
    else toast(`${LEVELS[level].name}(으)로 바꿨어요`);
  });

  // ───────── 음성 입력 (한국어) ─────────
  $('micBtn').addEventListener('click', () => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) { toast('이 브라우저는 음성 입력을 지원하지 않아요. 키보드의 🎤를 이용해 주세요.'); return; }
    if (listening) { recognition.stop(); return; }
    stop();
    recognition = new Recognition();
    recognition.lang = 'ko-KR';
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      input.value = [...event.results].map((r) => r[0].transcript).join('').slice(0, input.maxLength);
    };
    recognition.onerror = (event) => {
      if (event.error === 'not-allowed') toast('마이크 권한을 허용해 주세요.');
      else if (!['no-speech', 'aborted'].includes(event.error)) toast('음성 인식 오류: ' + event.error);
    };
    recognition.onend = () => { listening = false; $('micLabel').textContent = '말로 입력'; };
    try {
      recognition.start();
      listening = true;
      $('micLabel').textContent = '듣는 중… (탭하면 끝)';
    } catch (e) {
      toast('음성 입력을 시작할 수 없어요.');
    }
  });

  // ───────── 요청 ─────────
  /** 화면에 그대로 보여 줄 문구를 가진 오류 */
  class TalkError extends Error {}

  async function requestTalk(text, level, signal) {
    if (!APP_CONFIG.TALK_ENDPOINT) throw new TalkError('아이영어톡 서버가 아직 연결되지 않았어요.');
    let response;
    try {
      response = await fetch(APP_CONFIG.TALK_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, level, device_id: deviceId }),
        signal
      });
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      if (error.name === 'TimeoutError') throw new TalkError('응답이 너무 늦어요. 잠시 뒤 다시 눌러 주세요.');
      throw new TalkError('인터넷 연결을 확인해 주세요. 연결되면 다시 눌러 주세요.');
    }
    let body = null;
    try { body = await response.json(); } catch (error) { if (error.name === 'AbortError') throw error; }
    if (!response.ok) throw new TalkError(body?.message || `서버 오류가 났어요(${response.status}). 잠시 뒤 다시 눌러 주세요.`);
    if (!body?.result?.parent_expressions?.length) throw new TalkError('답변을 해석하지 못했어요. 한 번 더 눌러 주세요.');
    return body;
  }

  async function generate() {
    const text = input.value.trim();
    if (!text) { toast('상황을 먼저 입력해 주세요.'); input.focus(); return; }
    const level = getLevel();
    const cacheKey = `L${level}|${text}`;
    cancel();
    stop();
    showError('');

    const saved = readCache()[cacheKey]?.data;
    if (saved) {
      render(saved, `⚡ ${LEVELS[level].name} · 전에 만든 결과를 바로 불러왔어요`);
      return;
    }

    const mine = controller = new AbortController();
    $('resultArea').classList.add('hidden');
    setBusy(true);
    const timeout = setTimeout(() => mine.abort(new DOMException('', 'TimeoutError')), TIMEOUT_MS);
    try {
      const body = await requestTalk(text, level, mine.signal);
      if (controller !== mine) return;
      const data = { result: body.result, audio: body.audio || {} };
      writeCache(cacheKey, data);
      if (Number.isInteger(body.remaining)) $('talkLeft').textContent = ` · 오늘 남은 횟수 ${body.remaining}회`;
      render(data, `✅ ${LEVELS[level].name} · ${elapsed()}초 만에 완료`);
    } catch (error) {
      if (controller === mine && error.name !== 'AbortError') {
        showError(error instanceof TalkError ? error.message : '잠시 문제가 생겼어요. 다시 눌러 주세요.');
      }
    } finally {
      clearTimeout(timeout);
      if (controller === mine) { controller = null; setBusy(false); }
    }
  }
  $('generateBtn').addEventListener('click', generate);

  function cancel() {
    const running = controller;
    controller = null;
    running?.abort();
    setBusy(false);
  }
  $('stopBtn').addEventListener('click', () => { cancel(); toast('중지했어요. 다시 누르면 새로 요청해요.'); });

  $('talkReset').addEventListener('click', () => {
    cancel();
    stop();
    if (listening) recognition.stop();
    input.value = '';
    $('resultArea').classList.add('hidden');
    showError('');
    window.scrollTo({ top: 0, behavior: 'smooth' });
    toast('처음 상태로 돌아왔어요');
  });
  $('clearTalk').addEventListener('click', () => { store.del(CACHE_KEY); toast('저장된 추천 결과를 지웠어요.'); });

  // ───────── 화면 ─────────
  function elapsed() { return ((Date.now() - startedAt) / 1000).toFixed(1); }
  function setBusy(busy) {
    $('generateBtn').disabled = busy;
    $('loadingBox').classList.toggle('hidden', !busy);
    clearInterval(timerId);
    if (!busy) return;
    startedAt = Date.now();
    timerId = setInterval(() => { $('loadingTimer').textContent = `${elapsed()}초`; }, 100);
  }
  function showError(message) {
    $('errorBox').textContent = message;
    $('errorBox').classList.toggle('hidden', !message);
  }

  function render({ result, audio }, status) {
    const button = (text, label, rate, cls) => playButton({ src: audio[text], text, rate, label, cls });
    $('statusLine').textContent = status;
    $('situationSummary').textContent = result.situation_summary;

    $('parentCards').innerHTML = result.parent_expressions.map((p) => `
      <div class="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-2">
        <div class="flex items-center justify-between gap-2">
          <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700">${esc(p.tone)}</span>
          <div class="flex gap-1.5">${button(p.english, '🔊 1.0x', 1)}${button(p.english, '🐢 0.8x', 0.8)}</div>
        </div>
        <p class="text-base font-bold text-slate-900 leading-snug">${esc(p.english)}</p>
        <p class="text-xs text-slate-600">${esc(p.korean)}</p>
        ${p.pronunciation_tip ? `<p class="text-[11px] text-amber-800 bg-amber-50 rounded-lg px-2.5 py-1.5">💡 ${esc(p.pronunciation_tip)}</p>` : ''}
      </div>`).join('');

    $('wordChips').innerHTML = result.key_words.map((w) => `
      <button type="button" data-play data-src="${esc(audio[w.word] || '')}" data-text="${esc(w.word)}" data-rate="0.9"
        class="flex items-center gap-1.5 bg-slate-50 active:bg-indigo-50 border border-slate-200 rounded-xl px-3 py-1.5">
        <span class="text-xs font-bold text-slate-900">🔉 ${esc(w.word)}</span>
        <span class="text-xs text-slate-600">${esc(w.meaning)}</span>
        ${w.is_ngsl_721 ? '<span class="text-[10px] font-bold bg-emerald-100 text-emerald-800 px-1.5 py-0.5 rounded">721</span>' : ''}
      </button>`).join('');

    $('childCards').innerHTML = result.child_responses.map((c) => `
      <div class="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
        <div class="space-y-1.5">
          <div class="flex items-center justify-between">
            <span class="text-[11px] font-bold text-sky-700 bg-sky-50 px-2.5 py-0.5 rounded-full">${esc(c.type)}</span>
            ${button(c.child_english, '🔊 듣기', 0.95)}
          </div>
          <p class="text-sm font-bold text-slate-900">"${esc(c.child_english)}"</p>
          <p class="text-xs text-slate-500">${esc(c.child_korean)}</p>
        </div>
        ${c.parent_reply_en ? `
        <div class="bg-slate-50 rounded-xl p-3 border border-slate-100 space-y-1">
          <div class="flex items-center justify-between">
            <span class="text-[11px] font-bold text-indigo-600">↳ 부모 후속 반응</span>
            ${button(c.parent_reply_en, '🔊 듣기', 0.95, 'text-[11px] text-indigo-700 font-semibold px-2 py-1')}
          </div>
          <p class="text-xs font-bold text-slate-800">${esc(c.parent_reply_en)}</p>
          <p class="text-[11px] text-slate-500">${esc(c.parent_reply_ko)}</p>
        </div>` : ''}
      </div>`).join('');

    $('resultArea').classList.remove('hidden');
    $('resultArea').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  renderScenes();
  renderLevel();
})();
