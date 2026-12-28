/* Same archived counts and Plotly Sankey engine, sized for A0 print labels. */
const fs = require('fs');
const d3 = require('@plotly/d3-sankey');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const colors = {manual:'#636EFA', q:'#00A982'};
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const t = (x,y,s,size=28,more='') => `<text x="${x}" y="${y}" font-size="${size}" ${more}>${esc(s)}</text>`;
let svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="850" viewBox="0 0 1200 850"><rect width="1200" height="850" fill="white"/><g font-family="DejaVu Sans,Arial,sans-serif" fill="#263238">';
svg += t(0,33,'Normal traffic',32,'font-weight="bold"') + t(626,33,'Attack traffic',32,'font-weight="bold"');
data.protocols.forEach((p,i) => {
  for (const [kind,x] of [['normal',0],['attack',626]]) {
    const y=54+266*i;
    const normal=kind==='normal';
    const values=p[kind];
    const names=normal?['Completed','Limited','Capacity fail']:['Blocked','Passed limiter'];
    svg += `<g transform="translate(${x},${y})">` + t(0,26,p.protocol.toUpperCase(),30,'font-weight="bold"');
    const nodes=[{id:'manual'},{id:'q'},...names.map((_,k)=>({id:'out'+k}))];
    const links=[];
    for(let k=0;k<names.length;k++) for(const policy of ['manual','q'])
      links.push({source:policy,target:'out'+k,value:values[policy][k],policy});
    const graph=d3.sankey().nodeId(n=>n.id).nodeSort(null).nodeWidth(10).nodePadding(normal?64:45)
      .extent([[90,50],[270,232]]).iterations(32)({nodes,links});
    for(const link of graph.links)
      svg += `<path d="${d3.sankeyLinkHorizontal()(link)}" fill="none" stroke="${colors[link.policy]}" stroke-opacity=".38" stroke-width="${link.width}"/>`;
    for(const n of graph.nodes) {
      svg += `<rect x="${n.x0}" y="${n.y0}" width="${n.x1-n.x0}" height="${n.y1-n.y0}" fill="${colors[n.id]||'#94A2AE'}"/>`;
      const cy=(n.y0+n.y1)/2;
      if(n.id==='manual'||n.id==='q') {
        svg += t(n.x0-10,cy+9,n.id==='manual'?'No Q':'Q',28,'text-anchor="end"');
      } else {
        const k=Number(n.id.slice(3));
        svg += t(n.x1+13,cy-5,names[k],28,'font-weight="bold"');
        const vx=n.x1+13,vy=cy+26;
        svg += t(vx,vy,`${(values.manual[k]/10).toFixed(2)}%`,28,`fill="${colors.manual}"`);
        svg += `<path d="M ${vx+105} ${vy-8} H ${vx+126} M ${vx+120} ${vy-14} L ${vx+126} ${vy-8} L ${vx+120} ${vy-2}" stroke="#65767F" stroke-width="1.5" fill="none"/>`;
        svg += t(vx+136,vy,`${(values.q[k]/10).toFixed(2)}%`,28,`fill="${colors.q}"`);
      }
    }
    svg += '</g>';
  }
  if(i<2) svg += `<line x1="0" x2="1200" y1="${316+266*i}" y2="${316+266*i}" stroke="#E3E8EC"/>`;
});
svg += '</g></svg>';
fs.writeFileSync(process.argv[3], svg+'\n');
