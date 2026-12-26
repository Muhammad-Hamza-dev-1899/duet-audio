const key='duet-local-v2';
const base=new URL('./',self.location.href);
const files=['./','index.html','app.js','style.css','duet.svg','listen.svg','icon-192.png','icon-512.png','app.webmanifest'];
self.addEventListener('install',e=>e.waitUntil(caches.open(key).then(cache=>cache.addAll(files))));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{
 if(e.request.method==='GET'&&files.some(file=>new URL(file,base).href===e.request.url)){
   e.respondWith(caches.open(key).then(async cache=>await cache.match(e.request)||fetch(e.request)));
 }
});
