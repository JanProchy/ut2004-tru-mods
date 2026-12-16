// Exercise the deployed chart code without a DOM or a running server.
// node test_presentation.cjs path/to/generated/netcode.js
const fs = require('node:fs');
const assert = require('node:assert/strict');
const script = fs.readFileSync(process.argv[2], 'utf8');
function section(start, end) {
  const pos = script.indexOf(start), stop = script.indexOf(end, pos);
  assert(pos >= 0 && stop > pos, start);
  return script.slice(pos, stop);
}
const nodes = {};
const document = {getElementById: id => nodes[id] ??= {}};
const charts = new Function('document', [
  section('const RAW =', 'const REDUCED_MOTION'),
  section('// names, colours and descriptions', '// every chart starts'),
  section('const esc =', '\n'),
  section('function trustMeta(', 'function trustTone('),
  section('function renderTrustScatter(', '// Network diagram tooltip'),
  section('const NC_LIST =', '\n'),
  section('const OPEN =', '\n'),
  section('function renderTickStudy()', "document.getElementById('tick-sample').addEventListener"),
  'return {renderTickStudy, state, getFilteredRuns, RAW, LIE, HIGHPING, ALL_RUNS, renderIngress, renderHighPing, renderTrustScatter, ncHidden};'
].join('\n'))(document);
const keys = Object.keys(charts.HIGHPING.netcodes);
assert(keys.length);
charts.renderIngress();
charts.renderHighPing();
charts.renderTrustScatter(charts.LIE.netcodes, keys);
for (const k of keys) {
  const meta = charts.RAW.lineup.find(n => n.key === k);
  for (const tier of [100, 150]) {
    const rate = charts.HIGHPING.netcodes[k]['body' + tier].unreg;
    assert(nodes['hp-curve-wrap'].innerHTML.includes(`${meta.short || meta.name} @ ~${tier} ms: ${rate.toFixed(1)}% body unregistered`));
  }
  const heads = charts.ALL_RUNS.filter(r => r.nk === k && r.tick === 90 && r.aim === 'head' && !/40ms|65ms/.test(r.netem));
  const n = heads.reduce((sum, r) => sum + r.head_shots, 0);
  const mean = heads.reduce((sum, r) => sum + r.head_shots * r.head_lost_pct, 0) / n;
  assert(nodes['trust-scatter-wrap'].innerHTML.includes(`${meta.name}: ${mean.toFixed(1)}% honest headshots dropped (n=${n})`));
}
const k = keys[0];
keys.slice(1).forEach(key => charts.ncHidden.add(key));
charts.renderHighPing();
const shots = Object.values(charts.HIGHPING.netcodes[k]).reduce((sum, cell) => sum + (cell.shots || 0), 0);
assert.equal(nodes['hp-summary-pill'].textContent, `1 netcode · ${shots.toLocaleString('en-US')} shots`);
console.log('Verified network and trust charts for', keys.length, 'netcodes');

for (const hz of ['90', '120']) {
  charts.state.fTick = hz;
  charts.ncHidden.clear();
  if (charts.ALL_RUNS.some(r => String(r.tick) === hz)) assert(charts.getFilteredRuns().length > 0);
  assert(charts.getFilteredRuns().every(r => String(r.tick) === hz));
  assert(charts.getFilteredRuns(true).every(r => r.tick === 90));
}
const study = charts.RAW.studies.find(s => s.name === 'std1-120');
for (const scope of ['pilot', 'core']) {
  document.getElementById('tick-sample').value = scope;
  charts.renderTickStudy();
  const ready = Object.values(study.netcodes).filter(n => n.paired?.[scope]?.['120']);
  assert(nodes['tick-summary'].textContent.startsWith(ready.length + ' of '));
  for (const n of ready) {
    const p = n.paired[scope];
    assert(nodes['tick-body'].innerHTML.includes(p['90'].dmg.value.toFixed(2) + '% → ' + p['120'].dmg.value.toFixed(2) + '%'));
  }
}

// Returning from Network must apply the current selection to all three LG views.
const refreshed = [];
new Function('document', 'refreshed', [
  'const state = {}, TAB_HASH = {lg: "lg"}, renderOverview = () => {}, renderScenarios = () => {};',
  'const renderWaveforms = () => refreshed.push(state.tab);',
  section('function showTab(tab, push)', "\ndocument.querySelectorAll('.tab-btn')"),
  'showTab("lg", false);'
].join('\n'))({querySelector: () => ({}), querySelectorAll: () => []}, refreshed);
assert.deepEqual(refreshed, ['lg']);

// Optionally compare the page against the Python export from the same build.
if (process.argv[3]) {
  const data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
  const library = new Function([
    section('const RAW =', 'const REDUCED_MOTION'),
    section('const SPEC_M =', '// Weapons min-n gate'),
    'return {networkOf, scoreRows};'
  ].join('\n'))();
  const metrics = Object.entries(data.metrics_by_netcode).map(([k, v]) => {
    const net = library.networkOf(k);
    // Python and JS sum the same floats in a different order: equal up to rounding
    assert.equal(net.points_range?.length, v.net.points_range?.length);
    (v.net.points_range || []).forEach((x, i) => assert.ok(Math.abs(net.points_range[i] - x) < 1e-9, `${k} points_range[${i}]`));
    return [k, {...v, net}];
  });
  for (const [preset, expected] of Object.entries(data.rankings)) {
    const ranked = library.scoreRows(metrics, data.scoring.presets[preset].weights);
    assert.equal(ranked.length, expected.length);
    ranked.forEach((row, i) => {
      const other = expected[i];
      assert.equal(row.nk, other.netcode);
      assert.equal(row.tier, other.tier);
      if (!row.complete) return;
      assert(Math.abs(row.score - other.score) < 1e-8);
      assert(row.score_range95.every((v, j) => Math.abs(v - other.score_range95[j]) < 1e-8));
      if (data.network_study) assert(Math.abs(row.score - other.network_resampling.score) < 1e-8);
    });
  }
  if (data.network_study) {
    assert(nodes['network-method'].innerHTML.includes('Distinct damage times'));
    assert(nodes['network-method'].innerHTML.includes('Opinionated weights: score differences'));
  }
}
