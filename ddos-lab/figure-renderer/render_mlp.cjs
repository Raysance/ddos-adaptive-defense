/* Static confusion-flow geometry uses Plotly.js's @plotly/d3-sankey engine.
 * All links contain observed test-window counts, never fabricated samples.
 */
const fs = require('fs');
const d3 = require('@plotly/d3-sankey');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
const normal='#1f77b4',attack='#ff7f0e';
const protocolColors={http:'#636EFA',syn:'#00A982',udp:'#EF553B'};
const text=(x,y,s,size=18,extra='')=>`<text x="${x}" y="${y}" font-size="${size}" ${extra}>${esc(s)}</text>`;
let svg=`<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="2100" height="980" viewBox="0 0 2100 980"><rect width="2100" height="980" fill="white"/><g font-family="Arial,Helvetica,sans-serif" fill="#263238">`;
svg += text(35,28,'Frozen MLPs · held-out test windows',17,'fill="#66747D"');
svg += text(2060,28,'Headline comparison: best recall at ≤5% false-positive budget',17,'text-anchor="end" fill="#66747D"');
data.forEach((p,i)=>{
  const x=35+700*i;
  const protocolColor=protocolColors[p.protocol];
  svg+=`<g transform="translate(${x},0)">`;
  svg+=text(0,78,String.fromCharCode(97+i),21,'font-weight="bold"');
  svg+=text(28,78,p.protocol.toUpperCase(),30,`font-weight="bold" fill="${protocolColor}"`);
  svg+=text(420,76,`${(100*p.budget5.mlp_recall).toFixed(1)}%`,30,`text-anchor="end" font-weight="bold" fill="${protocolColor}"`);
  svg+=text(465,76,'vs.',19,'text-anchor="middle" fill="#7B858E"');
  svg+=text(630,76,`${(100*p.budget5.rule_recall).toFixed(1)}%`,30,`text-anchor="end" font-weight="bold" fill="${protocolColor}"`);
  svg+=text(420,103,'MLP',15,'text-anchor="end" fill="#66747D"');
  svg+=text(630,103,'Rate-only rule',15,'text-anchor="end" fill="#66747D"');
  svg+=text(0,144,'Classification at score ≥ 0.5',20,'font-weight="bold"');
  const c=p.confusion;
  const nodes=[{id:'normal'},{id:'attack'},{id:'pred_normal'},{id:'pred_attack'}];
  const links=[{source:'normal',target:'pred_normal',value:c.tn},
               {source:'normal',target:'pred_attack',value:c.fp},
               {source:'attack',target:'pred_normal',value:c.fn},
               {source:'attack',target:'pred_attack',value:c.tp}];
  const g=d3.sankey().nodeId(n=>n.id).nodeSort(null).nodeWidth(11).nodePadding(35)
             .extent([[102,176],[409,352]]).iterations(32)({nodes,links});
  for(const l of g.links) if(l.value>0)svg+=`<path d="${d3.sankeyLinkHorizontal()(l)}" fill="none" stroke="${l.source.id==='normal'?normal:attack}" stroke-opacity=".38" stroke-width="${l.width}"/>`;
  for(const n of g.nodes){
    const cy=(n.y0+n.y1)/2;
    const fill=n.id==='normal'?normal:n.id==='attack'?attack:'#9AA8B3';
    svg+=`<rect x="${n.x0}" y="${n.y0}" width="${n.x1-n.x0}" height="${n.y1-n.y0}" fill="${fill}"/>`;
    if(n.id==='normal'||n.id==='attack'){
      const isNormal=n.id==='normal';
      svg+=text(n.x0-12,cy-2,isNormal?'Normal':'Attack',18,'text-anchor="end" font-weight="bold"');
      svg+=text(n.x0-12,cy+21,`n = ${isNormal?c.tn+c.fp:c.fn+c.tp}`,15,'text-anchor="end" fill="#66747D"');
    }else{
      const isNormal=n.id==='pred_normal';
      svg+=text(n.x1+14,cy-5,isNormal?'Predicted normal':'Predicted attack',18,'font-weight="bold"');
      svg+=`<text x="${n.x1+14}" y="${cy+19}" font-size="16"><tspan fill="${normal}">${isNormal?c.tn:c.fp} normal</tspan><tspan fill="#66747D"> + </tspan><tspan fill="${attack}">${isNormal?c.fn:c.tp} attack</tspan></text>`;
    }
  }
  svg+=text(0,391,`Recall ${(p.recall*100).toFixed(1)}% · false alarms ${(p.fpr*100).toFixed(1)}%`,18,'fill="#4F626F"');
  svg+='</g>';
  if(i<2)svg+=`<line x1="${x+665}" x2="${x+665}" y1="122" y2="401" stroke="#E5E9EC"/>`;
});
svg+=text(35,446,'d  Detection trade-off · all three protocols',22,'font-weight="bold"');
svg+=text(2060,446,'Colour = protocol · solid = MLP · dashed = rate-only rule',17,'text-anchor="end" fill="#66747D"');
svg+=text(35,970,'Flows: blue = normal, orange = attack.   Curves: complete 0–100% axes.',16,'fill="#66747D"');
svg+=text(2060,970,'Frozen v4 test data · no model or threshold changes',16,'text-anchor="end" fill="#66747D"');
svg+='</g><!-- PLOTS --></svg>';
fs.writeFileSync(process.argv[3],svg);
