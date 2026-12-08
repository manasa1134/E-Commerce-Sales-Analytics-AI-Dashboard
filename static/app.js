const $ = id => document.getElementById(id);
const charts = {};
const money = n => new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:0}).format(n||0);
const number = n => new Intl.NumberFormat('en-IN',{maximumFractionDigits:0}).format(n||0);
const palette = ['#55e2d1','#7795ff','#a58aff','#ffb86b','#f17f9b','#76c8ff','#b9d47b','#e1a6ff'];
function makeChart(id,type,labels,values,label,horizontal=false){
  if(charts[id]) charts[id].destroy();
  charts[id]=new Chart($(id),{type,data:{labels,datasets:[{label,data:values,backgroundColor:type==='line'?'rgba(85,226,209,.15)':palette,borderColor:type==='line'?'#55e2d1':palette,borderWidth:type==='line'?2:0,borderRadius:6,fill:type==='line',tension:.35,pointRadius:2}]},options:{responsive:true,maintainAspectRatio:false,indexAxis:horizontal?'y':'x',plugins:{legend:{display:type==='doughnut',labels:{color:'#aab8d0',boxWidth:9,font:{size:10}}}},scales:type==='doughnut'?{}:{x:{ticks:{color:'#8291aa',font:{size:9},maxRotation:45},grid:{color:'rgba(120,140,170,.09)'}},y:{ticks:{color:'#8291aa',font:{size:9}},grid:{color:'rgba(120,140,170,.09)'}}}}}});
}
async function load(){
  $('error').classList.add('hidden');
  try{
    const res=await fetch('/api/dashboard');const d=await res.json();
    if(!res.ok) throw new Error(d.detail||'Could not load dashboard');
    $('sales').textContent=money(d.kpis.sales);$('profit').textContent=money(d.kpis.profit);
    $('orders').textContent=number(d.kpis.orders);$('discount').textContent=(d.kpis.avg_discount||0).toFixed(2)+'%';$('quantity').textContent=number(d.kpis.quantity);
    makeChart('monthlyChart','line',d.monthly_sales.map(x=>x.Month),d.monthly_sales.map(x=>x.Sales_Amount),'Sales');
    makeChart('categoryChart','doughnut',d.sales_by_category.map(x=>x.Product_Category),d.sales_by_category.map(x=>x.Sales_Amount),'Sales');
    makeChart('paymentChart','doughnut',d.payment_modes.map(x=>x.Payment_Mode),d.payment_modes.map(x=>x.Orders),'Orders');
    makeChart('stateChart','bar',d.sales_by_state.slice(0,10).map(x=>x.State),d.sales_by_state.slice(0,10).map(x=>x.Sales_Amount),'Sales',true);
    makeChart('profitChart','bar',d.profit_by_category.map(x=>x.Product_Category),d.profit_by_category.map(x=>x.Profit),'Profit');
    makeChart('productsChart','bar',d.top_products.map(x=>x.Product_Name),d.top_products.map(x=>x.Sales_Amount),'Sales',true);
  }catch(e){$('error').textContent=e.message;$('error').classList.remove('hidden')}
}
$('refreshBtn').addEventListener('click',load);load();
$('askBtn').addEventListener('click',async()=>{
  const q=$('question').value.trim();if(!q){$('answer').textContent='Please type a question first.';return}
  $('answer').textContent='Thinking…';$('askBtn').disabled=true;
  try{const r=await fetch('/api/insights',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q})});const d=await r.json();if(!r.ok)throw new Error(d.detail||'AI request failed');$('answer').textContent=d.answer}
  catch(e){$('answer').textContent=e.message}
  finally{$('askBtn').disabled=false}
});
