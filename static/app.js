const $ = id => document.getElementById(id);
const charts = {};
const money = n => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(n || 0);
const number = n => new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(n || 0);
const palette = ['#55e2d1', '#7795ff', '#a58aff', '#ffb86b', '#f17f9b', '#76c8ff', '#b9d47b', '#e1a6ff'];

let dashboardData = null;
let view = 'cube';
let metric = 'sales';
let chart3d = null;

function makeChart(id, type, labels, values, label, horizontal = false) {
  if (typeof Chart === 'undefined') return; // Chart.js CDN blocked/offline: the 3D view and chat still work
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart($(id), {
    type,
    data: { labels, datasets: [{ label, data: values, backgroundColor: type === 'line' ? 'rgba(85,226,209,.15)' : palette, borderColor: type === 'line' ? '#55e2d1' : palette, borderWidth: type === 'line' ? 2 : 0, borderRadius: 6, fill: type === 'line', tension: .35, pointRadius: 2 }] },
    options: {
      responsive: true, maintainAspectRatio: false, indexAxis: horizontal ? 'y' : 'x',
      plugins: { legend: { display: type === 'doughnut', labels: { color: '#aab8d0', boxWidth: 9, font: { size: 10 } } } },
      scales: type === 'doughnut' ? {} : {
        x: { ticks: { color: '#8291aa', font: { size: 9 }, maxRotation: 45 }, grid: { color: 'rgba(120,140,170,.09)' } },
        y: { ticks: { color: '#8291aa', font: { size: 9 } }, grid: { color: 'rgba(120,140,170,.09)' } }
      }
    }
  });
}

/* ---------- 3D explorer ---------- */
function compact(n) {
  const v = Math.abs(n);
  if (v >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`;
  if (v >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`;
  return money(n);
}

function render3d(animate = true) {
  if (!dashboardData || !chart3d) return;
  const src = view === 'cube' ? dashboardData.cube : dashboardData.calendar;
  const rows = view === 'cube' ? src.states : src.years.map(String);
  const cols = view === 'cube' ? src.categories : src.months;
  const unit = metric === 'sales' ? 'Sales' : 'Profit';
  chart3d.setData({
    rows, cols, values: src[metric], unit,
    colorBy: view === 'cube' ? 'col' : 'row',
    format: money
  }, animate);
  $('chart3d').setAttribute('aria-label', `3D bar chart of ${unit.toLowerCase()} by ${view === 'cube' ? 'state and category' : 'year and month'}`);

  const legendItems = view === 'cube' ? cols : rows;
  $('legend3d').replaceChildren(...legendItems.map((name, i) => {
    const chip = document.createElement('span');
    chip.className = 'legend-chip';
    const dot = document.createElement('i');
    dot.style.background = palette[i % palette.length];
    chip.append(dot, document.createTextNode(name));
    return chip;
  }));
  const peak = src[metric].flatMap((row, r) => row.map((v, c) => ({ v, r, c }))).sort((a, b) => b.v - a.v)[0];
  $('view3dHint').textContent = `Drag to rotate · scroll to zoom · hover a bar. Tallest: ${rows[peak.r]} · ${cols[peak.c]} (${compact(peak.v)})`;
}

function initExplorer() {
  chart3d = new Bars3D($('chart3d'), $('tip3d'));
  document.querySelectorAll('[data-view]').forEach(btn => btn.addEventListener('click', () => {
    view = btn.dataset.view;
    chart3d.yaw = defaultYaw(); // the long 12-month axis reads best nearly side-on
    document.querySelectorAll('[data-view]').forEach(b => { b.classList.toggle('active', b === btn); b.setAttribute('aria-selected', b === btn); });
    render3d();
  }));
  document.querySelectorAll('[data-metric]').forEach(btn => btn.addEventListener('click', () => {
    metric = btn.dataset.metric;
    document.querySelectorAll('[data-metric]').forEach(b => { b.classList.toggle('active', b === btn); b.setAttribute('aria-selected', b === btn); });
    render3d();
  }));
  $('resetView').addEventListener('click', () => {
    chart3d.yaw = defaultYaw(); chart3d.pitch = 0.55; chart3d.zoom = 1; chart3d.auto = true; chart3d.kick();
  });
}

function defaultYaw() { return view === 'calendar' ? -0.22 : -0.62; }

/* ---------- dashboard ---------- */
async function load() {
  $('error').classList.add('hidden');
  try {
    const res = await fetch('/api/dashboard');
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'Could not load dashboard');
    dashboardData = d;
    $('sales').textContent = money(d.kpis.sales);
    $('profit').textContent = money(d.kpis.profit);
    $('marginNote').textContent = `${d.kpis.margin.toFixed(2)}% profit margin`;
    $('orders').textContent = number(d.kpis.orders);
    $('discount').textContent = d.kpis.avg_discount.toFixed(2) + '%';
    $('quantity').textContent = number(d.kpis.quantity);
    $('dataNote').textContent = `${number(d.kpis.rows)} orders · ${d.period.from.slice(0, 4)}–${d.period.to.slice(0, 4)}`;
    render3d();
    makeChart('monthlyChart', 'line', d.monthly_sales.map(x => x.Month), d.monthly_sales.map(x => x.Sales_Amount), 'Sales');
    makeChart('categoryChart', 'doughnut', d.sales_by_category.map(x => x.Product_Category), d.sales_by_category.map(x => x.Sales_Amount), 'Sales');
    makeChart('paymentChart', 'doughnut', d.payment_modes.map(x => x.Payment_Mode), d.payment_modes.map(x => x.Orders), 'Orders');
    makeChart('stateChart', 'bar', d.sales_by_state.slice(0, 10).map(x => x.State), d.sales_by_state.slice(0, 10).map(x => x.Sales_Amount), 'Sales', true);
    makeChart('profitChart', 'bar', d.profit_by_category.map(x => x.Product_Category), d.profit_by_category.map(x => x.Profit), 'Profit');
    makeChart('productsChart', 'bar', d.top_products.map(x => x.Product_Name), d.top_products.map(x => x.Sales_Amount), 'Sales', true);
  } catch (e) {
    $('error').textContent = e.message;
    $('error').classList.remove('hidden');
    $('dataNote').textContent = 'Data unavailable';
  }
}

initExplorer();
$('refreshBtn').addEventListener('click', load);
load();
