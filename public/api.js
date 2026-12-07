/* Connects the storefront to the NOVA server API (overrides the demo localStorage logic). */
let COUPON=null,ADM=null,ADMIN_OK=false;
const TOK=()=>LS.g('nova_tok',null);
async function api(path,m='GET',body){
  const h={'Content-Type':'application/json'},t=TOK();if(t)h.Authorization='Bearer '+t;
  const r=await fetch('/api/'+path,{method:m,headers:h,body:body?JSON.stringify(body):undefined});
  const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||'Request failed');return j}
const fail=e=>toast(e.message||'Something went wrong');
async function loadProducts(){const d=await api('products');DB.products=d.products;DB.reviews=d.reviews}
function totals(){const sub=CART.reduce((a,i)=>a+unit(P(i.id),i.s)*i.q,0),disc=COUPON?Math.round(sub*COUPON.pct/100):0,rate=GOVS.indexOf(GOV)<3?50:80;return{sub,disc,ship:!sub||sub-disc>=3000?0:rate,get total(){return this.sub-this.disc+this.ship}}}
async function coupon(){const v=$('#cd').value.trim();try{COUPON=await api('coupon?code='+encodeURIComponent(v));CODE=COUPON.code;toast('Code applied: '+COUPON.pct+'% off')}catch(e){COUPON=null;CODE=null;fail(e)}route()}
async function place(e){e.preventDefault();GOV=$('#cg').value;
  try{const o=await api('orders','POST',{items:CART.map(i=>({id:i.id,s:i.s,q:i.q})),code:CODE||'',pay:$('#cy').value,cust:{name:$('#cn1').value,phone:$('#cp').value,gov:GOV,city:$('#cc').value,addr:$('#ca').value}});
    CART=[];CODE=null;COUPON=null;upd();await loadProducts();
    $('#app').innerHTML=`<section><h2>Thank you, your order is confirmed</h2><p>Order number <b>${esc(o.id)}</b>, total ${egp(o.total)}. We will call ${esc(o.phone)} to confirm delivery to ${esc(o.city)}.</p><a class="b" href="#shop">Keep shopping</a></section>`;scrollTo(0,0)}
  catch(er){fail(er);await loadProducts().catch(()=>0)}return false}
async function auth(e){e.preventDefault();const b={email:$('#ae').value,password:$('#aw').value};if(TAB=='up'){b.name=$('#an').value;b.phone=$('#ap').value}
  try{const r=await api(TAB=='up'?'register':'login','POST',b);LS.s('nova_tok',r.token);ME=r.user;await myOrders();upd();route()}catch(er){fail(er)}return false}
