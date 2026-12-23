"""
build_tree_dashboard.py

Generates tree_dashboard.html from the loaded data.

Run AFTER loader_tree_module.py:
    python build_tree_dashboard.py

Reads:  tree_module_data.js  (written by loader_tree_module.py)
Writes: tree_dashboard.html

The page is interactive: filterable case table, search, layer toggles,
clickable Accela records, and a Leaflet map of planting density.
"""

import json
import os
import re

DATA_JS = "tree_module_data.js"
OUT_HTML = "tree_dashboard.html"

# ---------------------------------------------------------------------------
# Read the payload the loader wrote
# ---------------------------------------------------------------------------

def load_payload():
    if not os.path.exists(DATA_JS):
        raise SystemExit(
            f"{DATA_JS} not found. Run loader_tree_module.py in this folder first."
        )
    with open(DATA_JS, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"window\.TREE_MODULE\s*=\s*(\{.*\})\s*;?\s*$", text, re.S)
    if not m:
        raise SystemExit(f"Could not parse {DATA_JS}.")
    return json.loads(m.group(1))


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Trees: Delivery vs Commitment — Charlotte</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  :root{
    --bg:#f7f8f6; --ink:#1a1d1a; --muted:#5c635c; --line:#d9ded8;
    --green:#2f6b46; --green-soft:#e4efe7; --amber:#8a6a1f; --amber-soft:#f6efdc;
    --red:#8a2f2f; --red-soft:#f6e4e4; --card:#fff;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
    line-height:1.5;font-size:15px}
  .wrap{max-width:1180px;margin:0 auto;padding:28px 20px 64px}
  header{border-bottom:2px solid var(--ink);padding-bottom:18px;margin-bottom:22px}
  h1{font-size:26px;margin:0 0 6px;letter-spacing:-.3px}
  .sub{color:var(--muted);font-size:14px;margin:0}
  .stamp{font-size:12px;color:var(--muted);margin-top:8px}
  h2{font-size:17px;margin:34px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
  .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:18px 0}
  .card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 16px}
  .card .n{font-size:28px;font-weight:650;letter-spacing:-.5px}
  .card .l{font-size:12.5px;color:var(--muted);margin-top:2px}
  .card .note{font-size:11.5px;color:var(--muted);margin-top:8px;line-height:1.35}
  .gap{background:var(--amber-soft);border:1px solid #e0d3a8;border-left:4px solid var(--amber);
    border-radius:6px;padding:14px 16px;margin:16px 0;font-size:14px}
  .gap b{display:block;margin-bottom:4px;font-size:13px;text-transform:uppercase;letter-spacing:.5px;color:var(--amber)}
  .row{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  @media(max-width:820px){.row{grid-template-columns:1fr}}
  .panel{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px}
  .panel h3{font-size:13px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);margin:0 0 12px}
  .bar{display:flex;align-items:center;gap:10px;margin:7px 0;font-size:13.5px}
  .bar .lab{flex:0 0 150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .bar .track{flex:1;background:#eef1ed;border-radius:3px;height:16px}
  .bar .fill{height:16px;border-radius:3px;background:var(--green)}
  .bar .val{flex:0 0 62px;text-align:right;font-variant-numeric:tabular-nums;color:var(--muted);font-size:12.5px}
  #map{height:470px;border-radius:8px;border:1px solid var(--line);background:#e8ece8}
  .legend{display:flex;gap:18px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin-top:10px}
  .legend span{display:flex;align-items:center;gap:6px}
  .dot{width:11px;height:11px;border-radius:50%;display:inline-block}
  .controls{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
  .btn{border:1px solid var(--line);background:var(--card);border-radius:6px;padding:6px 12px;
    font-size:13px;cursor:pointer;color:var(--ink)}
  .btn.on{background:var(--green);color:#fff;border-color:var(--green)}
  table{width:100%;border-collapse:collapse;font-size:13px;background:var(--card)}
  th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
  th{font-size:11.5px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted);
    position:sticky;top:0;background:var(--card);z-index:2}
  .tablewrap{max-height:460px;overflow:auto;border:1px solid var(--line);border-radius:8px}
  td a{color:var(--green);text-decoration:none;font-weight:600}
  td a:hover{text-decoration:underline}
  .pill{display:inline-block;padding:1px 8px;border-radius:10px;font-size:11.5px;background:#eef1ed;color:var(--muted)}
  .pill.ok{background:var(--green-soft);color:var(--green)}
  .pill.no{background:var(--red-soft);color:var(--red)}
  .search{width:100%;padding:9px 12px;border:1px solid var(--line);border-radius:6px;
    font-size:14px;margin-bottom:10px;background:var(--card);color:var(--ink)}
  footer{margin-top:44px;padding-top:16px;border-top:1px solid var(--line);font-size:12px;color:var(--muted)}
  .src{font-size:12px;color:var(--muted);margin:6px 0 0}
  .src code{background:#eef1ed;padding:1px 5px;border-radius:3px;font-size:11.5px}
</style>
</head>
<body>
<div class="wrap">

<header>
  <h1>Trees: delivery against commitment</h1>
  <p class="sub">Charlotte, North Carolina — what the city planted, what it required, and the record it does not publish.</p>
  <p class="stamp" id="stamp"></p>
</header>

<div class="cards" id="cards"></div>

<div class="gap">
  <b>The gap this page cannot close</b>
  <div id="gapText"></div>
</div>

<h2>Delivery — what was planted</h2>
<div class="row">
  <div class="panel">
    <h3>Trees by project</h3>
    <div id="projBars"></div>
    <p class="src">Source: Plant Tree Cityworks Work Orders, City of Charlotte open data.</p>
  </div>
  <div class="panel">
    <h3>Work orders by species field</h3>
    <div id="speciesBars"></div>
    <p class="src">The species field is largely blank in the published record.</p>
  </div>
</div>

<h2>Commitment — land development cases</h2>
<p class="sub" style="margin-bottom:14px">These are land development cases, not heritage tree permits. They are the nearest public record of where tree removal and mitigation get negotiated.</p>
<div class="row">
  <div class="panel">
    <h3>Cases by status</h3>
    <div id="statusBars"></div>
  </div>
  <div class="panel">
    <h3>Cases by review type</h3>
    <div id="typeBars"></div>
  </div>
</div>

<h2>Where it concentrates</h2>
<div class="controls">
  <button class="btn on" data-layer="plantings">Plantings (491 trees)</button>
  <button class="btn on" data-layer="cases">Land development cases</button>
</div>
<div id="map"></div>
<div class="legend">
  <span><i class="dot" style="background:#2f6b46"></i> Planted trees — larger dot, more trees</span>
  <span><i class="dot" style="background:#8a6a1f;opacity:.45"></i> Land development case</span>
  <span>Density is shown by point clustering, not by area shading.</span>
</div>

<h2>Case records</h2>
<input class="search" id="search" placeholder="Filter by project name, address, or case number…">
<div class="tablewrap">
  <table>
    <thead>
      <tr>
        <th>Case</th><th>Project</th><th>Type</th><th>Status</th>
        <th>Opened</th><th>Address</th><th>Record</th>
      </tr>
    </thead>
    <tbody id="caseRows"></tbody>
  </table>
</div>
<p class="src" id="caseCount"></p>

<h2>Reported figures, kept separate</h2>
<div class="panel">
  <div id="reported"></div>
  <p class="src">These come from prior reporting on city data. This loader did not re-verify them, and they are not computed from the datasets on this page.</p>
</div>

<footer>
  <p>Built from City of Charlotte open data. Every figure on this page is either loaded from a named dataset or labelled as reported. Nothing is estimated.</p>
  <p id="footSrc"></p>
</footer>

</div>

<script src="tree_module_data.js"></script>
<script>
(function(){
  var D = window.TREE_MODULE;
  if(!D){ document.body.innerHTML = '<div class="wrap"><p>tree_module_data.js not found. Run loader_tree_module.py in this folder first.</p></div>'; return; }
  var S = D.summary, del = D.deliveries || [], com = D.commitments || [];

  document.getElementById('stamp').textContent = 'Loader run ' + S.generated + ' · ' + del.length + ' work orders · ' + com.length + ' land development cases';

  var cards = [
    {n: S.delivery.total_trees.toLocaleString(), l:'trees planted (work orders)', note:'Sum of the Trees field across ' + S.delivery.rows + ' work orders.'},
    {n: S.delivery.rows.toLocaleString(), l:'work orders', note:'Cityworks plant tree records.'},
    {n: S.commitment_proxy.rows.toLocaleString(), l:'land development cases', note:'Commercial projects layer, all statuses.'},
    {n: (S.reported_figures.heritage_permits_since_udo||0).toLocaleString(), l:'heritage removal permits', note:'Reported figure, not loaded here.'}
  ];
  document.getElementById('cards').innerHTML = cards.map(function(c){
    return '<div class="card"><div class="n">'+c.n+'</div><div class="l">'+c.l+'</div><div class="note">'+c.note+'</div></div>';
  }).join('');

  var g = S.sources.commitment_actual;
  document.getElementById('gapText').innerHTML =
    '<p style="margin:0 0 6px">'+g.what+' — <b style="display:inline;text-transform:none;letter-spacing:0;font-size:14px;color:var(--amber)">'+g.status+'</b>.</p>' +
    '<p style="margin:0 0 6px">Searched: '+g.searched.join('; ')+'.</p>' +
    '<p style="margin:0">Nearest public proxy: '+g.nearest_public_proxy+'. To obtain the actual record: '+g.how_to_obtain+'</p>';

  function bars(el, obj, fmt, color){
    var keys = Object.keys(obj).sort(function(a,b){ return obj[b]-obj[a]; }).slice(0,12);
    var max = Math.max.apply(null, keys.map(function(k){ return obj[k]; }).concat([1]));
    el.innerHTML = keys.map(function(k){
      var v = obj[k], pct = (v/max*100);
      return '<div class="bar"><div class="lab" title="'+k+'">'+k+'</div>'+
        '<div class="track"><div class="fill" style="width:'+pct+'%;background:'+(color||'var(--green)')+'"></div></div>'+
        '<div class="val">'+(fmt?fmt(v):v)+'</div></div>';
    }).join('');
  }
  bars(document.getElementById('projBars'), S.delivery.by_project, function(v){ return v.toLocaleString(); });
  bars(document.getElementById('speciesBars'), S.delivery.by_species, null, '#a8b8a8');
  bars(document.getElementById('statusBars'), S.commitment_proxy.by_status, null, '#8a6a1f');
  bars(document.getElementById('typeBars'), S.commitment_proxy.by_type, null, '#a08a4f');

  var R = S.reported_figures;
  var rep = [
    ['Heritage tree removal permits since the UDO (June 2023)', R.heritage_permits_since_udo],
    ['  of which non-developmental', R.non_developmental_permits],
    ['  of which developmental', R.developmental_permits],
    ['Mitigation fees collected', '$' + (R.mitigation_fees_collected_usd||0).toLocaleString()],
    ['Permits requiring at least one mitigation tree', R.permits_requiring_mitigation],
    ['Mitigation trees planted', R.mitigation_trees_planted]
  ];
  document.getElementById('reported').innerHTML = rep.map(function(r){
    return '<div style="display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--line);font-size:13.5px">'+
      '<span>'+r[0]+'</span><span style="font-variant-numeric:tabular-nums;font-weight:600">'+(typeof r[1]==='number'?r[1].toLocaleString():r[1])+'</span></div>';
  }).join('');

  var map = L.map('map', {zoomControl:true, scrollWheelZoom:true}).setView([35.227, -80.843], 11);
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
    maxZoom:19, attribution:'&copy; OpenStreetMap contributors'
  }).addTo(map);

  var plantLayer = L.layerGroup().addTo(map);
  var caseLayer = L.layerGroup().addTo(map);

  var planted = 0;
  del.forEach(function(d){
    if(d.lat == null || d.lon == null) return;
    var r = Math.max(3, Math.min(11, 3 + (d.trees||1)));
    L.circleMarker([d.lat, d.lon], {
      radius:r, color:'#2f6b46', weight:1, fillColor:'#2f6b46', fillOpacity:.55
    }).bindPopup('<b>'+ (d.trees||0) +' tree'+(d.trees===1?'':'s')+'</b><br>'+
      (d.project||'') + '<br>' + (d.address||'') + '<br>' + (d.species||'')).addTo(plantLayer);
    planted++;
  });

  var plottedCases = 0;
  com.forEach(function(c){
    if(c.lat == null || c.lon == null) return;
    L.circleMarker([c.lat, c.lon], {
      radius:4, color:'#8a6a1f', weight:1, fillColor:'#8a6a1f', fillOpacity:.35
    }).bindPopup('<b>'+ (c.project_name||c.project_number) +'</b><br>'+
      (c.status||'') + '<br>' + (c.address||'') +
      (c.detail_url ? '<br><a href="'+c.detail_url+'" target="_blank" rel="noopener">Accela record</a>' : '')
    ).addTo(caseLayer);
    plottedCases++;
  });

  if(planted === 0 && plottedCases === 0){
    document.getElementById('map').innerHTML =
      '<div style="padding:24px;color:#5c635c;font-size:14px">No coordinates in the loaded data. '+
      'The work orders layer carries X/Y in state-plane feet; the loader needs to reproject them to lat/lon before they can be plotted.</div>';
  }

  document.querySelectorAll('.btn[data-layer]').forEach(function(b){
    b.addEventListener('click', function(){
      var on = b.classList.toggle('on');
      var layer = b.dataset.layer === 'plantings' ? plantLayer : caseLayer;
      if(on) map.addLayer(layer); else map.removeLayer(layer);
    });
  });

  var rows = document.getElementById('caseRows');
  var countEl = document.getElementById('caseCount');
  function render(filter){
    var f = (filter||'').toLowerCase();
    var list = com.filter(function(c){
      if(!f) return true;
      return ((c.project_name||'') + ' ' + (c.address||'') + ' ' + (c.project_number||'')).toLowerCase().indexOf(f) !== -1;
    });
    var shown = list.slice(0, 400);
    rows.innerHTML = shown.map(function(c){
      var st = (c.status||'').toLowerCase();
      var cls = (st.indexOf('approved')===0 || st==='complete' || st==='construction completed') ? 'ok'
              : (st.indexOf('withdraw')===0 || st.indexOf('void')===0 || st.indexOf('not eligible')===0) ? 'no' : '';
      return '<tr><td>'+ (c.project_number||'') +'</td>'+
        '<td>'+ (c.project_name||'') +'</td>'+
        '<td>'+ (c.project_type||'').replace(/\(.*?\)/,'').trim() +'</td>'+
        '<td><span class="pill '+cls+'">'+ (c.status||'—') +'</span></td>'+
        '<td>'+ (c.open_date||'').slice(0,10) +'</td>'+
        '<td>'+ (c.address||'') +'</td>'+
        '<td>'+(c.detail_url ? '<a href="'+c.detail_url+'" target="_blank" rel="noopener">Accela ↗</a>' : '—')+'</td></tr>';
    }).join('');
    countEl.textContent = 'Showing ' + shown.length + ' of ' + list.length + ' cases' +
      (list.length > shown.length ? ' — refine the filter to see more.' : '.');
  }
  render('');
  document.getElementById('search').addEventListener('input', function(e){ render(e.target.value); });

  document.getElementById('footSrc').innerHTML =
    'Sources: <code>'+S.sources.delivery.title+'</code> and <code>'+S.sources.commitment_proxy.title+'</code>, City of Charlotte open data.';
})();
</script>
</body>
</html>
"""


def main():
    payload = load_payload()
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(HTML)
    print(f"Wrote {OUT_HTML}")
    print(f"  deliveries: {len(payload.get('deliveries', []))}")
    print(f"  commitments: {len(payload.get('commitments', []))}")
    print(f"  open it in a browser: {os.path.abspath(OUT_HTML)}")


if __name__ == "__main__":
    main()
