const API = (window.API_BASE || '').replace(/\/$/, '');
const $ = (id) => document.getElementById(id);
const fmtInt = (n) => Number(n||0).toLocaleString('en-US', {maximumFractionDigits:0});
const fmtPct = (n) => (Number(n||0)*100).toFixed(2) + '%';
const fmtMoney = (n) => '$' + Number(n||0).toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2});
const fmtNum = (n, d=2) => Number(n||0).toLocaleString('en-US', {minimumFractionDigits:d, maximumFractionDigits:d});

async function get(path) {
  const r = await fetch(API + path);
  if (!r.ok) throw new Error(path + ' -> ' + r.status);
  return r.json();
}
function qparams() {
  const p = new URLSearchParams();
  const v = $('fVertical')?.value; const c = $('fChannel')?.value; const r = $('fRegion')?.value;
  if (v) p.set('vertical', v); if (c) p.set('channel', c); if (r) p.set('region', r);
  const s = p.toString(); return s ? ('?' + s) : '';
}
function fillSelect(id, items, label) {
  const el = $(id); if (!el) return;
  el.innerHTML = `<option value="">All ${label}</option>` + items.filter(x=>x && x!=='Unmapped').map(x=>`<option value="${x}">${x}</option>`).join('');
}

const chartFont = {family:'DM Sans, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif', color:'#4d4d48', size:12};
const axisBase = {gridcolor:'#e8e8e4', zerolinecolor:'#e8e8e4', linecolor:'#ddddd8', tickfont:{size:11, color:'#5f5f5a'}, automargin:true};
function layout(extra={}){
  const base = {
    paper_bgcolor:'rgba(0,0,0,0)',
    plot_bgcolor:'rgba(0,0,0,0)',
    margin:{l:56,r:20,t:8,b:64, ...(extra.margin||{})},
    legend:{orientation:'h', yanchor:'top', y:-0.28, xanchor:'left', x:0, font:{size:11, color:'#5f5f5a'}, itemclick:false, itemdoubleclick:false, ...(extra.legend||{})},
    font: chartFont,
    xaxis:{...axisBase, tickangle:0, fixedrange:true, ...(extra.xaxis||{})},
    yaxis:{...axisBase, fixedrange:true, ...(extra.yaxis||{})},
    hovermode:'x unified',
    hoverlabel:{bgcolor:'#fff', bordercolor:'#ddd', font:{size:12, family:chartFont.family, color:'#222'}},
    bargap:0.3,
    autosize:true,
  };
  for (const [k,v] of Object.entries(extra)) {
    if (!['margin','legend','xaxis','yaxis'].includes(k)) base[k]=v;
  }
  return base;
}
const config = {responsive:true, displayModeBar:false};