async function myOrders(){try{DB.orders=(await api('my/orders')).map(o=>({...o,email:ME.email}))}catch(e){DB.orders=[]}}
async function logout(){try{await api('logout','POST')}catch(e){}LS.s('nova_tok',null);ME=null;DB.orders=[];ADMIN_OK=false;upd();route()}
async function prof(){try{ME=await api('me','PUT',{name:$('#en').value,phone:$('#ep').value,password:$('#ew').value});toast('Saved');upd();route()}catch(e){fail(e)}}
async function review(id){try{await api('reviews','POST',{pid:id,n:$('#rn').value,r:+$('#rr').value,t:$('#rt').value});await loadProducts();route()}catch(e){fail(e)}}
async function msg(){try{await api('messages','POST',{n:$('#mn').value,e:$('#me').value,m:$('#mm').value});toast('Message sent');route()}catch(e){fail(e)}}
/* Admin: every change goes through the API, which checks the admin session */
async function loadAdmin(){try{ADM=await api('admin/all');ADMIN_OK=true}catch(e){ADMIN_OK=false;ADM=null}route()}
async function adm(e){e.preventDefault();try{const r=await api('login','POST',{email:$('#ae1').value,password:$('#ap1').value});if(!r.user.admin){await api('logout','POST');throw new Error('This account is not an admin')}LS.s('nova_tok',r.token);ME=r.user;upd();await loadAdmin()}catch(er){fail(er)}return false}
const adminDo=async(path,m,b)=>{try{await api('admin/'+path,m,b);await loadAdmin();await loadProducts()}catch(e){fail(e)}};
function newP(){adminDo('products','POST',{name:$('#nn').value,price:+$('#np').value,fam:$('#nf').value,cat:$('#nc').value})}
V.admin=()=>{
  if(!ADMIN_OK)return`<section><h2>Admin login</h2><form class="fm" onsubmit="return adm(event)"><input id="ae1" type="email" placeholder="Admin email" aria-label="Admin email" required><input id="ap1" type="password" placeholder="Password" aria-label="Password" required><button class="b">Log in</button></form></section>`;
  const D=ADM,ok=D.orders.filter(o=>o.status!='Cancelled'),T=['Dashboard','Products','Orders','Customers','Discounts','Messages'];let b='';
  if(AT=='Dashboard'){const top={};ok.forEach(o=>o.items.forEach(i=>top[i.n]=(top[i.n]||0)+i.q));b=`<div class="kp"><div><b>${egp(ok.reduce((a,o)=>a+o.total,0))}</b>Revenue</div><div><b>${D.orders.length}</b>Orders</div><div><b>${D.orders.filter(o=>o.status=='Pending').length}</b>Pending</div><div><b>${D.products.filter(p=>p.stock<10).length}</b>Low stock</div></div><p>Top sellers: ${Object.entries(top).sort((a,b)=>b[1]-a[1]).slice(0,3).map(x=>esc(x[0])+' ('+x[1]+')').join(', ')||'none yet'}</p>`}
  if(AT=='Products')b=`<div class="tw"><table><tr><th>Name</th><th>Price</th><th>Stock</th><th></th></tr>${D.products.map(p=>`<tr><td>${esc(p.name)}</td><td><input type="number" value="${p.price}" style="width:6rem" onchange="adminDo('products/${p.id}','PUT',{price:+this.value})"></td><td><input type="number" value="${p.stock}" style="width:5rem" onchange="adminDo('products/${p.id}','PUT',{stock:+this.value})"></td><td><button class="b ghost sm" onclick="confirm('Delete?')&&adminDo('products/${p.id}','DELETE')">Delete</button></td></tr>`).join('')}</table></div><h3 style="margin-top:1rem">Add perfume</h3><div class="bar"><input id="nn" placeholder="Name"><input id="np" type="number" placeholder="Price (100ml)"><select id="nf"><option>Woody</option><option>Floral</option><option>Fresh</option><option>Oriental</option></select><select id="nc"><option>Men</option><option>Women</option><option>Unisex</option><option>Luxury</option></select><button class="b" onclick="newP()">Add</button></div>`;
  if(AT=='Orders')b=`<div class="tw"><table><tr><th>Order</th><th>Customer</th><th>Total</th><th>Status</th></tr>${D.orders.map(o=>`<tr><td>${esc(o.id)}<br><span class="mut">${o.date} · ${esc(o.pay)}</span></td><td>${esc(o.cust.name)}<br><span class="mut">${esc(o.cust.phone)}, ${esc(o.cust.city)}, ${esc(o.cust.addr)}</span></td><td>${egp(o.total)}</td><td><select onchange="adminDo('orders/${o.id}','PUT',{status:this.value})">${['Pending','Shipped','Delivered','Cancelled'].map(s=>`<option${s==o.status?' selected':''}>${s}</option>`).join('')}</select></td></tr>`).join('')||'<tr><td colspan="4">No orders yet.</td></tr>'}</table></div>`;
  if(AT=='Customers'){const c={};D.orders.forEach(o=>{const k=o.cust.phone;c[k]=c[k]||{n:o.cust.name,k,o:0,t:0};c[k].o++;c[k].t+=o.total});b=`<table><tr><th>Name</th><th>Phone</th><th>Orders</th><th>Spent</th></tr>${Object.values(c).map(x=>`<tr><td>${esc(x.n)}</td><td>${esc(x.k)}</td><td>${x.o}</td><td>${egp(x.t)}</td></tr>`).join('')||'<tr><td colspan="4">No customers yet.</td></tr>'}</table>`}
  if(AT=='Discounts')b=`<table>${D.codes.map(c=>`<tr><td>${esc(c.code)}</td><td>${c.pct}%</td><td><button class="b ghost sm" onclick="adminDo('codes/${c.code}','PUT',{on:${!c.on}})">${c.on?'Active':'Off'}</button></td></tr>`).join('')}</table><div class="bar" style="margin-top:1rem"><input id="dc" placeholder="Code"><input id="dp" type="number" placeholder="Percent" style="width:7rem"><button class="b" onclick="adminDo('codes','POST',{code:$('#dc').value,pct:+$('#dp').value})">Add code</button></div>`;
  if(AT=='Messages')b=D.msgs.map(m=>`<p><b>${esc(m.n)}</b> <span class="mut">${esc(m.e)} · ${m.d}</span><br>${esc(m.m)}</p>`).join('')||'<p class="mut">No messages yet.</p>';
  return`<section><h2>Admin Dashboard</h2><div class="tabs">${T.map(t=>`<button class="b${t==AT?'':' ghost'} sm" onclick="AT='${t}';route()">${t}</button>`).join('')}<button class="b ghost sm" onclick="logout()">Log out</button></div>${b}</section>`};
const _route=route;
let TRIED=false;
route=function(){if(location.hash=='#admin'&&!ADMIN_OK&&ME&&ME.admin&&!TRIED){TRIED=true;loadAdmin();return}_route()};
(async()=>{try{await loadProducts();if(TOK()){try{ME=await api('me');await myOrders()}catch(e){LS.s('nova_tok',null);ME=null}}}catch(e){toast('Cannot reach the server')}route()})();
