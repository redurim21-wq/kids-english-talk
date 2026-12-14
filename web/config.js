// 배포 환경에 따라 달라지는 값만 둔다. 비밀값은 절대 넣지 않는다(이 파일은 누구나 볼 수 있다).
(() => {
  const isLocal = ['localhost', '127.0.0.1'].includes(location.hostname);
  // 로컬에서는 저장소 루트를 열어 /web/으로 보고, 배포본에서는 web/ 내용과 data/·audio/가 나란히 있다.
  const root = location.pathname.includes('/web/') ? '../' : './';
  // 로컬 확인용: http://localhost:8000/web/?dry 로 열면 .dry-run/ 결과를 보여 준다.
  const dry = isLocal && new URLSearchParams(location.search).has('dry');

  window.APP_CONFIG = {
    DATA_URL: root + (dry ? '.dry-run/' : 'data/'),
    MEDIA_URL: root + (dry ? '.dry-run/' : ''),
    // Supabase 함수 주소
    TALK_ENDPOINT: 'https://mpnarydwncpesfunxiwt.supabase.co/functions/v1/talk'
  };
})();