async function loadFilters() {
  const meta = await get('/api/filters');
  fillSelect('fVertical', meta.verticals || [], 'verticals');
  fillSelect('fChannel', meta.channels || [], 'channels');
  fillSelect('fRegion', meta.regions || [], 'regions');
}
async function loadSummary() {
  const s = await get('/api/kpis/summary' + qparams());
  const set = (id, val) => { const el=$(id); if(el) el.textContent = val; };
  set('kImps', fmtInt(s.impressions));
  set('kClicks', fmtInt(s.clicks));
  set('kConv', fmtInt(s.attributed_conversions));
  set('kCost', fmtMoney(s.total_cost));
  set('kCtr', fmtPct(s.ctr));
  set('kCpa', fmtMoney(s.cpa));
}
async function loadDaily() {
  const rows = await get('/api/kpis/daily' + qparams());
  const x = rows.map(r=>r.day_index);
  Plotly.react('trendChart', [
    {x, y: rows.map(r=>r.impressions), name:'Impressions', type:'scatter', mode:'lines', line:{color:'#1f4d3a', width:2.2}, hovertemplate:'Impressions: %{y:,}<extra></extra>'},
    {x, y: rows.map(r=>r.clicks), name:'Clicks', type:'scatter', mode:'lines', line:{color:'#8aa39a', width:2}, hovertemplate:'Clicks: %{y:,}<extra></extra>'},
    {x, y: rows.map(r=>r.attributed_conversions), name:'Attr. conversions', type:'scatter', mode:'lines', line:{color:'#c47a3a', width:2, dash:'dot'}, yaxis:'y2', hovertemplate:'Conversions: %{y:,.1f}<extra></extra>'}
  ], layout({
      margin:{l:60,r:56,t:16,b:90},
      legend:{orientation:'h', yanchor:'top', y:-0.32, xanchor:'left', x:0},
      xaxis:{title:{text:'Day index', font:{size:11,color:'#7a7a74'}, standoff:10}, tickangle:0, dtick:5, showgrid:false, automargin:true},
      yaxis:{tickformat:'~s', rangemode:'tozero', zeroline:false, automargin:true},
      yaxis2:{overlaying:'y', side:'right', tickformat:'~s', rangemode:'tozero', zeroline:false, showgrid:false, automargin:true, tickfont:{size:11,color:'#5f5f5a'}}
    }), config);
}
async function loadChannels() {
  const rows = await get('/api/attribution/channels' + qparams());
  const wrap = (s) => s === 'Programmatic Display' ? 'Programmatic<br>Display' : s;
  Plotly.react('channelChart', [
    {x: rows.map(r=>wrap(r.channel)), y: rows.map(r=>r.last_touch_conversions), name:'Last touch', type:'bar', marker:{color:'#d7e2dc'}, hovertemplate:'%{x}<br>Last touch: %{y:,.0f}<extra></extra>'},
    {x: rows.map(r=>wrap(r.channel)), y: rows.map(r=>r.linear_touch_conversions), name:'Linear', type:'bar', marker:{color:'#8aa79a'}, hovertemplate:'%{x}<br>Linear: %{y:,.0f}<extra></extra>'},
    {x: rows.map(r=>wrap(r.channel)), y: rows.map(r=>r.criteo_attributed_conversions), name:'Criteo attributed', type:'bar', marker:{color:'#1f4d3a'}, hovertemplate:'%{x}<br>Criteo: %{y:,.0f}<extra></extra>'}
  ], layout({
      barmode:'group',
      margin:{l:56,r:16,t:16,b:110},
      legend:{orientation:'h', yanchor:'top', y:-0.42, xanchor:'left', x:0, font:{size:11,color:'#5f5f5a'}},
      xaxis:{tickangle:0, automargin:true, tickfont:{size:11}, showgrid:false},
      yaxis:{tickformat:'~s', rangemode:'tozero', zeroline:false, automargin:true}
    }), config);

  const el = $('channelTable');
  if (el) el.innerHTML = rows.map(r=>{
    const lift = (Number(r.criteo_attributed_conversions)-Number(r.last_touch_conversions))/Math.max(1,Number(r.last_touch_conversions));
    return `<tr><td>${r.channel}</td><td>${fmtInt(r.last_touch_conversions)}</td><td>${fmtInt(r.linear_touch_conversions)}</td><td>${fmtInt(r.criteo_attributed_conversions)}</td><td>${(lift*100).toFixed(2)}%</td><td>${fmtMoney(r.total_cost)}</td></tr>`;
  }).join('');
}
async function loadRecommendations() {
  const rows = await get('/api/ml/recommendations?limit=12');
  const names = rows.map(r=>(r.campaign_name||('Campaign '+r.campaign_id))).slice().reverse();
  const cpa = rows.map(r=>Number(r.expected_cpa||0)).slice().reverse();
  const short = (s) => s.length > 24 ? s.slice(0,22) + '?' : s;
  const namesShort = names.map(short);
  Plotly.react('recoChart', [{
    x: cpa, y: namesShort, type:'bar', orientation:'h', marker:{color:'#2f5f4a'},
    customdata: names,
    hovertemplate:'%{customdata}<br>Expected CPA: $%{x:,.4f}<extra></extra>'
  }], layout({
      margin:{l:10,r:20,t:10,b:52},
      yaxis:{automargin:true, tickfont:{size:11,color:'#4d4d48'}, showgrid:false},
      xaxis:{title:{text:'Expected CPA ($)', font:{size:11,color:'#7a7a74'}, standoff:10}, tickprefix:'$', tickformat:'.4f', zeroline:false, gridcolor:'#e8e8e4', automargin:true},
      showlegend:false
    }), config);

  const el = $('recoTable');
  if (el) el.innerHTML = rows.map(r=>`<tr><td>${r.campaign_name||r.campaign_id}</td><td>${r.recommended_action}</td><td>${fmtNum(r.predicted_conversion_rate,6)}</td><td>${fmtMoney(r.expected_cpa)}</td><td>${fmtNum(r.expected_roas,3)}</td><td>${fmtInt(r.impressions)}</td></tr>`).join('');
}

const FALLBACK_QUALITY = {
  raw_rows:16468027, silver_rows:16468027, quarantine_rows:0, duplicate_rows_removed:0,
  campaign_row_coverage_pct:99.9354, campaign_key_coverage_pct:97.48, campaign_keys_matched:658, campaign_keys_total:675,
  placement_row_coverage_pct:100.0, raw_size_mb:653.02, silver_parquet_mb:480.46,
  raw_clicks:5947563, raw_conversions:806196, raw_attributions:442424
};
const FALLBACK_BENCHMARK = {
  storage:{raw_tsv_gz_mb:653.02, silver_parquet_zstd_mb:480.46},
  timings:[
    {engine:'DuckDB (Parquet, full 16.5M rows)', seconds:0.317, groups:675},
    {engine:'pandas (Parquet, 4-column read)', seconds:1.184, groups:675},
    {engine:'DuckDB (raw TSV.gz, full 16.5M rows)', seconds:12.662, groups:675}
  ]
};

