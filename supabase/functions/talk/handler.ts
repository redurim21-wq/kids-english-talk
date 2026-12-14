// 아이영어톡 요청 하나를 처리한다. 환경변수와 fetch를 인자로 받아 Deno 밖에서도 테스트할 수 있다.
import { buildPrompt, RESPONSE_SCHEMA } from "./prompt.ts";

const MAX_TEXT = 200;
const GEMINI_TIMEOUT_MS = 40_000;
const TTS_TIMEOUT_MS = 10_000;
const BUCKET = "talk-audio";

// 환경변수가 없을 때만 쓰는 기본값
const DEFAULTS = {
  // 쉼표로 여러 개를 적으면 앞 모델의 한도가 끝났을 때 다음 모델을 쓴다.
  TALK_MODEL: "gemini-3.5-flash-lite,gemini-3.1-flash-lite",
  TTS_VOICE: "en-US-Neural2-F",
  TTS_MONTHLY_CHAR_LIMIT: "800000",
  DEVICE_DAILY_LIMIT: "30",
  TOTAL_DAILY_LIMIT: "500",
  ALLOWED_ORIGINS: "https://redurim21-wq.github.io,http://localhost:8000",
};

export type Env = (name: string) => string | undefined;
type Fetch = typeof fetch;

interface TalkResult {
  situation_summary: string;
  parent_expressions: { tone: string; english: string; korean: string; pronunciation_tip: string }[];
  key_words: { word: string; meaning: string; is_ngsl_721: boolean }[];
  child_responses: {
    type: string;
    child_english: string;
    child_korean: string;
    parent_reply_en: string;
    parent_reply_ko: string;
  }[];
}

/** 사용자에게 그대로 보여 줄 수 있는 오류. code로 앱이 종류를 구분한다. */
class TalkError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function handle(req: Request, env: Env, fetcher: Fetch = fetch): Promise<Response> {
  const setting = (name: keyof typeof DEFAULTS) => env(name) || DEFAULTS[name];
  const origin = req.headers.get("Origin") ?? "";
  const allowed = setting("ALLOWED_ORIGINS").split(",").map((o) => o.trim()).includes(origin);
  const headers: Record<string, string> = { "Content-Type": "application/json", "Vary": "Origin" };
  if (allowed) {
    headers["Access-Control-Allow-Origin"] = origin;
    headers["Access-Control-Allow-Methods"] = "POST, OPTIONS";
    headers["Access-Control-Allow-Headers"] = "content-type";
    headers["Access-Control-Max-Age"] = "86400";
  }
  const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers });

  if (req.method === "OPTIONS") return new Response(null, { status: allowed ? 204 : 403, headers });
  try {
    if (!allowed) throw new TalkError(403, "origin", "허용되지 않은 주소에서 온 요청이에요.");
    if (req.method !== "POST") throw new TalkError(405, "method", "POST 요청만 받을 수 있어요.");
    const { text, level, deviceId } = await readInput(req);

    const usage = await rpc(env, fetcher, "consume_talk", {
      p_device: deviceId,
      p_device_limit: Number(setting("DEVICE_DAILY_LIMIT")),
      p_total_limit: Number(setting("TOTAL_DAILY_LIMIT")),
    }) as { allowed: boolean; reason?: string; remaining: number };
    if (!usage.allowed) {
      throw usage.reason === "device"
        ? new TalkError(429, "device_limit", "오늘 쓸 수 있는 횟수를 모두 썼어요. 내일 다시 이용해 주세요.")
        : new TalkError(429, "total_limit", "오늘은 이용자가 많아 준비한 횟수가 모두 끝났어요. 내일 다시 이용해 주세요.");
    }

    const models = setting("TALK_MODEL").split(",").map((m) => m.trim()).filter(Boolean);
    const result = await askGemini(env, fetcher, models, text, level);
    const audio = await makeAudio(env, fetcher, result, setting("TTS_VOICE"), Number(setting("TTS_MONTHLY_CHAR_LIMIT")));
    return reply(200, { result, audio, remaining: usage.remaining });
  } catch (error) {
    if (error instanceof TalkError) return reply(error.status, { code: error.code, message: error.message });
    console.error("talk failed:", error instanceof Error ? error.message : "unknown");
    return reply(500, { code: "server", message: "잠시 문제가 생겼어요. 조금 뒤에 다시 시도해 주세요." });
  }
}

