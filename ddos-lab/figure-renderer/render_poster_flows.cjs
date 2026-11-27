/* Poster typesetting only: same normalized archived counts, Plotly's Sankey engine. */
const fs = require('fs');
const d3 = require('@plotly/d3-sankey');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const colors = {manual:'#636EFA', q:'#00A982'};
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const t = (x,y,s,size=19,more='') => `<text x="${x}" y="${y}" font-size="${size}" ${more}>${esc(s)}</text>`;
let svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="700" viewBox="0 0 1200 700"><rect width="1200" height="700" fill="white"/><g font-family="DejaVu Sans,Arial,sans-serif" fill="#263238">';
svg += t(0,27,'Normal traffic',25,'font-weight="bold"') + t(626,27,'Attack traffic',25,'font-weight="bold"');
data.protocols.forEach((p,i) => {
  for (const [kind,x] of [['normal',0],['attack',626]]) {
    const y=48+216*i;
    const normal=kind==='normal';
    const values=p[kind];
    const names=normal?['Completed','Limited','Capacity fail']:['Blocked','Passed limiter'];
    svg += `<g transform="translate(${x},${y})">`;
    svg += t(0,24,p.protocol.toUpperCase(),23,'font-weight="bold"');
    const nodes=[{id:'manual'},{id:'q'},...names.map((_,k)=>({id:'out'+k}))];
    const links=[];
    for(let k=0;k<names.length;k++) for(const policy of ['manual','q'])
      links.push({source:policy,target:'out'+k,value:values[policy][k],policy});
    const graph=d3.sankey().nodeId(n=>n.id).nodeSort(null).nodeWidth(10).nodePadding(normal?42:35)
      .extent([[70,43],[330,190]]).iterations(32)({nodes,links});
    for(const link of graph.links)
      svg += `<path d="${d3.sankeyLinkHorizontal()(link)}" fill="none" stroke="${colors[link.policy]}" stroke-opacity=".38" stroke-width="${link.width}"/>`;
    for(const n of graph.nodes) {
      svg += `<rect x="${n.x0}" y="${n.y0}" width="${n.x1-n.x0}" height="${n.y1-n.y0}" fill="${colors[n.id]||'#94A2AE'}"/>`;
      const cy=(n.y0+n.y1)/2;
      if(n.id==='manual'||n.id==='q') {
        svg += t(n.x0-9,cy+6,n.id==='manual'?'No Q':'Q',19,'text-anchor="end"');
      } else {
        const k=Number(n.id.slice(3));
        svg += t(n.x1+12,cy-3,names[k],19,'font-weight="bold"');
        const vx=n.x1+12,vy=cy+20;
        svg += t(vx,vy,`${(values.manual[k]/10).toFixed(2)}%`,19,`fill="${colors.manual}"`);
        svg += `<path d="M ${vx+84} ${vy-6} H ${vx+102} M ${vx+97} ${vy-11} L ${vx+102} ${vy-6} L ${vx+97} ${vy-1}" stroke="#65767F" stroke-width="1.2" fill="none"/>`;
        svg += t(vx+111,vy,`${(values.q[k]/10).toFixed(2)}%`,19,`fill="${colors.q}"`);
      }
    }
    svg += '</g>';
  }
  if(i<2) svg += `<line x1="0" x2="1200" y1="${268+216*i}" y2="${268+216*i}" stroke="#E3E8EC"/>`;
});
svg += '</g></svg>';
fs.writeFileSync(process.argv[3], svg+'\n');
