// 기존 아이영어톡(main의 index.html)에서 그대로 옮긴 지시문과 응답 스키마.
// 앱에서 바꿀 수 없도록 함수 안에만 둔다.

const LEVELS: Record<1 | 2, string> = {
  1: `[수준: Level 1 · 첫걸음]
- 영어 노출이 거의 없는 7~9세 아이(Pre-A1). 듣자마자 알아듣고 따라 할 수 있는 문장.
- 부모 문장: 3~7단어, 문장 1개(꼭 필요하면 아주 짧은 문장 2개).
- 현재형만. 명령문(Wash your hands.), Let's ~., 짧은 질문(Are you ready? / Do you want ~?)만.
- 쓰지 말 것: 과거·미래 시제, if, 관계사, 수동태, could/would/should, 관용구.
- 기본 동사 위주: be, have, go, come, eat, drink, wash, brush, sit, stop, look, put, take, give, get, make, play, read, watch, sleep, clean up, put on, take off, want, like, help, try, finish, wait, open, close, turn off.
- 생활 명사(hands, teeth, shoes, toys, bed, book, TV, bag)는 한 문장에 1~2개만.
- 아이 답변: 1~4단어. 예: Okay! / One more, please. / I'm done. / Not now. / Help me, please.
- 부모 후속 반응: 3~6단어.
- 예: "Could you put your toys back where they belong?" → "Toys in the box, please."`,
  2: `[수준: Level 2 · 한 단계 위]
- 쉬운 영어 문장에 익숙해진 8~10세 아이(A1). Level 1보다 조금 길고 내용이 있지만, 여전히 초등 저학년 교과서 수준.
- 부모 문장: 5~10단어, 문장 1~2개.
- 쓸 수 있는 것: 현재형, 현재진행형(What are you doing?), can / can't, 간단한 과거형 질문(What did you eat? / Did you have fun?), 가까운 미래(We will go after lunch.), and / but / because / after / before로 짧게 잇기.
- 기본 구동사 허용: clean up, put away, turn off, get up, put on, take off, come back.
- 쓰지 말 것: could/would/should를 쓴 돌려 말하기, 관계사(that/which), 수동태, 관용구, 길게 이어지는 문장.
- 아이 답변: 3~7단어의 완전한 문장. 예: I want to play more. / Can I watch one more? / I don't like carrots. / I had fun with Minji.
- 부모 후속 반응: 4~8단어.
- 예: "Let's limit your screen time to twenty minutes." → "You can watch for 20 minutes. Then homework, okay?"`,
};

export function buildPrompt(level: 1 | 2): string {
  return `너는 한국 부모가 초등학생 자녀와 쉬운 영어로 대화하도록 돕는 코치야.
모든 영어는 NGSL(New General Service List) 기초 721개 단어를 중심으로 쓰고, 아래 수준 규칙을 반드시 지켜. 3가지 톤도 같은 수준을 지키고, 톤은 말투(다정하게/단호하게/재미있게)로만 구분해.

${LEVELS[level]}

[출력 항목]
- situation_summary: 상황을 한국어 한 줄로 요약.
- parent_expressions: 정확히 3개. korean은 자연스러운 한국어 뜻. pronunciation_tip은 한국어 한 문장(예: "wash는 '와쉬', 끝을 짧게 '쉬'로.").
- key_words: 4~5개. 위 문장에 나온 핵심 단어. meaning은 짧은 한국어 뜻, is_ngsl_721은 NGSL 기초 721개 단어에 속하면 true.
- child_responses: 정확히 3개. type은 반응 유형(예: 좋아요, 미루기, 싫어요, 질문). child_korean, parent_reply_ko는 뜻.
- 설명은 짧게, JSON만 출력해.`;
}

const str = { type: 'STRING' };
export const RESPONSE_SCHEMA = {
  type: 'OBJECT',
  properties: {
    situation_summary: str,
    parent_expressions: {
      type: 'ARRAY',
      items: {
        type: 'OBJECT',
        properties: { tone: str, english: str, korean: str, pronunciation_tip: str },
        required: ['tone', 'english', 'korean', 'pronunciation_tip'],
        propertyOrdering: ['tone', 'english', 'korean', 'pronunciation_tip']
      }
    },
    key_words: {
      type: 'ARRAY',
      items: {
        type: 'OBJECT',
        properties: { word: str, meaning: str, is_ngsl_721: { type: 'BOOLEAN' } },
        required: ['word', 'meaning', 'is_ngsl_721'],
        propertyOrdering: ['word', 'meaning', 'is_ngsl_721']
      }
    },
    child_responses: {
      type: 'ARRAY',
      items: {
        type: 'OBJECT',
        properties: { type: str, child_english: str, child_korean: str, parent_reply_en: str, parent_reply_ko: str },
        required: ['type', 'child_english', 'child_korean', 'parent_reply_en', 'parent_reply_ko'],
        propertyOrdering: ['type', 'child_english', 'child_korean', 'parent_reply_en', 'parent_reply_ko']
      }
    }
  },
  required: ['situation_summary', 'parent_expressions', 'key_words', 'child_responses'],
  propertyOrdering: ['situation_summary', 'parent_expressions', 'key_words', 'child_responses']
};
