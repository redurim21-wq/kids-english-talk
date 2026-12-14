// 공통: 저장, 음성 재생, 탭, 설정, 공유. quiz.js와 talk.js가 window.App을 쓴다.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  // ───────── 저장 (막혀 있어도 이번 방문 동안은 메모리로 동작) ─────────
  const store = {
    get(key) { try { return localStorage.getItem(key); } catch (e) { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* 저장 공간 없음 */ } },
    del(key) { try { localStorage.removeItem(key); } catch (e) { /* 무시 */ } }
  };

  const STATE_KEY = 'ed_state_v1';
  // answers: { 문항 id: { pick, at } }, flagged: { 문항 id: true }
  const state = { answers: {}, flagged: {}, rate: 1, auto: true, big: false };
  try { Object.assign(state, JSON.parse(store.get(STATE_KEY) || '{}')); } catch (e) { /* 깨진 기록은 버린다 */ }
  const save = () => store.set(STATE_KEY, JSON.stringify(state));

  // 예전 아이영어톡이 이 주소의 저장소에 남긴 Gemini 키를 지우고, 옛 공유 링크(#k=키)의 흔적도 없앤다.
  ['gemini_api_key', 'gemini_model', 'ngsl_result_cache_v2'].forEach(store.del);
  if (/(^#|[#&?])(k|key|apikey)=/.test(location.hash + location.search)) {
    history.replaceState(null, '', location.pathname);
  }

  function toast(message) {
    const el = $('toast');
    el.textContent = message;
    el.classList.remove('hidden');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => el.classList.add('hidden'), 2800);
  }

  function confirmDelete(message) {
    const dialog = $('dialog');
    $('dialogText').textContent = message;
    dialog.returnValue = '';
    dialog.showModal();
    return new Promise((resolve) => {
      dialog.addEventListener('close', () => resolve(dialog.returnValue === 'ok'), { once: true });
    });
  }

  // ───────── 음성: <audio> 하나를 돌려 쓰고, MP3가 없을 때만 브라우저 음성 ─────────
  const audio = $('player');
  const blobs = new Map(); // 미리 받아 둔 MP3: 주소 → blob URL
  const canSpeak = 'speechSynthesis' in window;
  let voice = null;
  let queue = [];
  let current = null; // { key, rate }

  function pickVoice() {
    const english = speechSynthesis.getVoices().filter((v) => /^en/i.test(v.lang));
    const good = (v) => /Natural|Online|Neural|Google|Samantha/i.test(v.name);
    voice = english.find((v) => good(v) && /US/i.test(v.lang)) || english.find(good)
      || english.find((v) => /US/i.test(v.lang)) || english[0] || null;
    document.body.classList.toggle('no-voice', !voice);
  }
  if (canSpeak) {
    speechSynthesis.addEventListener?.('voiceschanged', pickVoice);
    pickVoice();
  } else {
    document.body.classList.add('no-voice');
  }

  function stop() {
    queue = [];
    current = null;
    audio.pause();
    if (canSpeak) speechSynthesis.cancel();
  }

  function speak(text, rate) {
    if (!canSpeak || !voice) return next();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = voice.lang;
    u.voice = voice;
    u.rate = rate;
    const mine = current;
    u.onend = () => { if (current === mine) next(); };
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  }

  function next() {
    const clip = queue.shift();
    if (!clip) { current = null; return; }
    const mine = current;
    if (!clip.src) { speak(clip.text, mine.rate); return; }
    let failed = false;
    const fallback = () => {
      if (failed || current !== mine) return;
      failed = true;
      speak(clip.text, mine.rate);
    };
    audio.onended = () => { if (current === mine) next(); };
    audio.onerror = fallback;
    audio.src = blobs.get(clip.src) || clip.src;
    audio.preservesPitch = audio.webkitPreservesPitch = true;
    audio.defaultPlaybackRate = audio.playbackRate = mine.rate; // src를 바꾸면 기본값으로 돌아가므로 둘 다
    audio.play().catch((error) => {
      // AbortError는 다른 음성으로 바꿨을 때, NotAllowedError는 브라우저가 자동 재생을 막았을 때다.
      if (!['AbortError', 'NotAllowedError'].includes(error.name)) fallback();
    });
  }

  /** 반드시 터치 핸들러 안에서 부른다(iOS). clips: [{ src, text }] */
  function play(clips, rate) {
    const list = clips.filter((c) => c && (c.src || c.text));
    const key = list.map((c) => c.src || c.text).join('|') + '@' + (rate || state.rate);
    const same = current && current.key === key;
    stop();
    if (same || !list.length) return; // 같은 버튼을 다시 누르면 멈춘다
    queue = list;
    current = { key, rate: rate || state.rate };
    next();
  }

  const mediaUrl = (path) => (path ? APP_CONFIG.MEDIA_URL + path : '');

  /** 재생 버튼 HTML. src가 없으면 브라우저 음성이 있어야만 보인다. */
  function playButton({ src, text, rate, label, cls }) {
    const style = cls || 'shrink-0 text-xs bg-slate-100 active:bg-indigo-100 text-slate-700 px-2.5 py-1.5 rounded-lg font-medium';
    return `<button type="button" data-play data-src="${esc(src || '')}" data-text="${esc(text)}" data-rate="${rate || ''}"
      class="${style} ${src ? '' : 'needs-voice'}">${label}</button>`;
  }
  document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-play]');
    if (button) play([{ src: button.dataset.src, text: button.dataset.text }], parseFloat(button.dataset.rate) || 0);
  });

  /** 오늘 문제의 MP3를 뒤에서 차례로 받아 첫 재생 지연을 없앤다. */
  async function preload(urls) {
    for (const url of urls.filter(Boolean)) {
      if (blobs.has(url)) continue;
      try {
        const response = await fetch(url);
        if (response.ok) blobs.set(url, URL.createObjectURL(await response.blob()));
      } catch (e) { return; } // 오프라인이면 그만둔다
    }
  }

  // ───────── 탭 ─────────
  const TABS = [['quiz', '오늘', '📝'], ['reading', '독해', '📖'], ['review', '복습', '🔁'], ['talk', '아이영어톡', '💬'], ['settings', '설정', '⚙️']];
  const listeners = [];
  $('tabbar').innerHTML = TABS.map(([key, label, icon]) =>
    `<a href="#${key}" data-tab="${key}" class="flex flex-col items-center gap-0.5 py-2.5"><span class="text-lg leading-none" aria-hidden="true">${icon}</span>${label}</a>`).join('');

  const currentTab = () => (TABS.find(([key]) => '#' + key === location.hash) || TABS[0])[0];
  function route() {
    const tab = currentTab();
    stop();
    document.querySelectorAll('.view').forEach((v) => v.classList.toggle('hidden', v.id !== 'v-' + tab));
    document.querySelectorAll('[data-tab]').forEach((a) => {
      const on = a.dataset.tab === tab;
      a.classList.toggle('text-indigo-700', on);
      a.classList.toggle('text-slate-500', !on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    window.scrollTo(0, 0);
    listeners.forEach((fn) => fn(tab));
  }
  window.addEventListener('hashchange', route);

  // ───────── 설정 ─────────
  const segment = (attr, value, label, on) =>
    `<button type="button" ${attr}="${value}" aria-pressed="${on}" class="py-2.5 rounded-xl text-sm font-semibold ${on ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-700'}">${label}</button>`;
  function renderSettings() {
    document.documentElement.style.fontSize = state.big ? '18px' : '16px';
    $('rateSeg').innerHTML = [0.75, 1, 1.2].map((r) => segment('data-rate-set', r, r + 'x', state.rate === r)).join('');
    $('sizeSeg').innerHTML = [['보통', false], ['크게', true]].map(([label, v]) => segment('data-size-set', v, label, state.big === v)).join('');
    $('autoRead').checked = state.auto;
  }
  $('v-settings').addEventListener('click', (event) => {
    const rate = event.target.closest('[data-rate-set]');
    const size = event.target.closest('[data-size-set]');
    if (rate) state.rate = Number(rate.dataset.rateSet);
    if (size) state.big = size.dataset.sizeSet === 'true';
    if (rate || size) { save(); renderSettings(); }
  });
  $('autoRead').addEventListener('change', (event) => { state.auto = event.target.checked; save(); });

  // ───────── 앱 공유: 주소만 ─────────
  $('shareBtn').addEventListener('click', async () => {
    const url = location.origin + location.pathname;
    if (navigator.share) {
      try { await navigator.share({ title: '매일 영어', url }); return; } catch (e) { if (e.name === 'AbortError') return; }
    }
    try {
      await navigator.clipboard.writeText(url);
      toast('앱 주소를 복사했어요. 받은 사람도 바로 쓸 수 있어요.');
    } catch (e) {
      toast('주소: ' + url);
    }
  });

  window.App = {
    $, esc, store, state, save, toast, confirmDelete, play, stop, playButton, mediaUrl, preload,
    currentTab, route, onTab: (fn) => listeners.push(fn)
  };

  renderSettings();
  // 나머지 스크립트가 onTab을 등록한 뒤에 첫 화면을 그린다.
  document.addEventListener('DOMContentLoaded', route);
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js').catch(() => {});
})();
