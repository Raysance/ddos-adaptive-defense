/* Sankey geometry: @plotly/d3-sankey, also used by Plotly.js.
 * Reference: https://plotly.com/python/sankey-diagram/
 * Only aggregate policy-to-outcome flows are drawn, never invented
 * transitions between individual manual and Q outcomes.
 */
const fs = require('fs');
const d3 = require('@plotly/d3-sankey');
const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const manual = '#636EFA', q = '#00A982';
let svg = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1800" height="1030" viewBox="0 0 1800 1030">
<rect width="1800" height="1030" fill="white"/>
<g font-family="Arial,Helvetica,sans-serif" fill="#263238">`;
const text = (x,y,value,size=18,extra='') => `<text x="${x}" y="${y}" font-size="${size}" ${extra}>${esc(value)}</text>`;
svg += `<circle cx="50" cy="29" r="5" fill="${manual}"/>` + text(64,35,'MLP + manual risk tiers',17);
svg += `<circle cx="297" cy="29" r="5" fill="${q}"/>` + text(311,35,'MLP + Q-learning',17);
svg += text(822,35,'Same arrivals · per 1,000 normal attempts',15,'text-anchor="end" fill="#66747D"');
input.protocols.forEach((p,i) => {
  const top = 65+i*310;
  svg += `<g transform="translate(36,${top})">`;
  svg += text(0,24,String.fromCharCode(97+i),20,'font-weight="bold"');
  svg += text(28,24,p.protocol.toUpperCase(),24,'font-weight="bold"');
  svg += text(785,24,`${p.failure_reduction.toFixed(1)}% fewer failures`,24,`text-anchor="end" fill="${q}" font-weight="bold"`);
  const names = ['Completed','Rate-limited','Capacity failure'];
  const nodes = [{id:'manual'}, {id:'q'}, ...names.map((n,k)=>({id:'out'+k}))];
  const links=[];
  for(let k=0;k<3;k++) {
    links.push({source:'manual',target:'out'+k,value:p.manual[k],policy:'manual'});
    links.push({source:'q',target:'out'+k,value:p.q[k],policy:'q'});
  }
  const graph = d3.sankey().nodeId(n=>n.id).nodeSort(null).nodeWidth(12)
    .nodePadding(34).extent([[130,53],[575,255]]).iterations(32)({nodes,links});
  for(const link of graph.links) {
    svg += `<path d="${d3.sankeyLinkHorizontal()(link)}" fill="none" stroke="${link.policy==='manual'?manual:q}" stroke-opacity=".36" stroke-width="${link.width}"/>`;
  }
  for(const n of graph.nodes) {
    const fill = n.id==='manual'?manual:n.id==='q'?q:'#94A2AE';
    svg += `<rect x="${n.x0}" y="${n.y0}" width="${n.x1-n.x0}" height="${n.y1-n.y0}" fill="${fill}"/>`;
    const cy = (n.y0+n.y1)/2;
    if(n.id==='manual'||n.id==='q') {
      const isManual=n.id==='manual';
      svg += text(n.x0-12,cy-4,isManual?'Manual':'Q-learning',18,'text-anchor="end" font-weight="bold"');
      svg += text(n.x0-12,cy+19,'1,000 attempts',14,'text-anchor="end" fill="#66747D"');
    } else {
      const k=Number(n.id.slice(3));
      svg += text(n.x1+14,cy-4,names[k],17,'font-weight="bold"');
      svg += `<text x="${n.x1+14}" y="${cy+18}" font-size="17"><tspan fill="${manual}">${(p.manual[k]/10).toFixed(2)}%</tspan><tspan fill="#66747D"> → </tspan><tspan fill="${q}">${(p.q[k]/10).toFixed(2)}%</tspan></text>`;
    }
  }
  if(i<2) svg += '<line x1="0" x2="785" y1="291" y2="291" stroke="#E4E8EB" stroke-width="1"/>';
  svg += '</g>';
});
svg += text(905,72,'d',20,'font-weight="bold"') + text(935,72,'Paired outcomes',24,'font-weight="bold"');
svg += text(1744,72,'54 protocol episodes',17,'text-anchor="end" fill="#66747D"');
svg += text(925,985,`${input.improved} improved`,24,`fill="${q}" font-weight="bold"`);
svg += text(1140,985,`${input.tied} unchanged`,21,'fill="#66747D"');
svg += text(1370,985,`${input.worse} worse`,21,'fill="#66747D"');
svg += '</g><!-- JOINT_PLOT --></svg>';
fs.writeFileSync(process.argv[3],svg);