async function readInput(req: Request): Promise<{ text: string; level: 1 | 2; deviceId: string }> {
  // deno-lint-ignore no-explicit-any
  let body: any;
  try {
    body = await req.json();
  } catch {
    throw new TalkError(400, "input", "요청 형식이 올바르지 않아요.");
  }
  const text = typeof body?.text === "string" ? body.text.trim() : "";
  if (!text) throw new TalkError(400, "input", "아이에게 하고 싶은 말을 입력해 주세요.");
  if (text.length > MAX_TEXT) throw new TalkError(400, "input", `${MAX_TEXT}자 안으로 줄여서 입력해 주세요.`);
  const deviceId = typeof body.device_id === "string" ? body.device_id : "";
  if (!/^[0-9a-f-]{36}$/i.test(deviceId)) {
    throw new TalkError(400, "input", "기기 정보가 올바르지 않아요. 앱을 새로고침해 주세요.");
  }
  return { text, level: body.level === 2 ? 2 : 1, deviceId: deviceId.toLowerCase() };
}

// ───────── Gemini ─────────

async function askGemini(env: Env, fetcher: Fetch, models: string[], text: string, level: 1 | 2): Promise<TalkResult> {
  const key = env("GEMINI_API_KEY");
  if (!key) throw new Error("GEMINI_API_KEY is not set");
  const signal = AbortSignal.timeout(GEMINI_TIMEOUT_MS);
  // 모델마다 '생각 최소화' 설정이 달라, 모르는 설정이라고 하면 다음 것을 쓴다.
  const thinkingOptions = [{ thinkingLevel: "minimal" }, { thinkingBudget: 0 }, null];
  let quota = false;

  for (const model of models) {
    for (const thinkingConfig of thinkingOptions) {
      let response: Response;
      try {
        response = await fetcher(
          `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json", "x-goog-api-key": key },
            body: JSON.stringify({
              systemInstruction: { parts: [{ text: buildPrompt(level) }] },
              contents: [{ role: "user", parts: [{ text: "상황: " + text }] }],
              generationConfig: {
                responseMimeType: "application/json",
                responseSchema: RESPONSE_SCHEMA,
                temperature: 0.5,
                maxOutputTokens: 4096,
                ...(thinkingConfig ? { thinkingConfig } : {}),
              },
            }),
            signal,
          },
        );
      } catch {
        throw new TalkError(504, "upstream", "AI 서버의 응답이 늦어지고 있어요. 잠시 뒤 다시 눌러 주세요.");
      }
      if (response.ok) return parseResult(await response.json());
      const message = await response.text();
      console.error(`gemini ${model} ${response.status}: ${message.slice(0, 200)}`);
      if (response.status === 400 && /think/i.test(message)) continue;
      quota ||= response.status === 429;
      break; // 다음 모델로
    }
  }
  throw quota
    ? new TalkError(429, "ai_limit", "AI 사용량이 잠시 꽉 찼어요. 조금 뒤에 다시 시도해 주세요.")
    : new TalkError(502, "upstream", "AI 서버가 붐비고 있어요. 잠시 뒤 다시 눌러 주세요.");
}

// deno-lint-ignore no-explicit-any
function parseResult(payload: any): TalkResult {
  // deno-lint-ignore no-explicit-any
  const parts: any[] = payload?.candidates?.[0]?.content?.parts ?? [];
  const text = parts.filter((p) => !p.thought).map((p) => p.text ?? "").join("");
  try {
    const data = JSON.parse(text);
    if (data.parent_expressions?.length && data.child_responses?.length && Array.isArray(data.key_words)) return data;
  } catch { /* 아래에서 처리 */ }
  throw new TalkError(502, "parse", "AI 답변을 해석하지 못했어요. 한 번 더 눌러 주세요.");
}

// ───────── 음성 (Google Cloud TTS + Storage 캐시) ─────────

/** 문장 → MP3 주소. 만들지 못한 문장은 빠지고, 앱이 브라우저 음성으로 대신 읽는다. */
async function makeAudio(
  env: Env,
  fetcher: Fetch,
  result: TalkResult,
  voice: string,
  monthlyLimit: number,
): Promise<Record<string, string>> {
  if (!env("GOOGLE_TTS_API_KEY")) return {};
  const texts = new Set([
    ...result.parent_expressions.map((p) => p.english),
    ...result.child_responses.flatMap((c) => [c.child_english, c.parent_reply_en]),
    ...result.key_words.map((w) => w.word),
  ].filter(Boolean));
  const entries = await Promise.all([...texts].map(async (text) => {
    try {
      const url = await audioUrl(env, fetcher, text, voice, monthlyLimit);
      return url ? [[text, url]] : [];
    } catch (error) {
      console.error("tts failed:", error instanceof Error ? error.message : "unknown");
      return [];
    }
  }));
  return Object.fromEntries(entries.flat());
}

async function audioUrl(
  env: Env,
  fetcher: Fetch,
  text: string,
  voice: string,
  monthlyLimit: number,
): Promise<string | null> {
  const base = `${env("SUPABASE_URL")}/storage/v1/object`;
  const name = `${await sha256(`${text}|${voice}`)}.mp3`;
  const publicUrl = `${base}/public/${BUCKET}/${name}`;
  const signal = AbortSignal.timeout(TTS_TIMEOUT_MS);

  const cached = await fetcher(publicUrl, { method: "HEAD", signal });
  if (cached.ok) return publicUrl;
  if (!await rpc(env, fetcher, "reserve_tts", { p_chars: text.length, p_limit: monthlyLimit })) return null;

  const spoken = await fetcher("https://texttospeech.googleapis.com/v1/text:synthesize", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Goog-Api-Key": env("GOOGLE_TTS_API_KEY")! },
    body: JSON.stringify({
      input: { text },
      voice: { languageCode: voice.slice(0, 5), name: voice },
      audioConfig: { audioEncoding: "MP3" },
    }),
    signal,
  });
  if (!spoken.ok) throw new Error(`google tts ${spoken.status}`);
  const { audioContent } = await spoken.json();
  const bytes = Uint8Array.from(atob(audioContent), (c) => c.charCodeAt(0));

  const uploaded = await fetcher(`${base}/${BUCKET}/${name}`, {
    method: "POST",
    headers: {
      ...serviceHeaders(env),
      "Content-Type": "audio/mpeg",
      "Cache-Control": "max-age=31536000",
      "x-upsert": "true",
    },
    body: bytes,
    signal,
  });
  if (!uploaded.ok) throw new Error(`storage ${uploaded.status}`);
  return publicUrl;
}

async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// ───────── Supabase ─────────

function serviceHeaders(env: Env): Record<string, string> {
  const key = env("SUPABASE_SERVICE_ROLE_KEY") ?? "";
  return { apikey: key, Authorization: `Bearer ${key}` };
}

async function rpc(env: Env, fetcher: Fetch, name: string, args: unknown): Promise<unknown> {
  const response = await fetcher(`${env("SUPABASE_URL")}/rest/v1/rpc/${name}`, {
    method: "POST",
    headers: { ...serviceHeaders(env), "Content-Type": "application/json" },
    body: JSON.stringify(args),
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) throw new Error(`rpc ${name} ${response.status}`);
  return response.json();
}
