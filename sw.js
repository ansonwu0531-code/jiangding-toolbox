// 將鼎工具箱 offline cache. Page itself: network first (always newest when online), cache when offline.
// Other files: cache first, refreshed in the background.
const V='jd-v11';
const SHELL=['./','./index.html','./logo.png','./icon.png','./icon-192.png','./icon-512.png','./manifest.json','./lib/html2canvas.min.js','./lib/jspdf.umd.min.js'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(V).then(c=>c.addAll(SHELL.map(u=>new Request(u,{cache:'reload'})))).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==V).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{
  const q=e.request;if(q.method!=='GET')return;
  const page=q.mode==='navigate'||/\/(index\.html)?$/.test(new URL(q.url).pathname);
  if(page){e.respondWith(caches.open(V).then(async c=>{try{const r=await fetch(q,{cache:'no-store'});if(r&&r.ok)c.put('./index.html',r.clone());return r}catch(x){return (await c.match('./index.html'))||(await c.match(q,{ignoreSearch:true}))||Response.error()}}));return}
  e.respondWith(caches.open(V).then(async c=>{
    const hit=await c.match(q,{ignoreSearch:true});
    const net=fetch(q).then(r=>{if(r&&(r.ok||r.type==='opaque'))c.put(q,r.clone());return r}).catch(()=>hit);
    return hit||net;
  }));
});
