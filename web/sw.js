// 화면 파일과 문제 JSON 모두 네트워크를 먼저 쓰고, 끊겼을 때만 저장본을 보여 준다.
// 음성(MP3)은 다루지 않는다: iOS의 구간 요청(Range)과 충돌하기 때문이다.
const SHELL = 'shell-v1';
const DATA = 'data-v1';
const SHELL_FILES = [
  './', './index.html', './config.js', './app.js', './quiz.js', './talk.js',
  './manifest.json', './icons/icon-192.png', './icons/favicon-32.png'
];
const CDN_HOSTS = ['cdn.tailwindcss.com', 'fonts.googleapis.com', 'fonts.gstatic.com'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => ![SHELL, DATA].includes(k)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

async function networkFirst(request, cacheName, options) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request, options);
    if (response.ok || response.type === 'opaque') await cache.put(request, response.clone());
    return response;
  } catch (error) {
    const saved = await cache.match(request, { ignoreSearch: request.mode === 'navigate' });
    if (saved) return saved;
    throw error;
  }
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.pathname.endsWith('.mp3')) return;
  if (url.origin === location.origin) {
    const isData = /\/(data|\.dry-run)\/.*\.json$/.test(url.pathname);
    event.respondWith(isData ? networkFirst(request, DATA, { cache: 'no-store' }) : networkFirst(request, SHELL));
  } else if (CDN_HOSTS.includes(url.hostname)) {
    event.respondWith(networkFirst(request, SHELL));
  }
});
