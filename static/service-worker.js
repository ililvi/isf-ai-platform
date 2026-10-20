
// ISF PWA Service Worker
// 로그인 정보와 AI 대화는 캐시하지 않습니다.

self.addEventListener("install", () => {
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(self.clients.claim());
});
