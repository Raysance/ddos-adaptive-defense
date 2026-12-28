// TShark frames 1–27, evidence/2026-11-12-environment-check; independent Ubuntu health check, Dec 28.
;(() => {
const evidence = {
  "pcap": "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",
  "logs": [
    [
      "top - 18:26:47 up 1 min,  2 users,  load average: 0.92, 0.38, 0.14\nTasks: 130 total,   1 running, 129 sleeping,   0 stopped,   0 zombie\n%Cpu(s):  0.4 us,  1.3 sy,  0.0 ni, 98.3 id,  0.0 wa,  0.0 hi,  0.0 si,  0.0 st \nMiB Mem :   2947.3 total,   2172.8 free,    404.0 used,    451.6 buff/cache     \nMiB Swap:      0.0 total,      0.0 free,      0.0 used.   2543.2 avail Mem",
      "table inet d9 {\n\tset blacklist {\n\t\ttype ipv4_addr\n\t\ttimeout 1m\n\t}\n}\nHTTP=200 curl_exit=0 drops=0"
    ],
    [
      "top - 18:26:51 up 1 min,  2 users,  load average: 0.85, 0.37, 0.13\nTasks: 126 total,   1 running, 125 sleeping,   0 stopped,   0 zombie\n%Cpu(s):  0.4 us,  0.4 sy,  0.0 ni, 99.1 id,  0.0 wa,  0.0 hi,  0.0 si,  0.0 st \nMiB Mem :   2947.3 total,   2173.4 free,    403.4 used,    451.7 buff/cache     \nMiB Swap:      0.0 total,      0.0 free,      0.0 used.   2543.9 avail Mem",
      "table inet d9 {\n\tset blacklist {\n\t\ttype ipv4_addr\n\t\ttimeout 1m\n\t\telements = { 10.99.0.10 expires 57s48ms }\n\t}\n}\nHTTP=000 curl_exit=28 drops=2"
    ],
    [
      "top - 18:27:54 up 2 min,  2 users,  load average: 0.43, 0.33, 0.13\nTasks: 126 total,   1 running, 125 sleeping,   0 stopped,   0 zombie\n%Cpu(s):  0.4 us,  0.4 sy,  0.0 ni, 99.1 id,  0.0 wa,  0.0 hi,  0.0 si,  0.0 st \nMiB Mem :   2947.3 total,   2177.2 free,    399.3 used,    452.1 buff/cache     \nMiB Swap:      0.0 total,      0.0 free,      0.0 used.   2547.9 avail Mem",
      "table inet d9 {\n\tset blacklist {\n\t\ttype ipv4_addr\n\t\ttimeout 1m\n\t}\n}\nHTTP=200 curl_exit=0 drops=2"
    ]
  ]
};
const panel=$('labPanel'), content=$('labContent'), tabs=[...$('labTabs').children];
let resume=false, timer, generation=0;
const phases=['封禁前','封禁中','解封后'];
function trace(i) {
  const blocked=i===1, color=blocked?'var(--red)':'var(--teal)';
  const frames=[[1,2,3,4,6],[15],[16,17,18,19,23]][i];
  const messages=['SYN','SYN + ACK','ACK','GET /health','HTTP 200'];
  return `<section style="--tone:${color}"><h3>${phases[i]}<strong>${blocked?'超时':'200 OK'}</strong></h3>
  <svg viewBox="0 0 300 258" aria-label="${phases[i]} TCP 与 HTTP 关键帧">
  <text x="43" y="23">客户端</text><text x="257" y="23">服务器</text>
  <path d="M43 36V250 M257 36V250" stroke="#b6cdd2" stroke-dasharray="4 4"/>
  ${frames.map((f,j)=>{const back=j===1||j===4;
  return `<g class="packet" style="animation-delay:${j*.34}s">
    <text x="150" y="${57+j*43}">#${f}　${messages[j]}</text>
    <g transform="translate(${back?300:0} ${68+j*43}) scale(${back?-1:1} 1)" fill="${color}">
    <circle cx="43" r="3.7"/><path d="M43 0H248" stroke="${color}" stroke-width="2"/><path d="M257 0l-11 -5v10Z"/></g></g>`}).join('')}
  ${blocked?'<g class="packet" style="animation-delay:.5s"><path d="M257 112H43" stroke="#b6cdd2" stroke-dasharray="4 6"/><text x="150" y="152" style="fill:var(--red)">未收到 SYN + ACK</text></g>':''}</svg></section>`;
}
function packets(){
  content.innerHTML=`<div class="labNote">2026.11.12　·　10.99.0.10 → 10.99.0.30　·　健康检查关键帧<button class="minor">重播</button></div>
  <div class="labGrid">${phases.map((_,i)=>trace(i)).join('')}</div>
  <div class="labNote">TShark 解码　·　帧号对应原始抓包，动画按事件顺序播放<a download="health-check.pcap" href="data:application/octet-stream;base64,${evidence.pcap}">下载 PCAP ↗</a></div>`;
  content.querySelector('button').onclick=packets;
}
function records(){
  content.innerHTML='<div class="labNote">2026.12.28　·　独立健康检查　·　测试阈值 3 次 / 60 秒</div><div class="labGrid">'+
    evidence.logs.map(([top,nft],i)=>`<section><h3>${phases[i]}<strong>${top.slice(6,14)}</strong></h3>
    <dl>${[['CPU 使用率',(100-parseFloat(top.match(/([\d.]+) id/)[1])).toFixed(1)+'%'],['内存占用',top.match(/([\d.]+) used/)[1]+' MiB'],['累计丢包',nft.match(/drops=(\d+)/)[1]],['HTTP',i===1?'超时':'200 OK']].map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>
    <button class="minor">终端记录</button></section>`).join('')+'</div><pre></pre>';
  const buttons=[...content.querySelectorAll('button')];
  buttons.forEach((b,i)=>b.onclick=()=>{
    buttons.forEach(x=>x.setAttribute('aria-pressed',x===b));
    content.querySelector('pre').textContent=evidence.logs[i].join('\n\n');
  });
  buttons[1].click();
}
function live(id){
  if(location.hostname!=='127.0.0.1'){
    content.innerHTML='<p class="labNote">双击「启动演示.command」连接本地 Ubuntu。</p>';return;
  }
  content.innerHTML='<div class="labNote" role="status">连接 Ubuntu…</div><div class="labGrid"></div>';
  const status=content.firstChild, grid=content.lastChild, history=[];
  async function tick(){
    if(id!==generation)return;
    try {
      const data=await (await fetch('/status',{cache:'no-store'})).json();
      if(id!==generation)return;
      if(!data.ok) throw Error();
      history.push(data); if(history.length>60)history.shift();
      status.textContent='Ubuntu　·　'+new Date().toLocaleTimeString()+'　·　'+(data.drops===null?'d9 防火墙计数不可用':'d9-server　·　累计丢包');
      grid.innerHTML=['CPU 使用率','内存使用率','黑名单丢包'].map((name,i)=>{
        const key=['cpu','memory','drops'][i], values=history.map(x=>x[key]);
        const limit=i===2?Math.max(1,...values):100;
        const line=values.map((v,n)=>v==null?'':(n&&values[n-1]!=null?'L':'M')+(10+n*4.7)+' '+(160-145*v/limit)).join(' ');
        return `<section><h3>${name}<strong>${data[key]==null?'—':data[key]+(i===2?' 包':'%')}</strong></h3>
        <svg viewBox="0 0 300 180"><path d="M10 15H290M10 87H290M10 160H290" stroke="#dbe7eb"/><path d="${line}" fill="none" stroke="var(--teal)" stroke-width="2.5"/></svg></section>`;
      }).join('');
      let extra=content.querySelector('dl');
      if(!extra){extra=document.createElement('dl');content.append(extra)}
      extra.innerHTML=data.drops===null?'':[['SYN 限速',data.syn],['UDP 限速',data.udp],['协议过滤',data.invalid]].map(([k,v])=>`<div><dt>${k}</dt><dd>${v??'—'} 包</dd></div>`).join('');
    }catch{
      if(id!==generation)return;
      status.textContent='未连接 Ubuntu，正在重试。请确认 Multipass 虚拟机已启动。';
      grid.replaceChildren();content.querySelector('dl')?.remove();history.length=0;
    }
    timer=setTimeout(tick,2000);
  }
  tick();
}
tabs.forEach((b,i)=>b.onclick=()=>{
  clearTimeout(timer);
  tabs.forEach(x=>x.setAttribute('aria-pressed',x===b));
  [packets,records,live][i](++generation);
});
$('labOpen').onclick=()=>{
  resume=S.play; setPlay(false); settingsOpen(false); hideTip();
  panel.showModal(); tabs[0].click();
};
$('labClose').innerHTML=icon('close');
$('labClose').onclick=()=>panel.close();
panel.onclose=()=>{generation++; clearTimeout(timer); if(resume)setPlay(true)};
})();