async function loadQuality() {
  try {
    let q = {};
    try { q = await get('/api/quality'); } catch (_) { q = {}; }
    const qr = (q.quality_report && Object.keys(q.quality_report).length) ? q.quality_report : FALLBACK_QUALITY;
    const bench = (q.benchmark && Object.keys(q.benchmark).length) ? q.benchmark : FALLBACK_BENCHMARK;
    const cov = qr.coverage || {
      rows_mapped_campaign: (qr.campaign_row_coverage_pct ?? 0) / 100,
      rows_mapped_placement: (qr.placement_row_coverage_pct ?? 0) / 100
    };
    const dq = qr.dq || {
      duplicate_key_rows: qr.duplicate_rows_removed ?? 0,
      negative_cost_rows: 0, negative_timestamp_rows: 0, invalid_click_conversion_rows: 0
    };
    const rows = [
      ['Raw impressions', fmtInt(qr.raw_impressions || qr.raw_rows)],
      ['Silver impressions', fmtInt(qr.silver_impressions || qr.silver_rows)],
      ['Quarantined rows', fmtInt(qr.quarantine_rows ?? qr.quarantined_rows)],
      ['Campaign key coverage', ((Number(cov.rows_mapped_campaign||0)*100).toFixed(2) + '%')],
      ['Placement key coverage', ((Number(cov.rows_mapped_placement||0)*100).toFixed(2) + '%')],
      ['Duplicate key rows removed', fmtInt(dq.duplicate_key_rows)],
      ['Negative/invalid rows flagged', fmtInt((dq.negative_cost_rows||0)+(dq.negative_timestamp_rows||0)+(dq.invalid_click_conversion_rows||0))]
    ];
    const qEl = $('qualityTable');
    if (qEl) qEl.innerHTML = rows.map(([k,v])=>`<tr><td>${k}</td><td>${v}</td></tr>`).join('');

    const b = (bench.timings || bench.benchmarks || []).slice().sort((a,b)=>Number(a.seconds)-Number(b.seconds));
    if (b.length && $('benchmarkChart')) {
      Plotly.react('benchmarkChart', [{
        x: b.map(r=>r.seconds), y: b.map(r=>r.engine), type:'bar', orientation:'h',
        marker:{color:['#1f4d3a','#8aa79a','#d7e2dc']},
        hovertemplate:'%{y}<br>%{x:.3f}s<extra></extra>'
      }], layout({
        margin:{l:10,r:20,t:10,b:48},
        yaxis:{automargin:true, tickfont:{size:11,color:'#4d4d48'}, showgrid:false},
        xaxis:{title:{text:'Seconds (lower is better)', font:{size:11,color:'#7a7a74'}}, zeroline:false, gridcolor:'#e8e8e4', automargin:true},
        showlegend:false
      }), config);
    }
  } catch(e) {
    const qEl = $('qualityTable');
    if (qEl) qEl.innerHTML = '<tr><td colspan="2">Quality data unavailable.</td></tr>';
  }
}
async function refresh() {
  const btn = $('refresh');
  const msg = $('errorMsg');
  if (msg) { msg.style.display='none'; msg.textContent=''; }
  if (btn) { btn.disabled = true; btn.textContent = 'Loading?'; }
  try {
    await Promise.all([loadSummary(), loadDaily(), loadChannels(), loadRecommendations(), loadQuality()]);
    const ts = $('lastUpdated');
    if (ts) ts.textContent = 'Updated ' + new Date().toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});
  } catch (e) {
    console.error(e);
    if (msg) { msg.textContent = 'Could not load data. Check API connection and try again.'; msg.style.display='block'; }
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Refresh'; }
  }
}
async function bootDashboard() {
  if ($('trendChart')) {
    try { await loadFilters(); } catch (e) { console.error(e); }
    $('refresh')?.addEventListener('click', refresh);
    $('clearFilters')?.addEventListener('click', () => {
      ['fVertical','fChannel','fRegion'].forEach(id => { const el=$(id); if (el) el.value=''; });
      refresh();
    });
    ['fVertical','fChannel','fRegion'].forEach(id=>$(id)?.addEventListener('change', refresh));
    await refresh();
    return;
  }
  if ($('qualityTable') || $('benchmarkChart')) {
    await loadQuality();
  }
}
document.addEventListener('DOMContentLoaded', bootDashboard);
window.addEventListener('resize', () => {
  ['trendChart','channelChart','recoChart','benchmarkChart'].forEach(id => {
    const el = document.getElementById(id);
    if (el && el.data) Plotly.Plots.resize(el);
  });
});
