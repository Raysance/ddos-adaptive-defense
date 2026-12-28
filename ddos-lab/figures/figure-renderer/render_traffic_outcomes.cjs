/* Reuse the Plotly.js Sankey layout engine for actual aggregated replay counts. */
const fs = require('fs');
const d3 = require('@plotly/d3-sankey');
const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const manual = '#636EFA', learned = '#00A982', muted = '#66747D';
const text = (x,y,value,size=18,extra='') => `<text x="${x}" y="${y}" font-size="${size}" ${extra}>${esc(value)}</text>`;
let svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1800" height="1205" viewBox="0 0 1800 1205">
<rect width="1800" height="1205" fill="white"/>
<g font-family="Arial,Helvetica,sans-serif" fill="#263238">`;
svg += text(44,43,'Traffic outcomes with and without Q-learning',30,'font-weight="bold"');
svg += `<circle cx="50" cy="77" r="5" fill="${manual}"/>` + text(65,83,'Without Q: MLP + manual tiers',18);
svg += `<circle cx="405" cy="77" r="5" fill="${learned}"/>` + text(420,83,'With Q: same MLP + learned policy',18);
svg += text(44,134,'Normal traffic',24,'font-weight="bold"');
svg += text(292,134,'per 1,000 normal attempts',17,`fill="${muted}"`);
svg += text(940,134,'Attack traffic',24,'font-weight="bold"');
svg += text(1170,134,'per 1,000 attack work units',17,`fill="${muted}"`);

function draw(p, kind, x, top) {
  const normal = kind === 'normal';
  const values = p[kind];
  const names = normal ? ['Completed','Rate-limited','Capacity failure'] : ['Blocked by limiter','Passed limiter'];
  let out = `<g transform="translate(${x},${top})">`;
  out += text(0,24,p.protocol.toUpperCase(),23,'font-weight="bold"');
  if(normal) {
    out += text(800,24,`${p.normal_failure_reduction_pct.toFixed(1)}% fewer failures`,23,
      `text-anchor="end" fill="${learned}" font-weight="bold"`);
  } else {
    const delta = p.attack_admitted_delta_pp;
    out += text(800,24,`Admitted ${delta>=0?'+':''}${delta.toFixed(2)} pp`,23,
      `text-anchor="end" fill="${delta>0?'#BA752A':learned}" font-weight="bold"`);
  }
  out += text(0,48,normal ? `N = ${p.normal_attempts.toLocaleString('en-US')} attempts` : p.attack_unit,14,`fill="${muted}"`);
  const nodes = [{id:'manual'}, {id:'q'}, ...names.map((n,k)=>({id:'out'+k}))];
  const links=[];
  for(let k=0;k<names.length;k++) {
    links.push({source:'manual',target:'out'+k,value:values.manual[k],policy:'manual'});
    links.push({source:'q',target:'out'+k,value:values.q[k],policy:'q'});
  }
  const graph = d3.sankey().nodeId(n=>n.id).nodeSort(null).nodeWidth(12)
    .nodePadding(normal?34:40).extent([[130,73],[570,272]]).iterations(32)({nodes,links});
  for(const link of graph.links) {
    out += `<path d="${d3.sankeyLinkHorizontal()(link)}" fill="none" stroke="${link.policy==='manual'?manual:learned}" stroke-opacity=".36" stroke-width="${link.width}"/>`;
  }
  for(const n of graph.nodes) {
    const color=n.id==='manual'?manual:n.id==='q'?learned:'#94A2AE';
    out += `<rect x="${n.x0}" y="${n.y0}" width="${n.x1-n.x0}" height="${n.y1-n.y0}" fill="${color}"/>`;
    const cy=(n.y0+n.y1)/2;
    if(n.id==='manual'||n.id==='q') {
      out += text(n.x0-13,cy-3,n.id==='manual'?'Without Q':'With Q',17,'text-anchor="end" font-weight="bold"');
      out += text(n.x0-13,cy+19,normal?'1,000 attempts':'1,000 units',14,`text-anchor="end" fill="${muted}"`);
    } else {
      const k=Number(n.id.slice(3));
      out += text(n.x1+13,cy-3,names[k],17,'font-weight="bold"');
      out += `<text x="${n.x1+13}" y="${cy+19}" font-size="17"><tspan fill="${manual}">${(values.manual[k]/10).toFixed(2)}%</tspan><tspan fill="${muted}"> → </tspan><tspan fill="${learned}">${(values.q[k]/10).toFixed(2)}%</tspan></text>`;
    }
  }
  return out+'</g>';
}
input.protocols.forEach((p,i)=>{
  const y=165+i*312;
  svg += draw(p,'normal',44,y)+draw(p,'attack',940,y);
  if(i<2) svg += `<line x1="44" x2="1740" y1="${y+299}" y2="${y+299}" stroke="#E4E8EB"/>`;
});
svg += '<line x1="897" x2="897" y1="113" y2="1104" stroke="#E4E8EB"/>';
svg += text(44,1147,'Same arrivals, MLP scores, server capacity and quota levels. Offline queue replay of frozen 180-second captures.',16,`fill="${muted}"`);
svg += text(44,1176,'Each traffic class and policy is normalized separately. Passing the limiter does not mean a successful attack.',16,`fill="${muted}"`);
svg += '</g></svg>';
fs.writeFileSync(process.argv[3],svg);
