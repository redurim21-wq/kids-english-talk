// 오늘 · 독해 · 복습 탭
(() => {
  const { $, esc, state, save, toast, play, playButton, mediaUrl } = App;
  const BLANK = '-------';
  const THEMES = {
    family: ['가족', 'bg-rose-50 text-rose-700'],
    travel: ['여행', 'bg-sky-50 text-sky-700'],
    work: ['직장', 'bg-amber-50 text-amber-800']
  };
  const ACCENTS = { 'en-US': '미국', 'en-GB': '영국', 'en-AU': '호주', 'en-CA': '캐나다' };
  const PART_NAMES = { part5: 'Part 5', part6: 'Part 6', part7: 'Part 7', conversation: '회화' };
  const PATTERN_DAYS = 30;

  const days = new Map(); // 날짜 → 하루치 문제(Promise)
  const questions = new Map(); // 문항 id → { q, label }
  let dayIndex = []; // index.json의 days 중 오늘까지(최신순). 미리 만든 앞날 문제는 숨긴다.
  let today = null; // 처음 연 최신 문제
  let shown = null; // 지금 화면에 보이는 날짜의 문제
  let showKo = false;
  let openPattern = null;
  let retryIds = []; // '다시 풀기'로 비운 문항. 다시 맞혀도 목록에서 바로 사라지지 않게 붙잡아 둔다.

  // ───────── 데이터 ─────────
  async function getJson(path) {
    const response = await fetch(APP_CONFIG.DATA_URL + path, { cache: 'no-store' });
    if (!response.ok) throw new Error(`${path} ${response.status}`);
    return response.json();
  }

  function register(day) {
    day.part5.forEach((q, i) => questions.set(q.id, { q, label: `Q${i + 1}` }));
    (day.reading_set?.questions || []).forEach((q, i) => questions.set(q.id, { q, label: `Q${i + 1}` }));
    day.conversation.forEach((q, i) => questions.set(q.id, { q, label: `회화 ${i + 1}` }));
    return day;
  }

  function loadDay(date) {
    if (!days.has(date)) {
      const loading = getJson(`history/${date}.json`).then(register);
      loading.catch(() => days.delete(date)); // 다음에 다시 시도할 수 있게
      days.set(date, loading);
    }
    return days.get(date);
  }

  const allOf = (day) => [...day.part5, ...(day.reading_set?.questions || []), ...day.conversation];
  const picked = (id) => state.answers[id]?.pick;
  const isDone = (q) => picked(q.id) !== undefined;
  const isWrong = (q) => isDone(q) && picked(q.id) !== q.answer_index;
  const dateOf = (id) => id.slice(0, 10);

  const kstToday = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul' }).format(new Date());
  const dateText = (date) => new Intl.DateTimeFormat('ko-KR', { month: 'long', day: 'numeric', weekday: 'short', timeZone: 'UTC' })
    .format(new Date(date + 'T00:00:00Z'));

  // ───────── 문제 카드 ─────────
  const blankify = (text) => esc(text).replace(BLANK,
    '<span class="inline-block min-w-[3.5em] border-b-2 border-indigo-400 mx-0.5" role="img" aria-label="빈칸">&nbsp;</span>');

  function questionText(q) {
    if (q.question.trim() === BLANK) return `지문의 [${q.blank_no}]에 들어갈 문장을 고르세요.`;
    const prefix = q.blank_no ? `<span class="text-indigo-600">[${q.blank_no}]</span> ` : '';
    return prefix + blankify(q.question);
  }

  function tags(q) {
    if (q.part === 'conversation') {
      const [name, cls] = THEMES[q.theme] || ['', ''];
      return `<span class="text-[11px] font-bold px-2 py-0.5 rounded-full ${cls}">${esc(name)}</span>
        <span class="text-[11px] font-semibold text-slate-500">패턴 ${Number(q.pattern_id)}</span>`;
    }
    return `<span class="text-[11px] font-bold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700">${esc(q.category)}</span>`;
  }

  function optionButton(q, text, i) {
    const done = isDone(q);
    let cls = 'border-slate-200 bg-white';
    if (done && i === q.answer_index) cls = 'border-emerald-500 bg-emerald-50 text-emerald-900 font-semibold';
    else if (done && i === picked(q.id)) cls = 'border-rose-400 bg-rose-50 text-rose-800 line-through';
    else if (done) cls = 'border-slate-200 bg-white text-slate-500';
    return `<button type="button" data-q="${esc(q.id)}" data-i="${i}" ${done ? 'disabled' : ''}
      class="w-full text-left border-2 ${cls} rounded-xl px-3.5 py-3 text-[15px]"><span class="text-slate-400 mr-1.5">(${'ABCD'[i]})</span>${esc(text)}</button>`;
  }

  function explanation(q) {
    const verdict = isWrong(q)
      ? `<span class="text-rose-700 font-bold">오답 · 정답은 (${'ABCD'[q.answer_index]})</span>`
      : '<span class="text-emerald-700 font-bold">정답이에요</span>';
    const reply = q.sample_reply ? `
      <div class="bg-slate-50 rounded-xl p-3 flex items-start justify-between gap-2">
        <div><p class="text-[11px] font-bold text-sky-700">↳ 이렇게 대답할 수 있어요</p><p class="text-sm font-semibold text-slate-800">${esc(q.sample_reply)}</p></div>
        ${playButton({ src: mediaUrl(q.sample_reply_audio), text: q.sample_reply, label: '🔊' })}
      </div>` : '';
    const sentence = `<p class="text-[15px] font-semibold text-slate-900">${esc(q.completed_sentence)}</p>`;
    const meaning = `<p class="text-xs text-slate-600 mt-0.5">${esc(q.translation)}</p>`;
    // Part 7의 해석은 질문의 해석이고, completed_sentence는 정답의 근거 문장이다.
    const body = q.part === 'part7'
      ? `${meaning}<p class="text-[11px] font-bold text-indigo-700 mt-2">지문 속 근거</p>${sentence}`
      : sentence + meaning;
    const flagged = !!state.flagged[q.id];
    return `
      <div class="space-y-2.5 pt-1">
        <div class="text-sm" role="status">${verdict}</div>
        <div class="bg-indigo-600 text-white rounded-xl px-3.5 py-2.5 text-sm font-bold">${esc(q.formula)}</div>
        <div class="flex items-start justify-between gap-2"><div>${body}</div>
          ${playButton({ src: mediaUrl(q.audio), text: q.completed_sentence, label: '🔊' })}</div>
        ${reply}
        <p class="text-sm leading-relaxed"><b class="text-slate-900">해설</b> ${esc(q.explanation)}</p>
        <p class="text-sm leading-relaxed bg-amber-50 text-amber-900 rounded-lg px-3 py-2"><b>오답 소거</b> ${esc(q.wrong_tip)}</p>
        <div class="flex flex-wrap gap-2">${q.vocab.map((v) => `<button type="button" data-play data-text="${esc(v.word)}" data-rate="0.9"
          class="text-xs bg-white border border-slate-200 rounded-lg px-2.5 py-1.5"><b>${esc(v.word)}</b> <span class="text-slate-600">${esc(v.meaning)}</span></button>`).join('')}</div>
        <button type="button" data-flag="${esc(q.id)}" class="text-[11px] text-slate-500 underline">${flagged ? '신고 취소하기' : '문제가 이상해요 (복습에서 빼기)'}</button>
      </div>`;
  }

  function card(id, { withDate = false } = {}) {
    const { q, label } = questions.get(id);
    const name = withDate ? `${dateText(dateOf(id))} ${PART_NAMES[q.part]}` : label;
    return `<div class="bg-white rounded-2xl border border-slate-200 p-4 space-y-3" data-card="${esc(id)}" data-with-date="${withDate ? 1 : ''}">
      <div class="flex items-center gap-2"><span class="text-xs font-bold text-slate-500">${esc(name)}</span>${tags(q)}</div>
      ${q.situation_ko ? `<p class="text-sm text-slate-600 bg-slate-50 rounded-lg px-3 py-2">${esc(q.situation_ko)}</p>` : ''}
      <p class="text-[16px] font-semibold text-slate-900 leading-relaxed">${questionText(q)}</p>
      <div class="space-y-2">${q.options.map((o, i) => optionButton(q, o, i)).join('')}</div>
      ${isDone(q) ? explanation(q) : ''}</div>`;
  }

  /** 그 문항의 카드만 바꿔 그려 스크롤 위치를 지킨다. */
  function refreshCard(id) {
    document.querySelectorAll(`[data-card="${CSS.escape(id)}"]`).forEach((el) => {
      el.outerHTML = card(id, { withDate: !!el.dataset.withDate });
    });
  }

  document.addEventListener('click', (event) => {
    const option = event.target.closest('[data-q]');
    if (option && !option.disabled) {
      const { q } = questions.get(option.dataset.q);
      state.answers[q.id] = { pick: Number(option.dataset.i), at: new Date().toISOString() };
      save();
      // 터치 핸들러 안에서 바로 재생해야 iOS가 허용한다.
      if (state.auto) {
        play([
          { src: mediaUrl(q.audio), text: q.completed_sentence },
          { src: mediaUrl(q.sample_reply_audio), text: q.sample_reply }
        ]);
      }
      refreshCard(q.id);
      renderProgress();
      if (q.part === 'part6') renderPassage();
      renderDayList();
      renderWrongCount();
      return;
    }
    const flag = event.target.closest('[data-flag]');
    if (flag) {
      const id = flag.dataset.flag;
      if (state.flagged[id]) delete state.flagged[id];
      else { state.flagged[id] = true; toast('이 문제는 복습에서 빼 둘게요.'); }
      save();
      refreshCard(id);
      renderWrongCount();
    }
  });

  // ───────── 오늘 ─────────
  function renderProgress() {
    if (!shown) return;
    const list = allOf(shown);
    const done = list.filter(isDone).length;
    $('progText').textContent = `${done} / ${list.length}`;
    $('progBar').style.width = `${(done / list.length) * 100}%`;
    const reading = shown.reading_set?.questions || [];
    const read = reading.filter(isDone).length;
    $('readStatus').textContent = reading.length && read === reading.length
      ? `완료 · ${reading.filter((q) => !isWrong(q)).length}/${reading.length} 정답`
      : `${read}/${reading.length} 풀었어요 · 눌러서 풀기 →`;
  }

  function renderDay() {
    const isToday = shown === today;
    const reading = shown.reading_set;
    const fresh = shown.date === kstToday();
    $('quizBody').classList.remove('hidden');
    $('dayTitle').textContent = fresh ? '오늘의 문제' : `${dateText(shown.date)} 문제`;
    $('hdrDate').textContent = `${dateText(shown.date)} · ${allOf(shown).length}문제`;
    $('progPlan').textContent = [
      `Part 5 ${shown.part5.length}문제`,
      reading && `${PART_NAMES[reading.part]} ${reading.questions.length}문제`,
      `생활 회화 ${shown.conversation.length}문제`
    ].filter(Boolean).join(' → ');
    if (!isToday) {
      notice(`지난 문제를 보고 있어요. <button type="button" data-open-day="${esc(today.date)}" class="underline font-bold">최신 문제로 돌아가기</button>`);
    } else if (!fresh) {
      notice('오늘 문제가 아직 올라오지 않아 가장 최근 문제를 보여 드려요.');
    } else {
      notice('');
    }
    $('p5List').innerHTML = shown.part5.map((q) => card(q.id)).join('');
    $('convList').innerHTML = shown.conversation.map((q) => card(q.id)).join('');
    $('readLink').classList.toggle('hidden', !reading);
    if (reading) {
      $('readPart').textContent = `독해 · ${PART_NAMES[reading.part]}`;
      $('readTitle').textContent = reading.passage_title;
    }
    renderProgress();
    renderReading();
  }

  /** html은 이 파일 안의 고정 문구와 escape한 값만 받는다. */
  function notice(html) {
    $('dayNotice').innerHTML = html;
    $('dayNotice').classList.toggle('hidden', !html);
  }

  // ───────── 독해 ─────────
  const splitParagraphs = (text) => text.trim().split(/\n\s*\n/);

  function renderPassage() {
    const reading = shown?.reading_set;
    if (!reading) return;
    const fill = (text) => esc(text).replace(/\[\[(\d)\]\]/g, (_, no) => {
      const q = reading.questions.find((item) => item.blank_no === Number(no));
      return q && isDone(q)
        ? `<b class="text-emerald-700 underline decoration-2 underline-offset-4">${esc(q.options[q.answer_index])}</b>`
        : `<span class="inline-block px-2 border-b-2 border-indigo-400 text-indigo-600 font-bold">[${no}]</span>`;
    });
    $('rsBody').innerHTML = splitParagraphs(reading.passage_text).map((paragraph, i) => `<div>
      <p class="whitespace-pre-line">${fill(paragraph)}</p>
      ${showKo ? `<p class="mt-1 text-sm text-slate-500 border-l-2 border-indigo-200 pl-2.5 whitespace-pre-line">${esc(reading.passage_paragraphs_ko[i])}</p>` : ''}
    </div>`).join('');
    $('transToggle').textContent = showKo ? '해석 숨기기' : '해석 보기';
  }

  function renderReading() {
    const reading = shown.reading_set;
    $('rsEmpty').classList.toggle('hidden', !!reading);
    $('rsWrap').classList.toggle('hidden', !reading);
    if (!reading) return;
    const accent = ACCENTS[(reading.voice || '').slice(0, 5)];
    $('rsPart').textContent = [PART_NAMES[reading.part], reading.doc_type, accent && `${accent} 억양`].filter(Boolean).join(' · ');
    $('rsTitle').textContent = reading.passage_title;
    const spoken = reading.passage_text.replace(/\[\[(\d)\]\]/g, (_, no) => {
      const q = reading.questions.find((item) => item.blank_no === Number(no));
      return q ? q.options[q.answer_index] : '';
    });
    $('passageListen').innerHTML = playButton({ src: mediaUrl(reading.passage_audio), text: spoken, label: '🔊 지문 듣기' });
    renderPassage();
    $('rsQs').innerHTML = reading.questions.map((q) => card(q.id)).join('');
  }
  $('transToggle').addEventListener('click', () => { showKo = !showKo; renderPassage(); });

  // ───────── 복습 ─────────
  function renderDayList() {
    const done = {};
    for (const [id, answer] of Object.entries(state.answers)) {
      const entry = (done[dateOf(id)] ||= { count: 0, right: 0, known: true });
      entry.count += 1;
      const known = questions.get(id);
      if (!known) entry.known = false;
      else if (known.q.answer_index === answer.pick) entry.right += 1;
    }
    $('dayList').innerHTML = dayIndex.map((day) => {
      const entry = done[day.date];
      const total = day.part5 + day.reading + day.conversation;
      const status = !entry ? '안 풂' : entry.known ? `${entry.right}/${entry.count} 정답` : `${entry.count}/${total} 풂`;
      const parts = ['Part 5', PART_NAMES[day.reading_part], '회화'].filter(Boolean).join(' · ');
      return `<button type="button" data-open-day="${esc(day.date)}" class="w-full text-left flex items-center justify-between border border-slate-200 rounded-xl px-3.5 py-3">
        <span><b class="text-slate-900">${esc(dateText(day.date))}</b> <span class="text-xs text-slate-500 ml-1">${esc(parts)}</span></span>
        <span class="shrink-0 whitespace-nowrap text-sm font-semibold ${entry ? 'text-indigo-700' : 'text-slate-500'}">${status}</span></button>`;
    }).join('') || '<p class="text-sm text-slate-500">아직 올라온 문제가 없어요.</p>';
  }

  const wrongIds = () => Object.keys(state.answers)
    .filter((id) => questions.has(id) && isWrong(questions.get(id).q) && !state.flagged[id])
    .sort().reverse();

  function renderWrongCount() {
    const count = wrongIds().length;
    $('wrongCount').textContent = count ? `${count}개` : '';
    $('retryWrong').classList.toggle('hidden', !count);
  }

  function renderWrong() {
    const ids = [...new Set([...retryIds, ...wrongIds()])].filter((id) => questions.has(id));
    $('wrongList').innerHTML = ids.map((id) => card(id, { withDate: true })).join('')
      || '<p class="text-sm text-slate-500 bg-white border border-dashed border-slate-300 rounded-2xl p-6 text-center">틀린 문제가 없어요. 오늘 탭에서 풀어 보세요.</p>';
    renderWrongCount();
  }

  function renderPatterns() {
    const recent = new Set(dayIndex.slice(0, PATTERN_DAYS).map((d) => d.date));
    const groups = new Map();
    for (const [id, { q }] of questions) {
      if (q.part !== 'conversation' || !recent.has(dateOf(id))) continue;
      if (!groups.has(q.pattern_id)) groups.set(q.pattern_id, []);
      groups.get(q.pattern_id).push(id);
    }
    $('patList').innerHTML = [...groups].sort(([a], [b]) => a - b).map(([pattern, ids]) => {
      const on = openPattern === pattern;
      return `<button type="button" data-pattern="${Number(pattern)}" aria-expanded="${on}" class="text-xs border rounded-lg px-2.5 py-1.5 ${on ? 'bg-indigo-600 border-indigo-600 text-white' : 'bg-white border-slate-200'}">
        <b>${Number(pattern)}</b> ${esc(questions.get(ids[0]).q.category)} <span class="opacity-70">${ids.length}</span></button>`;
    }).join('');
    $('patCards').innerHTML = (groups.get(openPattern) || []).sort().reverse().map((id) => card(id, { withDate: true })).join('');
  }

  async function renderReview() {
    renderDayList();
    // 틀린 문제를 찾으려면 정답이 필요하므로, 풀어 본 날짜와 최근 30일의 파일을 받아 둔다.
    const published = new Set(dayIndex.map((d) => d.date));
    const needed = new Set([
      ...Object.keys(state.answers).map(dateOf).filter((d) => published.has(d)),
      ...dayIndex.slice(0, PATTERN_DAYS).map((d) => d.date)
    ]);
    const results = await Promise.allSettled([...needed].map(loadDay));
    if (App.currentTab() !== 'review') return;
    renderDayList();
    renderPatterns();
    renderWrong();
    if (results.some((r) => r.status === 'rejected')) toast('일부 날짜를 불러오지 못했어요. 연결을 확인해 주세요.');
  }

  $('patList').addEventListener('click', (event) => {
    const button = event.target.closest('[data-pattern]');
    if (!button) return;
    const pattern = Number(button.dataset.pattern);
    openPattern = openPattern === pattern ? null : pattern;
    renderPatterns();
  });

  $('retryWrong').addEventListener('click', () => {
    retryIds = wrongIds();
    retryIds.forEach((id) => delete state.answers[id]);
    save();
    renderWrong();
    renderDayList();
    if (shown) renderDay();
    toast('답을 비웠어요. 여기서 바로 다시 풀어 보세요.');
  });

  document.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-open-day]');
    if (!button) return;
    try {
      const date = button.dataset.openDay;
      shown = date === today?.date ? today : await loadDay(date);
      renderDay();
      if (App.currentTab() === 'quiz') window.scrollTo(0, 0);
      else location.hash = '#quiz';
    } catch (e) {
      toast('문제를 불러오지 못했어요. 연결을 확인해 주세요.');
    }
  });

  $('clearAnswers').addEventListener('click', async () => {
    if (!await App.confirmDelete('이 기기에 저장된 풀이 기록을 모두 지울까요? 되돌릴 수 없어요.')) return;
    state.answers = {};
    state.flagged = {};
    retryIds = [];
    save();
    if (shown) renderDay();
    toast('기록을 지웠어요.');
  });

  App.onTab((tab) => {
    if (tab === 'review') renderReview();
    else retryIds = [];
  });

  // ───────── 시작 ─────────
  const openedOn = kstToday();
  // 앱을 켜 둔 채 날이 바뀌었으면 다시 볼 때 새 문제를 받는다. 풀이 기록은 저장돼 있다.
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && kstToday() !== openedOn) location.reload();
  });

  async function start() {
    notice('문제를 불러오는 중이에요…');
    const [indexResult, todayResult] = await Promise.allSettled([getJson('index.json'), getJson('today.json')]);
    if (indexResult.status === 'fulfilled') dayIndex = indexResult.value.days.filter((d) => d.date <= openedOn);
    // today.json은 배포할 때의 날짜라 자정이 지나면 맞지 않는다. 날짜 목록에서 먼저 고르고,
    // 그 파일을 받지 못했을 때만(오프라인 등) today.json을 쓴다.
    if (dayIndex.length) today = await loadDay(dayIndex[0].date).catch(() => null);
    if (!today && todayResult.status === 'fulfilled') {
      today = register(todayResult.value);
      days.set(today.date, Promise.resolve(today));
    }
    if (!today) {
      notice('문제를 불러오지 못했어요. 인터넷 연결을 확인한 뒤 <button type="button" onclick="location.reload()" class="underline font-bold">다시 시도</button>해 주세요.');
      return;
    }
    shown = today;
    renderDay();
    if (App.currentTab() === 'review') renderReview();
    App.preload([
      ...today.part5.map((q) => q.audio),
      today.reading_set?.passage_audio,
      ...(today.reading_set?.questions || []).map((q) => q.audio),
      ...today.conversation.flatMap((q) => [q.audio, q.sample_reply_audio])
    ].filter(Boolean).map(mediaUrl));
  }
  start();
})();
