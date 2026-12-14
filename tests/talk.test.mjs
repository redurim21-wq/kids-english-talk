// Edge Function 테스트. 실행: node --test tests/talk.test.mjs
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { handle } from '../supabase/functions/talk/handler.ts';

const ORIGIN = 'http://localhost:8000';
const DEVICE = '3f2b8c1e-0000-4000-8000-123456789abc';
const RESULT = {
  situation_summary: '손 씻기',
  parent_expressions: [{ tone: '다정', english: 'Wash your hands.', korean: '손 씻자', pronunciation_tip: '' }],
  key_words: [{ word: 'wash', meaning: '씻다', is_ngsl_721: true }],
  child_responses: [{ type: '좋아요', child_english: 'Okay!', child_korean: '응', parent_reply_en: 'Good job.', parent_reply_ko: '잘했어' }]
};
const ENV = { GEMINI_API_KEY: 'g-secret', GOOGLE_TTS_API_KEY: 't-secret', SUPABASE_URL: 'https://x.supabase.co', SUPABASE_SERVICE_ROLE_KEY: 's-secret' };
const json = (body, status = 200) => new Response(JSON.stringify(body), { status });
const gemini = (data) => json({ candidates: [{ content: { parts: [{ text: typeof data === 'string' ? data : JSON.stringify(data) }] } }] });

/** 주소 일부 → 응답 함수. 부른 기록을 calls에 남긴다. */
function fakeFetch(overrides = {}) {
  const calls = [];
  const routes = {
    'rpc/consume_talk': () => json({ allowed: true, remaining: 29 }),
    'rpc/reserve_tts': () => json(true),
    'object/public': () => new Response(null, { status: 404 }),
    'storage/v1/object/talk-audio': () => json({}),
    'text:synthesize': () => json({ audioContent: btoa('mp3') }),
    ':generateContent': () => gemini(RESULT),
    ...overrides
  };
  const fetcher = async (url, init) => {
    calls.push({ url, init });
    return routes[Object.keys(routes).find((k) => url.includes(k))](url, init);
  };
  return { fetcher, calls, count: (part) => calls.filter((c) => c.url.includes(part)).length };
}

const post = (body, origin = ORIGIN) => new Request('https://x/talk', {
  method: 'POST', headers: { Origin: origin }, body: typeof body === 'string' ? body : JSON.stringify(body)
});
const ask = (fake, body = {}, env = ENV, origin = ORIGIN) =>
  handle(post({ text: '손 씻자', device_id: DEVICE, ...body }, origin), (n) => env[n], fake.fetcher);

test('정상 응답에는 결과, 음성 주소, 남은 횟수가 있다', async () => {
  const response = await ask(fakeFetch());
  const body = await response.json();
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('Access-Control-Allow-Origin'), ORIGIN);
  assert.deepEqual(body.result, RESULT);
  assert.equal(body.remaining, 29);
  assert.deepEqual(Object.keys(body.audio).sort(), ['Good job.', 'Okay!', 'Wash your hands.', 'wash']);
  assert.match(body.audio.wash, /talk-audio\/[0-9a-f]{64}\.mp3$/);
});

test('허용하지 않은 출처는 Gemini를 부르기 전에 거절한다', async () => {
  const fake = fakeFetch();
  const response = await ask(fake, {}, ENV, 'https://evil.example');
  assert.equal(response.status, 403);
  assert.equal(response.headers.get('Access-Control-Allow-Origin'), null);
  assert.equal(fake.calls.length, 0);
});

test('사전 요청(OPTIONS)', async () => {
  const preflight = (origin) => handle(new Request('https://x', { method: 'OPTIONS', headers: { Origin: origin } }), () => undefined);
  assert.equal((await preflight(ORIGIN)).status, 204);
  assert.equal((await preflight('https://redurim21-wq.github.io')).status, 204);
  assert.equal((await preflight('https://evil.example')).status, 403);
});

test('빈 입력, 200자 초과, 잘못된 기기 id, 깨진 JSON은 400', async () => {
  for (const body of [{ text: '  ' }, { text: '가'.repeat(201) }, { device_id: 'abc' }, { text: 5 }]) {
    const fake = fakeFetch();
    assert.equal((await ask(fake, body)).status, 400);
    assert.equal(fake.calls.length, 0);
  }
  assert.equal((await handle(post('{'), (n) => ENV[n], fakeFetch().fetcher)).status, 400);
  assert.equal((await ask(fakeFetch(), { text: '가'.repeat(200) })).status, 200);
});

test('사용량을 넘으면 429이고 Gemini를 부르지 않는다', async () => {
  for (const [reason, code] of [['device', 'device_limit'], ['total', 'total_limit']]) {
    const fake = fakeFetch({ 'rpc/consume_talk': () => json({ allowed: false, reason, remaining: 0 }) });
    const response = await ask(fake);
    assert.equal(response.status, 429);
    assert.equal((await response.json()).code, code);
    assert.equal(fake.count(':generateContent'), 0);
  }
});

test('첫 모델의 한도가 끝나면 다음 모델을 쓴다', async () => {
  const fake = fakeFetch({ ':generateContent': (url) => (url.includes('model-a') ? json({}, 429) : gemini(RESULT)) });
  const response = await ask(fake, {}, { ...ENV, TALK_MODEL: 'model-a, model-b' });
  assert.equal(response.status, 200);
  assert.equal(fake.count(':generateContent'), 2);
});

test('모든 모델의 한도가 끝나면 ai_limit', async () => {
  const response = await ask(fakeFetch({ ':generateContent': () => json({}, 429) }));
  assert.equal((await response.json()).code, 'ai_limit');
});

test('생각 설정을 모르는 모델은 다른 설정으로 다시 부른다', async () => {
  const fake = fakeFetch({
    ':generateContent': (_, init) => (init.body.includes('thinkingLevel') ? json({ error: { message: 'thinking_level unsupported' } }, 400) : gemini(RESULT))
  });
  assert.equal((await ask(fake)).status, 200);
  assert.equal(fake.count(':generateContent'), 2);
});

test('해석할 수 없는 답변은 parse 오류', async () => {
  const response = await ask(fakeFetch({ ':generateContent': () => gemini('{"a":') }));
  assert.equal(response.status, 502);
  assert.equal((await response.json()).code, 'parse');
});

test('저장된 음성이 있으면 다시 만들지 않고 글자 수도 세지 않는다', async () => {
  const fake = fakeFetch({ 'object/public': () => new Response(null, { status: 200 }) });
  const body = await (await ask(fake)).json();
  assert.equal(Object.keys(body.audio).length, 4);
  assert.equal(fake.count('text:synthesize') + fake.count('reserve_tts'), 0);
});

test('월 글자 수를 넘거나 음성이 실패해도 결과는 돌려준다', async () => {
  for (const override of [{ 'rpc/reserve_tts': () => json(false) }, { 'text:synthesize': () => json({}, 500) }]) {
    const response = await ask(fakeFetch(override));
    assert.equal(response.status, 200);
    assert.deepEqual((await response.json()).audio, {});
  }
});

test('수준에 따라 지시문이 달라지고, 키는 주소나 응답에 드러나지 않는다', async () => {
  const fake = fakeFetch();
  const response = await ask(fake, { level: 2 });
  const call = fake.calls.find((c) => c.url.includes(':generateContent'));
  assert.match(call.init.body, /수준: Level 2/);
  assert.ok(fake.calls.every((c) => !c.url.includes('secret')));
  assert.ok(!(await response.text()).includes('secret'));
});
