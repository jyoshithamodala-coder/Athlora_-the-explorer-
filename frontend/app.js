const API='/api';let token=localStorage.getItem('athlora_token')||'',me=null,mode=null,section='overview',map=null,mapMarker=null,picked=null,cache={},mapMarkers=[],userGeo=null,mapPickMode=false,pendingCategory=null,pendingAction=null,discoveryFilter={category:'All',subcategory:'All'},bookingDraft=null;
const $=s=>document.querySelector(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(s){const t=$('#toast');t.textContent=s;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),3600)}
async function api(path,opts={}){const h={'Content-Type':'application/json',...(opts.headers||{})};if(token)h.Authorization='Bearer '+token;const r=await fetch(API+path,{...opts,headers:h});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||`Request failed (${r.status})`);return d}
function openAuth(which){$('#authOverlay').classList.add('open');setAuth(which)}function closeAuth(){$('#authOverlay').classList.remove('open')}function toggleAuth(){setAuth($('#authTitle').textContent.includes('Welcome')?'register':'login')}
function setAuth(which){const reg=which==='register';$('#authTitle').textContent=reg?'Create your Athlora account':'Welcome back';$('#authSub').textContent=reg?'Find your people and make room for what you love.':'Sign in to continue exploring.';$('#nameWrap').classList.toggle('hidden',!reg);$('#typeWrap').classList.toggle('hidden',!reg);$('#locationWrap').classList.toggle('hidden',!reg);$('#authPassword').autocomplete=reg?'new-password':'current-password';$('#authPassword').minLength=reg?10:1;$('#authSubmit').textContent=reg?'Create account':'Log in';$('#switchText').textContent=reg?'Already have an account?':'New to Athlora?';$('#switchAuth').textContent=reg?'Log in':'Create an account';$('#authError').textContent='';$('#authForm').dataset.mode=which;accountTypeChanged()}
function accountTypeChanged(){const reg=$('#authForm').dataset.mode==='register';$('#orgWrap').classList.toggle('hidden',!reg||$('#accountType').value!=='organization')}
async function submitAuth(e){
  e.preventDefault();
  const reg=$('#authForm').dataset.mode==='register';
  $('#authError').textContent='';
  try{
    const body=reg?{name:$('#authName').value,email:$('#authEmail').value,password:$('#authPassword').value,accountType:$('#accountType').value,organizationName:$('#orgName').value,location:$('#authLocation').value}:{email:$('#authEmail').value,password:$('#authPassword').value};
    const d=await api('/auth/'+(reg?'register':'login'),{method:'POST',body:JSON.stringify(body)});
    token=d.token;localStorage.setItem('athlora_token',token);
    await loadMe();closeAuth();toast(reg?'Your Athlora account is ready. Choose an activity to explore.':'Welcome back. Your Athlora workspace is unlocked.');
    if(pendingAction){const action=pendingAction;pendingAction=null;openAdventure(action)}else if(pendingCategory){const category=pendingCategory;pendingCategory=null;openCategorySelection(category)}
  }catch(err){$('#authError').textContent=err.message}
}
async function loadMe(){
  me=await api('/me');mode=me.active_mode;updateNav();applyTheme(me.theme||localStorage.getItem('athlora_theme')||'light');
}
function updateNav(){
  const avatar=$('#profileControls');
  if(me){
    $('#navLogin').textContent='My Space';$('#navLogin').onclick=()=>{showAccount();goSection('overview')};
    $('#navJoin').classList.add('hidden');avatar?.classList.remove('hidden');
    const img=$('#avatarImage');if(img){if(me.avatar_url){img.innerHTML=`<img src="${esc(me.avatar_url)}" alt="Profile" class="avatar-photo">`}else{img.textContent=(me.full_name||'A').split(/\s+/).map(x=>x[0]).slice(0,2).join('').toUpperCase()}}
  }else{
    $('#navLogin').textContent='Log in';$('#navLogin').onclick=()=>openAuth('login');$('#navJoin').textContent='Join us ↗';$('#navJoin').onclick=()=>openAuth('register');$('#navJoin').classList.remove('hidden');avatar?.classList.add('hidden');$('#profileMenu')?.classList.add('hidden');
  }
}
function toggleProfileMenu(){const menu=$('#profileMenu');if(menu)menu.classList.toggle('hidden')}
function openProfileFromMenu(){if(!me){openAuth('login');return}$('#profileMenu')?.classList.add('hidden');showAccount();goSection('profile')}
function applyTheme(theme){const value=theme==='dark'?'dark':'light';document.documentElement.dataset.theme=value;localStorage.setItem('athlora_theme',value);const button=$('#themeToggle');if(button){button.innerHTML=value==='dark'?'☀':'☾';button.title=value==='dark'?'Switch to light theme':'Switch to dark theme'}}
async function toggleTheme(){const next=document.documentElement.dataset.theme==='dark'?'light':'dark';applyTheme(next);if(me){try{await api('/me',{method:'PATCH',body:JSON.stringify({theme:next})});me.theme=next}catch(e){toast('Theme saved on this device; account sync failed: '+e.message)}}}
function logout(){token='';me=null;mode=null;localStorage.removeItem('athlora_token');$('#account').classList.remove('visible');$('#profileMenu')?.classList.add('hidden');updateNav();window.scrollTo({top:0,behavior:'smooth'});toast('You have logged out.')}
function showAccount(){if(!me){openAuth('login');return}$('#account').classList.add('visible');renderDashboard();$('#account').scrollIntoView({behavior:'smooth'})}
function allowedModes(){return ({trainee:['trainee','play'],coach:['coach','play'],dual:['trainee','coach','play'],organization:['organization']})[me.account_type]||['trainee']}
async function switchMode(v){try{await api('/me',{method:'PATCH',body:JSON.stringify({active_mode:v})});me.active_mode=v;mode=v;section='overview';renderDashboard()}catch(e){toast(e.message)}}
const menus={trainee:['overview','Find coaches','Venues & map','Calendar','My bookings','Payments','Transactions','Reschedule requests','Notifications','Messages','Profile','Esports'],coach:['overview','Calendar','Requests','My trainees','Availability','My profile','Earnings','Transactions','Venues & map','Notifications','Messages','Esports'],play:['overview','Find places','Map & weather','Calendar','My bookings','Payments','Transactions','Esports','Notifications','Messages','Profile'],organization:['overview','Calendar','My venues','Add a venue','Activity categories','Bookings','Coach directory','Organization credits','Transactions','Map & weather','Notifications','Messages','Profile']};
function keyFor(label){return ({'Find coaches':'coaches','Venues & map':'venues','My bookings':'bookings','Reschedule requests':'reschedules','Notifications':'notifications','Messages':'messages','Requests':'requests','My trainees':'trainees','Availability':'availability','My profile':'coachprofile','Earnings':'earnings','Esports':'esports','Find places':'venues','Map & weather':'map','My venues':'myvenues','Add a venue':'addvenue','Activity categories':'subcategories','Bookings':'bookings','Organization credits':'credits','Profile':'profile','Calendar':'calendar','Payments':'payments','Coach directory':'coaches'})[label]||'overview'}
function renderDashboard(){if(!me)return;mode=me.active_mode;$('#accountTitle').textContent=`Hello, ${me.full_name.split(' ')[0]}`;$('#accountSub').textContent=`${mode==='play'?'Just to Play':mode==='organization'?'Organization space':mode[0].toUpperCase()+mode.slice(1)} mode · your Athlora workspace`;
const sel=$('#modeSelect');sel.innerHTML=allowedModes().map(m=>`<option value="${m}" ${m===mode?'selected':''}>${m==='play'?'Just to Play':m[0].toUpperCase()+m.slice(1)} mode</option>`).join('');const items=menus[mode]||menus.trainee;$('#sidebar').innerHTML=items.map((x,i)=>`<button class="${(keyFor(x)===section||(i===0&&section==='overview'))?'active':''}" onclick="goSection('${keyFor(x)}')">${x==='overview'?'Overview':x}</button>`).join('');loadSection()}
function goSection(s){section=s;renderDashboard()}
async function loadSection(){const p=$('#dashboardPanel');p.innerHTML='<div class="muted">Loading your Athlora space…</div>';try{switch(section){case'overview':return await overview(p);case'coaches':return await coaches(p);case'venues':return await venues(p);case'myvenues':return await myVenues(p);case'addvenue':return addVenue(p);case'subcategories':return await manageSubcategories(p);case'bookings':return await bookings(p);case'calendar':return await calendarView(p);case'payments':return await payments(p);case'transactions':return await transactionsView(p);case'requests':return await requests(p);case'reschedules':return await rescheduleRequests(p);case'availability':return availability(p);case'coachprofile':return coachProfile(p);case'earnings':return await earnings(p);case'map':return mapPage(p);case'notifications':return await notifications(p);case'messages':return await messages(p);case'credits':return await credits(p);case'esports':return await esports(p);case'profile':return profile(p);case'trainees':return await trainees(p);default:return await overview(p)}}catch(e){p.innerHTML=`<div class="empty">${esc(e.message)}</div>`}}
async function overview(p){const b=await api('/bookings');const n=await api('/notifications');const pending=b.filter(x=>x.status==='pending').length;const upcoming=b.filter(x=>['accepted','pending'].includes(x.status)&&new Date(x.start_at)>new Date()).length;p.innerHTML=`<h3>Your overview</h3><p class="muted">A quick look at what is happening in your Athlora account.</p><div class="stats"><div class="stat"><small>UPCOMING BOOKINGS</small><strong>${upcoming}</strong></div><div class="stat"><small>WAITING FOR ACTION</small><strong>${pending}</strong></div><div class="stat"><small>UNREAD NOTIFICATIONS</small><strong>${n.filter(x=>!x.read_at).length}</strong></div></div><div class="two-col"><div><h3 style="font-size:17px">Your next step</h3><p class="muted">${mode==='coach'?'Review session requests and keep your availability up to date.':mode==='organization'?'Add a real venue pin to the map so local players can discover it.':mode==='play'?'Find a venue near you and book a slot to play.':'Discover a coach and request your first session.'}</p><button class="btn" onclick="goSection('${mode==='coach'?'requests':mode==='organization'?'addvenue':mode==='play'?'venues':'coaches'}')">Get started ↗</button></div><div><h3 style="font-size:17px">Recent activity</h3><p class="muted">${b.length?`${b.length} booking record(s) are linked to your account.`:'Your booking history will appear here once you make or receive a booking.'}</p></div></div>`}
async function coaches(p){const list=await api('/coaches');p.innerHTML=`<h3>Discover coaches</h3><p class="muted">Find a coach by name or area. Coach profiles are published by real account holders.</p><div class="maptools"><input class="inline-input" id="coachQ" placeholder="Search name or city"><button onclick="searchCoaches()">Search</button></div><div id="coachList">${coachCards(list)}</div>`}
function coachCards(list){if(!list.length)return '<div class="empty">No coach profiles published yet. Try again later.</div>';return `<div class="category-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));margin-top:18px">${list.map(c=>`<article class="category-card"><img src="${esc(c.avatar_url||'https://images.unsplash.com/photo-1534438327276-14e5300c3a48?auto=format&fit=crop&w=700&q=80')}" alt="Coach profile"><div class="card-content"><div class="card-meta"><span>${esc(c.verification_status||'UNVERIFIED')}</span><span>${Number(c.experience_years||0)} YRS</span></div><h3>${esc(c.full_name)}</h3><p>${esc(c.headline||'Coach profile')}<br>${esc((c.activities||[]).join(' · '))}<br>${esc(c.location_label||'Location not added')}</p><b>₹${Number(c.hourly_rate||0).toLocaleString('en-IN')} / hour</b><p>${mode==='organization'?'<span class="muted">Coach directory profile</span>':`<button class="action" onclick="requestCoach(${c.id},'${esc(c.activities?.[0]||'Training')}')">Request session</button>`}</p></div></article>`).join('')}</div>`}
async function searchCoaches(){const q=$('#coachQ').value;$('#coachList').innerHTML=coachCards(await api('/coaches?q='+encodeURIComponent(q)))}
async function venues(p){
  const cat=discoveryFilter.category||'All',sub=discoveryFilter.subcategory||'All';
  const params=new URLSearchParams();if(cat!=='All')params.set('category',cat);if(sub!=='All')params.set('subcategory',sub);
  const [list,taxonomy]=await Promise.all([api('/venues?'+params.toString()),api('/subcategories'+(cat!=='All'?'?category='+encodeURIComponent(cat):''))]);
  p.innerHTML=`<h3>${sub!=='All'?esc(sub):cat!=='All'?esc(cat):'Discover places to play'}</h3><p class="muted">Published venues from Athlora organizations. Search venue names, activities, shared subcategories or neighbourhoods. Cards and map pins always show the same results.</p>
  <div class="venue-controls"><input class="inline-input" id="venueQ" placeholder="Search venue, activity, subcategory or area" onkeydown="if(event.key==='Enter')searchVenues()"><select id="venueCategory" onchange="refreshVenueFilterSubcategories()"><option value="All">All categories</option>${['Dance','Esports','Sports & Games','Combat Training'].map(x=>`<option ${x===cat?'selected':''}>${x}</option>`).join('')}</select><select id="venueSubcategory"><option value="All">All subcategories</option>${taxonomy.map(x=>`<option value="${esc(x.name)}" ${x.name===sub?'selected':''}>${esc(x.name)} · ${esc(x.category)}</option>`).join('')}</select><button onclick="searchVenues()">Search</button><button type="button" onclick="useMyLocation()">Near me</button><button type="button" onclick="resetVenueFilters()">All venues</button></div>
  <div id="discoveryMap" class="mapbox"></div><div id="venueCount" class="muted" style="margin:10px 0">Loading venues…</div><div id="venueList">${venueCards(list)}</div>`;
  setTimeout(()=>{initMap('discoveryMap',false);renderVenueMarkers(list);updateVenueCount(list)},140);
}
function venueCards(list,owner=false){
  if(!list.length)return '<div class="empty">No matching published venues were found. Try another activity or area, or choose All venues.</div>';
  return `<div class="category-grid" style="grid-template-columns:repeat(auto-fit,minmax(230px,1fr));margin-top:18px">${list.map(v=>`<article class="category-card" id="venue-card-${v.id}"><img src="${esc(v.images?.[0]||'/assets/gallery-facility.webp')}" alt="${esc(v.name)}"><div class="card-content"><div class="card-meta"><span>${esc(v.category)}</span><span>${v.outdoor?'OUTDOOR':'INDOOR'}${owner?(v.is_active?' · PUBLISHED':' · HIDDEN'):''}</span></div><h3>${esc(v.name)}</h3><p><b>${esc(v.subcategory||v.activity)}</b><br>${esc(v.address)}</p><b>₹${Number(v.slot_price).toLocaleString('en-IN')} / slot</b>${v.distance_km!=null?`<p class="muted">${Number(v.distance_km).toFixed(1)} km away</p>`:''}<p>${owner?`<button class="action" onclick="editVenue(${v.id})">Edit details</button><button class="action" onclick="toggleVenue(${v.id},${v.is_active?0:1})">${v.is_active?'Unpublish':'Publish'}</button>`:`<button class="action" onclick="bookVenue(${v.id},'${esc(v.subcategory||v.activity)}')">Request slot</button>`}<button class="action" onclick="focusVenue(${v.id})">View on map</button> ${v.outdoor?`<button class="action" onclick="checkVenueWeather(${v.latitude},${v.longitude},${v.id})">Outdoor weather</button>`:'<span class="muted">Indoor · weather-independent</span>'}</p><div id="weather-${v.id}"></div></div></article>`).join('')}</div>`;
}
function updateVenueCount(list){const el=$('#venueCount');if(el)el.textContent=`${list.length} published venue(s) match your filters.`}
async function refreshVenueFilterSubcategories(){
  const category=$('#venueCategory')?.value||'All';const sub=$('#venueSubcategory');if(!sub)return;
  const list=await api('/subcategories'+(category!=='All'?'?category='+encodeURIComponent(category):''));
  sub.innerHTML='<option value="All">All subcategories</option>'+list.map(x=>`<option value="${esc(x.name)}">${esc(x.name)} · ${esc(x.category)}</option>`).join('');
}
async function searchVenues(){
  const q=$('#venueQ')?.value.trim()||'',category=$('#venueCategory')?.value||'All',subcategory=$('#venueSubcategory')?.value||'All';
  const params=new URLSearchParams();if(q)params.set('q',q);if(category!=='All')params.set('category',category);if(subcategory!=='All')params.set('subcategory',subcategory);
  if(userGeo){params.set('lat',userGeo.lat);params.set('lon',userGeo.lon)}
  const list=await api('/venues?'+params.toString());
  $('#venueList').innerHTML=venueCards(list);updateVenueCount(list);renderVenueMarkers(list);
  if(!list.length&&q)await centerOnPlace(q,'discoveryMap');
}
async function resetVenueFilters(){if($('#venueQ'))$('#venueQ').value='';if($('#venueCategory'))$('#venueCategory').value='All';await refreshVenueFilterSubcategories();if($('#venueSubcategory'))$('#venueSubcategory').value='All';userGeo=null;const list=await api('/venues');$('#venueList').innerHTML=venueCards(list);updateVenueCount(list);renderVenueMarkers(list)}
async function myVenues(p){
  if(mode!=='organization')return venues(p);
  const own=await api('/my/venues');
  p.innerHTML=`<h3>Your venues</h3><p class="muted">Manage venues you own. Publishing a venue makes it discoverable to trainees and coaches under its category and subcategory.</p><button class="btn" onclick="goSection('addvenue')">+ Add venue</button><div id="myVenueCount" class="muted" style="margin-top:12px">${own.length} venue(s) saved.</div>${venueCards(own,true)}`;
}
async function manageSubcategories(p){
  if(mode!=='organization'){p.innerHTML='<div class="empty">Only organization accounts can manage shared subcategories.</div>';return}
  const list=await api('/subcategories');
  p.innerHTML=`<h3>Activity categories</h3><p class="muted">Create shared activity subcategories. Once saved, they become selectable by Coaches, Trainees and venue listings immediately.</p><form class="formgrid subcategory-admin-form" onsubmit="createManagedSubcategory(event)"><label>Parent category<select name="category" required><option>Dance</option><option>Esports</option><option>Sports & Games</option><option>Combat Training</option></select></label><label>New subcategory name<input name="name" maxlength="100" required placeholder="e.g. Pickleball, Salsa or MMA"></label><button class="btn">Create shared subcategory ↗</button></form><div class="taxonomy-groups" style="margin-top:20px">${['Dance','Esports','Sports & Games','Combat Training'].map(c=>`<section class="panel-lite"><h3>${esc(c)}</h3><div class="taxonomy-chips">${list.filter(x=>x.category===c).map(x=>`<span class="taxonomy-chip">${esc(x.name)}${x.created_by?'<small>Organization-added</small>':''}</span>`).join('')||'<span class="muted">No subcategories yet.</span>'}</div></section>`).join('')}</div>`;
}
async function createManagedSubcategory(e){e.preventDefault();const f=new FormData(e.target);try{const d=await api('/subcategories',{method:'POST',body:JSON.stringify({category:f.get('category'),name:f.get('name')})});toast(`${d.name} is now available to coaches, trainees and venue listings.`);goSection('subcategories')}catch(err){toast(err.message)}}

async function addVenue(p){
  picked=null;mapPickMode=true;
  const taxonomy=await api('/subcategories');
  p.innerHTML=`<h3>Add a venue</h3><p class="muted">Search the venue address or click the map to place its exact pin. Then choose a shared category and subcategory. The listing will appear to trainees and coaches once published.</p>
  <div class="maptools"><input class="inline-input" id="placeSearch" placeholder="Search full address, area or landmark" onkeydown="if(event.key==='Enter'){event.preventDefault();geocodePlace('placeSearch')}"><button type="button" onclick="geocodePlace('placeSearch')">Find address</button><button type="button" onclick="useMyLocation()">Use my location</button></div>
  <div id="venueMap" class="mapbox"></div><div id="mapPickStatus" class="location-status">No location selected yet. Search an address or click the map.</div>
  <form class="venue-form" id="newVenueForm" onsubmit="saveVenue(event)">
    <label>Venue name<input name="name" maxlength="180" required placeholder="e.g. Highland Sports Arena"></label>
    <label>Category<select name="category" id="venueCategoryCreate" onchange="refreshCreateSubcategories()"><option>Dance</option><option>Esports</option><option>Sports & Games</option><option>Combat Training</option></select></label>
    <label>Subcategory<select name="subcategory" id="venueSubcategoryCreate" required>${taxonomy.map(x=>`<option value="${esc(x.name)}" data-category="${esc(x.category)}">${esc(x.name)} · ${esc(x.category)}</option>`).join('')}</select></label>
    <div><button type="button" class="action" onclick="toggleAddSubcategory()">+ Add a new subcategory</button></div>
    <div id="newSubcategoryWrap" class="wide hidden subcat-create"><label>New subcategory name<input id="newSubcategoryName" maxlength="100" placeholder="e.g. Pickleball"></label><button type="button" class="action" onclick="createSubcategoryFromVenue()">Save shared subcategory</button><small class="muted">Once saved, it becomes available to every trainee and coach.</small></div>
    <label>Activity display name<input name="activity" id="venueActivity" placeholder="Optional — defaults to the selected subcategory"></label>
    <label>Slot price (INR)<input name="slotPrice" type="number" min="0" step="0.01" required></label>
    <label>Slot length (minutes)<input name="slotMinutes" type="number" value="60" min="15" max="720" required></label>
    <label>Players per slot<input name="maxCapacity" type="number" value="1" min="1" max="500" required><small class="muted">Use 1 for a private court or more for a group class.</small></label>
    <label>Opens<input name="openingTime" type="time" value="09:00" required></label><label>Closes<input name="closingTime" type="time" value="21:00" required></label>
    <label>Venue type<select name="outdoor"><option value="0">Indoor</option><option value="1">Outdoor</option></select></label>
    <label class="wide">Address<input name="address" id="venueAddress" required placeholder="Choose on the map or search an address"></label>
    <label class="wide">Description<textarea name="description" rows="3" placeholder="Facilities, equipment, access information…"></textarea></label>
    <label class="wide">Venue photo URLs (comma separated)<input name="imageUrls" placeholder="https://… , https://…"></label>
    <label class="wide">Upload photos (optional; requires configured Supabase Storage)<input name="photos" type="file" accept="image/png,image/jpeg,image/webp" multiple></label>
    <div class="wide"><button class="btn" id="publishVenueButton">Publish venue ↗</button></div>
  </form>`;
  const category=$('#venueCategoryCreate').value;const sub=$('#venueSubcategoryCreate');[...sub.options].forEach(o=>o.hidden=o.dataset.category!==category);if(sub.selectedOptions[0]?.hidden)sub.value=[...sub.options].find(o=>o.dataset.category===category)?.value||'';
  setTimeout(()=>initMap('venueMap',true),120);
}
async function refreshCreateSubcategories(){
  const category=$('#venueCategoryCreate').value;const list=await api('/subcategories?category='+encodeURIComponent(category));
  const sub=$('#venueSubcategoryCreate');sub.innerHTML=list.map(x=>`<option value="${esc(x.name)}">${esc(x.name)}</option>`).join('');
  if(!list.length)sub.innerHTML='<option value="">No subcategories yet — add one</option>';
}
function toggleAddSubcategory(){const el=$('#newSubcategoryWrap');if(el)el.classList.toggle('hidden')}
async function createSubcategoryFromVenue(){
  const category=$('#venueCategoryCreate').value,name=$('#newSubcategoryName').value.trim();if(!name)return toast('Enter a subcategory name first.');
  try{const row=await api('/subcategories',{method:'POST',body:JSON.stringify({category,name})});await refreshCreateSubcategories();$('#venueSubcategoryCreate').value=row.name;$('#newSubcategoryName').value='';$('#newSubcategoryWrap').classList.add('hidden');toast(`${row.name} is now shared with trainees and coaches.`)}catch(e){toast(e.message)}
}
async function checkVenueWeather(lat,lon,id){try{const d=await api(`/weather?lat=${lat}&lon=${lon}`);const prob=d.hourly?.precipitation_probability?.[0]??0;const el=$(`#weather-${id}`);if(el)el.innerHTML=`<div class="notice">Forecast: ${d.current?.temperature_2m??'—'}°C · Rain probability ${prob}%. ${prob>=50?'Consider an indoor alternative.':'Weather looks suitable at the current forecast hour.'}</div>`}catch(e){toast(e.message)}}
function mapPage(p){
  mapPickMode=false;
  const isOrg=mode==='organization';
  p.innerHTML=`<h3>${isOrg?'Your venue map':'Places around you'}</h3><p class="muted">${isOrg?'View your saved venue locations and check outdoor weather. Use Add a venue to publish another location.':'Search Athlora venue names, activities, subcategories or neighbourhoods. If no saved venue matches, Athlora will search the address on OpenStreetMap.'}</p>
  <div class="venue-controls"><input class="inline-input" id="mapSearch" placeholder="Search venue, activity, area or landmark" onkeydown="if(event.key==='Enter')searchMapPlaces()"><select id="mapCategory" onchange="refreshMapSubcategories()"><option value="All">All categories</option>${['Dance','Esports','Sports & Games','Combat Training'].map(x=>`<option>${x}</option>`).join('')}</select><select id="mapSubcategory"><option value="All">All subcategories</option></select><button onclick="searchMapPlaces()">Search</button><button onclick="useMyLocation()">My location</button>${isOrg?'<button onclick="goSection(\'addvenue\')">+ Add venue</button>':''}</div>
  <div id="venueMap" class="mapbox"></div><div id="mapResults" class="muted" style="margin:10px 0"></div><div id="mapVenueList"></div><div id="weatherResult"></div>`;
  setTimeout(async()=>{initMap('venueMap',false);await refreshMapSubcategories();const list=isOrg?await api('/my/venues'):await api('/venues');renderVenueMarkers(list);$('#mapVenueList').innerHTML=venueCards(list,isOrg);$('#mapResults').textContent=`${list.length} ${isOrg?'your saved':'published'} venue(s) shown on the map.`},150);
}
async function refreshMapSubcategories(){
  const category=$('#mapCategory')?.value||'All',sub=$('#mapSubcategory');if(!sub)return;
  const list=await api('/subcategories'+(category!=='All'?'?category='+encodeURIComponent(category):''));
  sub.innerHTML='<option value="All">All subcategories</option>'+list.map(x=>`<option value="${esc(x.name)}">${esc(x.name)} · ${esc(x.category)}</option>`).join('');
}
async function searchMapPlaces(){
  const q=$('#mapSearch')?.value.trim()||'',category=$('#mapCategory')?.value||'All',subcategory=$('#mapSubcategory')?.value||'All';
  const params=new URLSearchParams();if(q)params.set('q',q);if(category!=='All')params.set('category',category);if(subcategory!=='All')params.set('subcategory',subcategory);
  if(userGeo){params.set('lat',userGeo.lat);params.set('lon',userGeo.lon)}
  try{
    const list=mode==='organization'?await api('/my/venues'):await api('/venues?'+params.toString());
    const filtered=mode==='organization'?list.filter(v=>(!q||[v.name,v.activity,v.subcategory,v.address,v.category].some(x=>String(x||'').toLowerCase().includes(q.toLowerCase())))&&(category==='All'||v.category===category)&&(subcategory==='All'||v.subcategory===subcategory)):list;
    $('#mapVenueList').innerHTML=venueCards(filtered,mode==='organization');renderVenueMarkers(filtered);
    if(filtered.length){$('#mapResults').textContent=`${filtered.length} matching venue(s). Select a map pin or venue card for details.`;return}
    if(q){const found=await centerOnPlace(q,'venueMap');$('#mapResults').textContent=found?'No Athlora venue matches that text yet. The map is centred on the searched address.':'No venue or address match found. Try a nearby area or choose All.'}
    else $('#mapResults').textContent='No venues match the selected filters.';
  }catch(e){$('#mapResults').textContent=e.message;}
}
function initMap(targetId='venueMap',pickMode=false){
  const el=document.getElementById(targetId);if(!el)return;
  mapPickMode=pickMode;
  if(!window.L){el.innerHTML='<div class="empty">The map library could not load. Check your internet connection and refresh this page.</div>';return;}
  if(map){map.remove();map=null;mapMarker=null;mapMarkers=[];}
  map=L.map(el).setView(userGeo?[userGeo.lat,userGeo.lon]:[20.6,78.9],userGeo?13:5);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap contributors'}).addTo(map);
  if(pickMode){
    map.on('click',async e=>{
      picked={lat:e.latlng.lat,lng:e.latlng.lng};setPickedMarker(e.latlng);
      const status=$('#mapPickStatus');if(status)status.textContent=`Selected coordinates: ${picked.lat.toFixed(6)}, ${picked.lng.toFixed(6)} · Looking up address…`;
      try{const d=await fetch(`/api/reverse-geocode?lat=${picked.lat}&lon=${picked.lng}`).then(r=>{if(!r.ok)throw new Error('Reverse address lookup unavailable');return r.json()});if($('#venueAddress'))$('#venueAddress').value=d.display_name||`${picked.lat}, ${picked.lng}`;if(status)status.textContent=`Location selected: ${d.display_name||'Map pin saved'} · ${picked.lat.toFixed(5)}, ${picked.lng.toFixed(5)}`;}
      catch{if($('#venueAddress')&&!$('#venueAddress').value)$('#venueAddress').value=`${picked.lat.toFixed(6)}, ${picked.lng.toFixed(6)}`;if(status)status.textContent=`Map pin selected · ${picked.lat.toFixed(5)}, ${picked.lng.toFixed(5)}. You can enter the address manually.`;}
    });
  }
  setTimeout(()=>map?.invalidateSize(),250);
}
function setPickedMarker(point){if(!map)return;if(mapMarker)map.removeLayer(mapMarker);mapMarker=L.marker(point,{draggable:true}).addTo(map);mapMarker.on('dragend',async e=>{const pt=e.target.getLatLng();picked={lat:pt.lat,lng:pt.lng};const status=$('#mapPickStatus');if(status)status.textContent=`Pin moved to ${pt.lat.toFixed(5)}, ${pt.lng.toFixed(5)}. Updating address…`;try{const d=await fetch(`/api/reverse-geocode?lat=${pt.lat}&lon=${pt.lng}`).then(r=>r.json());if($('#venueAddress'))$('#venueAddress').value=d.display_name||`${pt.lat}, ${pt.lng}`}catch{}if(status)status.textContent=`Selected: ${pt.lat.toFixed(5)}, ${pt.lng.toFixed(5)}`;});}
function renderVenueMarkers(list){
  if(!map||!window.L)return;window.__athloraVenueIndex=Object.fromEntries(list.map(v=>[v.id,v]));mapMarkers.forEach(m=>map.removeLayer(m));mapMarkers=[];
  list.forEach(v=>{if(v.latitude==null||v.longitude==null)return;const marker=L.marker([Number(v.latitude),Number(v.longitude)]).addTo(map).bindPopup(`<b>${esc(v.name)}</b><br>${esc(v.subcategory||v.activity)}<br>${esc(v.address)}<br><button onclick="focusVenue(${v.id})">View venue</button>`);mapMarkers.push(marker)});
  if(mapMarkers.length){const group=L.featureGroup(mapMarkers);map.fitBounds(group.getBounds().pad(.18),{maxZoom:14})}
  else if(userGeo)map.setView([userGeo.lat,userGeo.lon],13);
}
function focusVenue(id){const card=$(`#venue-card-${id}`);if(card){card.scrollIntoView({behavior:'smooth',block:'center'});card.style.outline='2px solid #4c9279';setTimeout(()=>card.style.outline='',1800)}const marker=mapMarkers.find(m=>{const ll=m.getLatLng();const v=window.__athloraVenueIndex?.[id];return v&&ll.lat===Number(v.latitude)&&ll.lng===Number(v.longitude)});if(marker)marker.openPopup()}
async function centerOnPlace(q,targetId='venueMap'){
  try{const result=await api('/geocode?q='+encodeURIComponent(q));if(!result.length)return false;const x=result[0],lat=Number(x.lat),lon=Number(x.lon);if(!map)initMap(targetId,false);map.setView([lat,lon],14);if(mapMarker)map.removeLayer(mapMarker);mapMarker=L.marker([lat,lon]).addTo(map).bindPopup(esc(x.display_name||q)).openPopup();return true}catch(e){toast(`Place search failed: ${e.message}`);return false}
}
async function geocodePlace(inputId='placeSearch'){
  const q=document.getElementById(inputId)?.value.trim();if(!q)return toast('Enter an address, area or landmark first.');
  try{const a=await api('/geocode?q='+encodeURIComponent(q));if(!a.length)return toast('No matching address found. Try including the city and state.');const x=a[0],lat=Number(x.lat),lon=Number(x.lon);if(!map)initMap('venueMap',true);picked={lat,lng:lon};map.setView([lat,lon],16);setPickedMarker({lat,lng:lon});if($('#venueAddress'))$('#venueAddress').value=x.display_name||q;const status=$('#mapPickStatus');if(status)status.textContent=`Address selected: ${x.display_name||q} · ${lat.toFixed(5)}, ${lon.toFixed(5)}`;toast('Address found. Confirm the pin on the map before publishing.');}
  catch(e){toast(`Address search unavailable: ${e.message}`)}
}
function geocodeMap(){return searchMapPlaces()}
function useMyLocation(){
  if(!navigator.geolocation)return toast('Browser location is not available.');
  navigator.geolocation.getCurrentPosition(async pos=>{
    userGeo={lat:pos.coords.latitude,lon:pos.coords.longitude};picked={lat:userGeo.lat,lng:userGeo.lon};
    if(map){map.setView([userGeo.lat,userGeo.lon],14);if(mapPickMode)setPickedMarker({lat:userGeo.lat,lng:userGeo.lon});else{if(mapMarker)map.removeLayer(mapMarker);mapMarker=L.circleMarker([userGeo.lat,userGeo.lon],{radius:8,color:'#17604a'}).addTo(map)}}
    try{const d=await fetch(`/api/reverse-geocode?lat=${userGeo.lat}&lon=${userGeo.lon}`).then(r=>r.json());const address=d.display_name||'Current location';if($('#venueAddress'))$('#venueAddress').value=address;const status=$('#mapPickStatus');if(status)status.textContent=`Location selected: ${address}`;if($('#mapResults'))$('#mapResults').textContent=`Map centred on ${address}.`;}catch{}
    if(mode==='organization'&&mapPickMode){const status=$('#mapPickStatus');if(status)status.textContent=`Your location selected: ${userGeo.lat.toFixed(5)}, ${userGeo.lon.toFixed(5)}. Check the pin before publishing.`;}
    else if(section==='venues'){await searchVenues()}else if(section==='map'){await searchMapPlaces()}
    if($('#weatherResult'))loadWeather(userGeo.lat,userGeo.lon);
    toast('Your location is selected.');
  },()=>toast('Location permission was not granted. Please allow location access or search an address.'),{enableHighAccuracy:true,timeout:12000,maximumAge:60000});
}
async function loadWeather(lat,lon){try{const d=await api(`/weather?lat=${lat}&lon=${lon}`);const prob=d.hourly?.precipitation_probability?.[0]??0;const el=$('#weatherResult');if(el)el.innerHTML=`<div class="notice">Weather · ${d.current?.temperature_2m??'—'}°C · Rain now ${d.current?.rain??0} mm · Next-hour rain likelihood ${prob}%. ${prob>=50?'Outdoor plans may need an indoor alternative.':'Check the latest forecast before travelling.'}</div>`}catch(e){const el=$('#weatherResult');if(el)el.innerHTML=`<div class="notice">Weather service unavailable: ${esc(e.message)}</div>`}}
async function toggleVenue(id,isActive){try{await api(`/venues/${id}`,{method:'PATCH',body:JSON.stringify({isActive:!!isActive})});toast(isActive?'Venue published.':'Venue unpublished.');goSection('myvenues')}catch(e){toast(e.message)}}
async function editVenue(id){
  try{
    const rows=await api('/my/venues'),v=rows.find(x=>Number(x.id)===Number(id));if(!v)return toast('Venue not found.');
    const taxonomy=await api('/subcategories?category='+encodeURIComponent(v.category));
    const images=Array.isArray(v.images)?v.images.join(', '):'';
    document.getElementById('editVenueOverlay')?.remove();
    document.body.insertAdjacentHTML('beforeend',`<div class="auth-overlay open" id="editVenueOverlay" onclick="if(event.target===this)closeEditVenue()"><div class="authbox" style="max-width:860px;max-height:92vh;overflow:auto"><div class="authhead"><div><div class="pill">ORGANIZATION VENUE</div><h2>Edit venue</h2></div><button class="xbtn" onclick="closeEditVenue()">×</button></div><p class="sub">Update the venue details or move its map pin. Changes are reflected in discovery after saving.</p><div class="maptools"><input class="inline-input" id="placeSearch" placeholder="Search a new address or landmark"><button type="button" onclick="geocodePlace('placeSearch')">Find address</button><button type="button" onclick="useMyLocation()">Use my location</button></div><div id="editVenueMap" class="mapbox"></div><div id="mapPickStatus" class="location-status">Current location pin loaded.</div><form class="formgrid" onsubmit="saveVenueEdit(event,${v.id})"><label>Venue name<input name="name" required value="${esc(v.name)}"></label><label>Subcategory<select name="subcategory">${taxonomy.map(x=>`<option value="${esc(x.name)}" ${x.name===v.subcategory?'selected':''}>${esc(x.name)}</option>`).join('')}</select></label><label>Price per slot (INR)<input name="slotPrice" type="number" min="0" step="0.01" value="${Number(v.slot_price)}" required></label><label>Players per slot<input name="maxCapacity" type="number" min="1" max="500" value="${Number(v.max_capacity||1)}" required></label><label>Opens<input name="openingTime" type="time" value="${String(v.opening_time||'09:00').slice(0,5)}" required></label><label>Closes<input name="closingTime" type="time" value="${String(v.closing_time||'21:00').slice(0,5)}" required></label><label>Slot length (minutes)<input name="slotMinutes" type="number" min="15" max="720" value="${Number(v.slot_minutes||60)}" required></label><label>Venue type<select name="outdoor"><option value="0" ${v.outdoor?'':'selected'}>Indoor</option><option value="1" ${v.outdoor?'selected':''}>Outdoor</option></select></label><label class="wide">Address<input name="address" id="venueAddress" value="${esc(v.address)}" required></label><label class="wide">Description<textarea name="description" rows="3">${esc(v.description||'')}</textarea></label><label class="wide">Photo URLs (comma separated)<input name="imageUrls" value="${esc(images)}"></label><div class="wide"><button class="btn" id="editVenueSave">Save venue changes ↗</button></div></form></div></div>`);
    picked={lat:Number(v.latitude),lng:Number(v.longitude)};mapPickMode=true;setTimeout(()=>{initMap('editVenueMap',true);map.setView([picked.lat,picked.lng],15);setPickedMarker({lat:picked.lat,lng:picked.lng});const st=$('#mapPickStatus');if(st)st.textContent=`Current pin: ${picked.lat.toFixed(5)}, ${picked.lng.toFixed(5)}. Click or drag to change it.`},140);
  }catch(e){toast(e.message)}
}
function closeEditVenue(){document.getElementById('editVenueOverlay')?.remove();mapPickMode=false;picked=null}
async function saveVenueEdit(e,id){
  e.preventDefault();if(!picked)return toast('Select the venue location on the map before saving.');
  const f=new FormData(e.target),button=$('#editVenueSave');button.disabled=true;button.textContent='Saving…';
  try{const images=String(f.get('imageUrls')||'').split(',').map(x=>x.trim()).filter(Boolean);await api(`/venues/${id}`,{method:'PATCH',body:JSON.stringify({name:f.get('name'),subcategory:f.get('subcategory'),slotPrice:Number(f.get('slotPrice')),maxCapacity:Number(f.get('maxCapacity')),openingTime:f.get('openingTime'),closingTime:f.get('closingTime'),slotMinutes:Number(f.get('slotMinutes')),outdoor:f.get('outdoor')==='1',address:f.get('address'),description:f.get('description'),images,latitude:picked.lat,longitude:picked.lng})});closeEditVenue();toast('Venue details and map pin updated.');goSection('myvenues')}
  catch(err){toast(err.message);button.disabled=false;button.textContent='Save venue changes ↗'}
}
async function saveVenue(e){
  e.preventDefault();
  if(!picked||!Number.isFinite(Number(picked.lat))||!Number.isFinite(Number(picked.lng))){toast('Choose the exact venue location by searching an address or clicking the map first.');$('#mapPickStatus')?.scrollIntoView({behavior:'smooth',block:'center'});return}
  const f=new FormData(e.target),button=$('#publishVenueButton');if(button){button.disabled=true;button.textContent='Publishing…'}
  try{
    const images=String(f.get('imageUrls')||'').split(',').map(x=>x.trim()).filter(Boolean);
    for(const file of [...(e.target.photos?.files||[])]){
      const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file)});
      const uploaded=await api('/media/upload',{method:'POST',body:JSON.stringify({fileName:file.name,contentType:file.type,base64:data})});images.push(uploaded.publicUrl);
    }
    const subcategory=f.get('subcategory');
    await api('/venues',{method:'POST',body:JSON.stringify({name:f.get('name'),category:f.get('category'),subcategory,activity:f.get('activity')||subcategory,slotPrice:Number(f.get('slotPrice')),slotMinutes:Number(f.get('slotMinutes')),maxCapacity:Number(f.get('maxCapacity')||1),openingTime:f.get('openingTime')||'09:00',closingTime:f.get('closingTime')||'21:00',operatingDays:[0,1,2,3,4,5,6],outdoor:f.get('outdoor')==='1',address:f.get('address'),description:f.get('description'),latitude:Number(picked.lat),longitude:Number(picked.lng),images})});
    toast('Venue saved. It is now available to trainees and coaches under its shared subcategory.');picked=null;mapPickMode=false;goSection('myvenues');
  }catch(err){toast(err.message);if(button){button.disabled=false;button.textContent='Publish venue ↗'}}
}
function ensureBookingModal(){
  let modal=$('#bookingPicker');if(modal)return modal;
  document.body.insertAdjacentHTML('beforeend',`<div class="auth-overlay" id="bookingPicker" onclick="if(event.target===this)closeBookingPicker()"><div class="authbox booking-picker"><div class="authhead"><div><div class="pill">BOOK WITH ATHLORA</div><h2 id="bookingPickerTitle">Choose a time</h2></div><button class="xbtn" onclick="closeBookingPicker()">×</button></div><p class="sub" id="bookingPickerSub">Select a date, then tap an available slot.</p><div class="formgrid"><label>Date<input type="date" id="bookingDate" min="${new Date().toISOString().slice(0,10)}" onchange="loadBookingSlots()"></label><label id="partySizeWrap" class="hidden">Number of players<input type="number" id="bookingPartySize" min="1" value="1"></label><div><b>Available times</b><div class="booking-slots" id="bookingSlots"><div class="empty">Choose a date to see available times.</div></div></div><div class="notice" id="bookingSelectionSummary">Choose an available time to continue.</div><button class="btn" id="confirmBookingButton" disabled onclick="confirmBookingSelection()">Send request ↗</button></div></div></div>`);
  return $('#bookingPicker');
}
function openBookingPicker(kind,id,activity){
  if(!me){openAuth('login');return}
  bookingDraft={kind,id,activity,slot:null,capacity:1,venue:window.__athloraVenueIndex?.[id]||null};
  ensureBookingModal().classList.add('open');
  $('#bookingPickerTitle').textContent=kind==='coach'?'Request a coaching session':'Request a venue slot';$('#confirmBookingButton').textContent='Send request ↗';
  $('#bookingPickerSub').textContent=kind==='coach'?'Choose a date and one of the coach’s published 60-minute slots.':'Choose a date and an available venue slot.';
  $('#partySizeWrap').classList.toggle('hidden',kind!=='venue');$('#bookingPartySize').value=1;$('#bookingSlots').innerHTML='<div class="empty">Choose a date to see available times.</div>';$('#bookingSelectionSummary').textContent='Choose an available time to continue.';$('#confirmBookingButton').disabled=true;
  const date=$('#bookingDate');const tomorrow=new Date();tomorrow.setDate(tomorrow.getDate()+1);date.value=[tomorrow.getFullYear(),String(tomorrow.getMonth()+1).padStart(2,'0'),String(tomorrow.getDate()).padStart(2,'0')].join('-');loadBookingSlots();
}
function closeBookingPicker(){const m=$('#bookingPicker');if(m)m.classList.remove('open')}
async function loadBookingSlots(){
  if(!bookingDraft)return;
  const date=$('#bookingDate').value;if(!date)return;
  $('#bookingSlots').innerHTML='<div class="muted">Checking availability…</div>';bookingDraft.slot=null;$('#confirmBookingButton').disabled=true;
  try{
    const slots=await api(bookingDraft.kind==='coach'?`/coaches/${bookingDraft.id}/slots?date=${encodeURIComponent(date)}`:`/venues/${bookingDraft.id}/slots?date=${encodeURIComponent(date)}`);
    if(!slots.length){$('#bookingSlots').innerHTML='<div class="empty">No slots are published for this date. Choose another date.</div>';return}
    $('#bookingSlots').innerHTML=slots.map((x,i)=>`<button type="button" class="slot-option ${x.available?'':'disabled'}" ${x.available?`onclick="selectBookingSlot(${i})"`: 'disabled'} data-slot-index="${i}">${new Date(x.startAt).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'})}${x.remaining!=null?`<small>${x.remaining} place(s) left</small>`:''}</button>`).join('');bookingDraft.slots=slots;
  }catch(e){$('#bookingSlots').innerHTML=`<div class="empty">${esc(e.message)}</div>`}
}
async function selectBookingSlot(index){
  if(!bookingDraft?.slots?.[index]?.available)return;bookingDraft.slot=bookingDraft.slots[index];document.querySelectorAll('.slot-option').forEach(b=>b.classList.toggle('selected',Number(b.dataset.slotIndex)===index));
  let summary=`Selected: ${new Date(bookingDraft.slot.startAt).toLocaleString()}`;
  const v=bookingDraft.venue;
  if(bookingDraft.kind==='venue'&&v?.outdoor){summary+=' · checking outdoor weather…';$('#bookingSelectionSummary').textContent=summary;try{const d=await api(`/weather?lat=${v.latitude}&lon=${v.longitude}`);const iso=bookingDraft.slot.startAt.slice(0,13).replace('T','T');const idx=(d.hourly?.time||[]).findIndex(t=>t.slice(0,13)===iso);if(idx>=0){const prob=Number(d.hourly.precipitation_probability?.[idx]||0);const temp=d.hourly.temperature_2m?.[idx];summary+=`\nOutdoor forecast: ${prob}% rain${temp!=null?`, ${temp}°C`:''}. ${prob>=50?'Weather advisory: consider an indoor alternative.':'Check the forecast again closer to the session.'}`}else summary+='\nWeather forecast is not available for this time.'}catch{summary+='\nWeather forecast is temporarily unavailable.'}}
  else if(bookingDraft.kind==='venue'&&v&&!v.outdoor)summary+=' · Indoor venue — weather does not affect this booking.';
  $('#bookingSelectionSummary').textContent=summary;$('#confirmBookingButton').disabled=false;
}
async function confirmBookingSelection(){
  if(!bookingDraft?.slot)return toast('Choose an available time first.');
  const kind=bookingDraft.kind,slot=bookingDraft.slot;
  const partySize=kind==='venue'?Math.max(1,Number($('#bookingPartySize').value||1)):1;
  const url=bookingDraft.isReschedule?`/bookings/${bookingDraft.bookingId}/reschedule`:kind==='coach'?'/bookings/coaching':'/bookings/venue';
  const body=bookingDraft.isReschedule?{startAt:slot.startAt,endAt:slot.endAt}:kind==='coach'?{coachId:bookingDraft.id,activity:bookingDraft.activity,startAt:slot.startAt,endAt:slot.endAt}:{venueId:bookingDraft.id,activity:bookingDraft.activity,startAt:slot.startAt,endAt:slot.endAt,partySize};
  $('#confirmBookingButton').disabled=true;
  try{
    const result=await api(url,{method:'POST',body:JSON.stringify(body)});closeBookingPicker();
    toast(bookingDraft.isReschedule?'Reschedule request sent to the coach or venue organization.':`Request ${result.bookingCode} sent. The slot is held while the owner responds.`);
    if($('#account').classList.contains('visible'))goSection(bookingDraft.isReschedule?'reschedules':'bookings');
    bookingDraft=null;
  }catch(e){toast(e.message);await loadBookingSlots()}
}
async function requestCoach(id,activity){openBookingPicker('coach',id,activity)}
async function bookVenue(id,activity){openBookingPicker('venue',id,activity)}
async function bookings(p){const b=await api('/bookings');p.innerHTML=`<h3>Booking history</h3><p class="muted">Pending, accepted, declined, completed and cancelled records remain in your account. Coaching chat is available after the coach accepts the session; Esports chat is available after a friend request is accepted.</p>${b.length?`<table class="data-table"><thead><tr><th>BOOKING</th><th>ACTIVITY</th><th>DATE</th><th>STATUS</th><th>AMOUNT</th><th>PASS</th><th>ACTION</th></tr></thead><tbody>${b.map(x=>`<tr><td>${esc(x.booking_code)}</td><td>${esc(x.activity)}<br><small>${esc(x.coach_name||x.venue_name||'')}</small></td><td>${new Date(x.start_at).toLocaleString()}</td><td>${esc(x.status)}</td><td>₹${Number(x.amount).toLocaleString('en-IN')}</td><td><button class="action" onclick="showBookingQr('${esc(x.booking_code)}')">QR pass</button></td><td>${x.status==='accepted'&&x.trainee_id===me.id&&x.payment_status!=='captured'?`<button class="action" onclick="payBooking(${x.id})">Pay by QR</button>`:''}${x.booking_type==='venue'&&mode==='organization'&&x.organization_id===me.id&&x.status==='pending'?`<button class="action" onclick="decision(${x.id},'accepted')">Accept</button><button class="action danger" onclick="decision(${x.id},'declined')">Decline</button>`:''}${['accepted','pending'].includes(x.status)&&x.trainee_id===me.id?`<button class="action" onclick="reschedule(${x.id})">Reschedule</button>`:''}${x.booking_type==='coaching'&&['accepted','completed'].includes(x.status)?`<button class="action" onclick="startBookingChat(${x.id})">Message ${x.trainee_id===me.id?'coach':'trainee'}</button>`:''}</td></tr>`).join('')}</tbody></table>`:'<div class="empty">No bookings yet. Once you request or receive a booking, it will appear here.</div>'}`}
async function calendarView(p){const rows=await api('/bookings');const future=rows.filter(x=>new Date(x.end_at)>=new Date()).sort((a,b)=>new Date(a.start_at)-new Date(b.start_at));p.innerHTML=`<h3>Calendar</h3><p class="muted">Your upcoming coaching sessions, venue slots and booking requests in one consistent calendar view.</p>${future.length?future.map(x=>`<div class="stat" style="margin:10px 0"><div class="card-meta"><span>${esc(x.booking_type==='coaching'?'COACHING':'VENUE')}</span><span>${esc(x.status)}</span></div><b>${new Date(x.start_at).toLocaleString()}</b><p class="muted">${esc(x.activity)} · ${esc(x.coach_name||x.venue_name||'')}</p></div>`).join(''):'<div class="empty">No upcoming calendar items yet.</div>'}`}
async function transactionsView(p){
  const d=await api('/transactions');const rows=d.entries||[];
  p.innerHTML=`<h3>Transaction history</h3><p class="muted">A record of captured payments, ledger credits, debits and payment states for your current account mode.</p><div class="stats"><div class="stat"><small>${mode==='trainee'||mode==='play'?'TOTAL CAPTURED PAYMENTS':'LEDGER BALANCE'}</small><strong>₹${Number(d.balance||0).toLocaleString('en-IN')}</strong></div><div class="stat"><small>RECORDS</small><strong>${rows.length}</strong></div><div class="stat"><small>ACCOUNT VIEW</small><strong>${esc(mode)}</strong></div></div><div class="maptools"><input class="inline-input" id="transactionQ" placeholder="Search booking reference or activity" oninput="filterTransactions()"><select id="transactionStatus" onchange="filterTransactions()"><option value="All">All statuses</option><option>captured</option><option>created</option><option>failed</option><option>cancelled</option><option>refunded</option><option>credit</option><option>debit</option></select><button onclick="exportTransactions()">Export CSV</button></div><div id="transactionTable">${transactionTable(rows)}</div>`;
  window._athloraTransactions=rows;
}
function transactionTable(rows){if(!rows.length)return '<div class="empty">No transaction history yet. Verified provider payments or clearly labelled demo QR records will appear here.</div>';return `<table class="data-table"><thead><tr><th>DATE</th><th>REFERENCE</th><th>DETAIL</th><th>METHOD</th><th>AMOUNT</th><th>STATUS</th></tr></thead><tbody>${rows.map(x=>`<tr><td>${x.created_at?new Date(x.created_at).toLocaleString():'—'}</td><td>${esc(x.booking_code||'—')}</td><td>${esc(x.description||x.activity||x.memo||x.booking_type||'Payment')}${x.failure_reason?`<small class="muted">${esc(x.failure_reason)}</small>`:''}</td><td>${x.provider==='demo_qr'?'DEMO QR':esc(x.payment_method||x.provider||'—')}</td><td>₹${Number(x.amount||0).toLocaleString('en-IN')}</td><td>${x.provider==='demo_qr'&&x.payment_status==='captured'?'Paid (DEMO)':x.provider==='demo_qr'&&x.payment_status==='cancelled'?'Not paid (DEMO)':esc(x.payment_status||x.transaction_type||'—')}</td></tr>`).join('')}</tbody></table>`}
function filterTransactions(){const rows=window._athloraTransactions||[],q=($('#transactionQ')?.value||'').toLowerCase(),st=$('#transactionStatus')?.value||'All';$('#transactionTable').innerHTML=transactionTable(rows.filter(x=>(!q||[x.booking_code,x.description,x.activity,x.memo].join(' ').toLowerCase().includes(q))&&(st==='All'||(x.payment_status||x.transaction_type)===st)))}
function exportTransactions(){const rows=window._athloraTransactions||[];if(!rows.length)return toast('There are no transactions to export.');const cols=['created_at','booking_code','description','activity','amount','payment_status','transaction_type'];const csv=[cols.join(','),...rows.map(r=>cols.map(k=>'"'+String(r[k]??'').replaceAll('"','""')+'"').join(','))].join('\n');const blob=new Blob([csv],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='athlora-transactions.csv';a.click();URL.revokeObjectURL(a.href)}
async function payments(p){const rows=await api('/payments');p.innerHTML=`<h3>Payments</h3><p class="muted">DEMO QR payments are simulations only. No real money or UPI transfer is made.</p>${rows.length?`<table class="data-table"><tr><th>BOOKING</th><th>DATE</th><th>AMOUNT</th><th>METHOD</th><th>STATUS</th></tr>${rows.map(x=>`<tr><td>${esc(x.booking_code)}<br><small>${esc(x.activity)}</small></td><td>${new Date(x.created_at).toLocaleString()}</td><td>₹${Number(x.amount).toLocaleString('en-IN')}</td><td>${x.provider==='demo_qr'?'DEMO QR':esc(x.payment_method||x.provider||'—')}</td><td>${x.provider==='demo_qr'&&x.status==='captured'?'Paid (DEMO)':x.provider==='demo_qr'&&x.status==='cancelled'?'Not paid (DEMO)':esc(x.status)}</td></tr>`).join('')}</table>`:'<div class="empty">No payment records yet.</div>'}` }

async function requests(p){const b=await api('/bookings');const rows=b.filter(x=>Number(x.coach_id)===Number(me.id)&&['pending','reschedule_pending'].includes(x.status));p.innerHTML=`<h3>Booking requests</h3><p class="muted">Accept or decline requests. A coaching payment becomes available only after acceptance.</p>${rows.length?`<table class="data-table"><tr><th>TRAINEE</th><th>ACTIVITY</th><th>TIME</th><th>STATUS</th><th></th></tr>${rows.map(x=>`<tr><td>${esc(x.trainee_name)}</td><td>${esc(x.activity)}</td><td>${new Date(x.start_at).toLocaleString()}</td><td>${esc(x.status)}</td><td>${x.status==='pending'?`<button class="action" onclick="decision(${x.id},'accepted')">Accept</button><button class="action danger" onclick="decision(${x.id},'declined')">Decline</button>`:'Manage in Reschedule requests'}</td></tr>`).join('')}</table>`:'<div class="empty">No pending requests.</div>'}`}
async function decision(id,decision){try{await api(`/bookings/${id}/decision`,{method:'PATCH',body:JSON.stringify({decision})});toast('Booking updated.');loadSection()}catch(e){toast(e.message)}}
async function rescheduleRequests(p){const r=await api('/reschedules');const trainee=['trainee','play'].includes(mode);p.innerHTML=`<h3>Reschedule requests</h3><p class="muted">Only trainees initiate rescheduling. Coaches and venue organizations can accept or decline.</p>${r.length?`<table class="data-table"><tr><th>BOOKING</th><th>PROPOSED TIME</th><th>STATUS</th><th></th></tr>${r.map(x=>`<tr><td>${esc(x.booking_code)}</td><td>${new Date(x.proposed_start).toLocaleString()}</td><td>${esc(x.status)}</td><td>${!trainee&&x.status==='pending'?`<button class="action" onclick="rescheduleDecision(${x.id},'accepted')">Accept</button><button class="action danger" onclick="rescheduleDecision(${x.id},'declined')">Decline</button>`:''}</td></tr>`).join('')}</table>`:'<div class="empty">No reschedule requests waiting for you.</div>'}`}
async function rescheduleDecision(id,decision){try{await api(`/reschedules/${id}`,{method:'PATCH',body:JSON.stringify({decision})});toast('Reschedule request updated.');loadSection()}catch(e){toast(e.message)}}
async function reschedule(id){
  try{
    const rows=await api('/bookings');const b=rows.find(x=>Number(x.id)===Number(id));
    if(!b||Number(b.trainee_id)!==Number(me.id))return toast('Only the trainee who owns this booking can reschedule it.');
    const kind=b.booking_type==='coaching'?'coach':'venue',resourceId=kind==='coach'?b.coach_id:b.venue_id;
    let venue=null;if(kind==='venue')venue=await api(`/venues/${b.venue_id}`);
    bookingDraft={kind,id:resourceId,activity:b.activity,slot:null,capacity:Number(venue?.max_capacity||1),venue,isReschedule:true,bookingId:b.id,originalDuration:(new Date(b.end_at)-new Date(b.start_at))};
    ensureBookingModal().classList.add('open');
    $('#bookingPickerTitle').textContent='Choose a new time';
    $('#bookingPickerSub').textContent=`Reschedule ${b.booking_code}. Choose a new date and available slot; the original booking remains in place until the request is approved.`;
    $('#partySizeWrap').classList.add('hidden');$('#bookingSelectionSummary').textContent='Choose a new available time.';$('#confirmBookingButton').textContent='Send reschedule request ↗';$('#confirmBookingButton').disabled=true;
    const date=$('#bookingDate'),tomorrow=new Date();tomorrow.setDate(tomorrow.getDate()+1);date.value=[tomorrow.getFullYear(),String(tomorrow.getMonth()+1).padStart(2,'0'),String(tomorrow.getDate()).padStart(2,'0')].join('-');
    await loadBookingSlots();
  }catch(e){toast(e.message)}
}
async function startBookingChat(bookingId){
  try{const d=await api('/conversations',{method:'POST',body:JSON.stringify({bookingId})});goSection('messages');setTimeout(async()=>{const rows=await api('/conversations');const c=rows.find(x=>Number(x.id)===Number(d.id));if(c)openConversation(c.id,c.other_name)},250)}catch(e){toast(e.message)}
}
async function notifications(p){const n=await api('/notifications');p.innerHTML=`<h3>Notifications</h3>${n.length?n.map(x=>`<div style="padding:14px 0;border-bottom:1px solid var(--line)"><b>${esc(x.title)}</b><p class="muted">${esc(x.body)}</p><small>${new Date(x.created_at).toLocaleString()}</small>${!x.read_at?` <button class="action" onclick="readNotification(${x.id})">Mark read</button>`:''}</div>`).join(''):'<div class="empty">No notifications yet.</div>'}`}
async function readNotification(id){await api(`/notifications/${id}/read`,{method:'PATCH'});loadSection()}
async function availability(p){const saved=await api('/coaches/availability');const pHTML=`<h3>Coach availability</h3><p class="muted">Set weekly time windows. Booking requests outside these windows are rejected automatically.</p><div class="notice">Availability uses the time zone supplied by the browser when you create a booking. Set your recurring slots carefully.</div><form class="formgrid" onsubmit="saveAvailability(event)"><div class="two-col">${['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'].map((d,i)=>`<label><span><input type="checkbox" name="day${i}"> ${d}</span><span style="display:flex;gap:6px"><input type="time" name="start${i}" value="09:00"><input type="time" name="end${i}" value="18:00"></span></label>`).join('')}</div><button class="btn">Save weekly availability</button></form>`;p.innerHTML=pHTML;saved.forEach(x=>{const d=p.querySelector(`[name=day${x.weekday}]`);if(d){d.checked=true;p.querySelector(`[name=start${x.weekday}]`).value=String(x.start_time).slice(0,5);p.querySelector(`[name=end${x.weekday}]`).value=String(x.end_time).slice(0,5)}})}
async function saveAvailability(e){e.preventDefault();const f=new FormData(e.target),slots=[];for(let i=0;i<7;i++)if(f.has('day'+i))slots.push({weekday:i,start:f.get('start'+i),end:f.get('end'+i)});try{await api('/coaches/availability',{method:'PUT',body:JSON.stringify({slots})});toast('Availability saved.')}catch(e){toast(e.message)}}
async function coachProfile(p){
  const taxonomy=await api('/subcategories');
  const groups=['Dance','Esports','Sports & Games','Combat Training'];
  p.innerHTML=`<h3>Coach profile</h3><p class="muted">Select the activities you coach. Organization-added subcategories appear here automatically and are also used by trainee discovery.</p>
  <form class="formgrid" onsubmit="saveCoachProfile(event)"><label>Headline<input name="headline" placeholder="Certified football coach"></label><label>Years of experience<input type="number" name="experienceYears" min="0" value="0"></label><label>Hourly rate (INR)<input type="number" name="hourlyRate" min="0" value="0"></label>
  <label class="wide">Activities / subcategories<select name="activities" id="coachActivities" multiple size="9" required>${groups.map(g=>{const items=taxonomy.filter(x=>x.category===g);return `<optgroup label="${esc(g)}">${items.map(x=>`<option value="${esc(x.name)}" data-category="${esc(x.category)}">${esc(x.name)}</option>`).join('')}</optgroup>`}).join('')}</select><small class="muted">Hold Ctrl to select multiple activities on Windows.</small></label>
  <label class="wide">Categories you coach<select name="categories" id="coachCategories" multiple size="4">${groups.map(x=>`<option>${x}</option>`).join('')}</select><small class="muted">Select the categories that match the activities above.</small></label><button class="btn">Publish coach profile</button></form>`;
}
async function saveCoachProfile(e){
  e.preventDefault();const f=new FormData(e.target),activitySelect=e.target.elements.activities,categoriesSelect=e.target.elements.categories;
  const activities=[...activitySelect.selectedOptions].map(x=>x.value),categories=[...categoriesSelect.selectedOptions].map(x=>x.value);
  try{await api('/coaches/profile',{method:'PUT',body:JSON.stringify({headline:f.get('headline'),experienceYears:f.get('experienceYears'),hourlyRate:f.get('hourlyRate'),activities,categories})});toast('Coach profile published with the shared activity list.')}catch(e){toast(e.message)}
}
async function earnings(p){const d=await api('/coach/earnings');p.innerHTML=`<h3>Coach earnings</h3><p class="muted">The coach share is recorded only after a payment is captured. Actual bank payouts require marketplace payout onboarding with the payment provider.</p><div class="stat"><small>COACH SHARE BALANCE (LEDGER)</small><strong>₹${Number(d.balance).toLocaleString('en-IN')}</strong></div><canvas id="ledgerChart" height="100"></canvas>${d.entries.length?`<table class="data-table"><tr><th>DATE</th><th>AMOUNT</th><th>DETAIL</th></tr>${d.entries.map(x=>`<tr><td>${new Date(x.created_at).toLocaleDateString()}</td><td>₹${Number(x.amount).toLocaleString('en-IN')}</td><td>${esc(x.memo)}</td></tr>`).join('')}</table>`:'<div class="empty">No captured coaching payments yet.</div>'}`;drawLedgerChart(d.entries,'ledgerChart')}
function drawLedgerChart(entries,id){if(!window.Chart||!entries.length)return;const sorted=[...entries].reverse();let total=0;const labels=[],values=[];sorted.forEach(x=>{total+=x.entry_type==='debit'?-Number(x.amount):Number(x.amount);labels.push(new Date(x.created_at).toLocaleDateString());values.push(total)});const c=document.getElementById(id);if(c)new Chart(c,{type:'line',data:{labels,datasets:[{label:'Ledger balance (₹)',data:values,tension:.3,fill:true}]},options:{responsive:true,plugins:{legend:{display:false}},scales:{y:{beginAtZero:true}}}})}
async function credits(p){const d=await api('/ledger');p.innerHTML=`<h3>Organization credits</h3><p class="muted">Real credits are added only after verified payment capture. Venue slots credit 100% to the organization; coaching payments credit the configured platform organization 40%.</p><div class="stat"><small>AVAILABLE LEDGER BALANCE</small><strong>₹${Number(d.balance).toLocaleString('en-IN')}</strong></div><canvas id="ledgerChart" height="100"></canvas>${d.entries.length?`<table class="data-table"><tr><th>DATE</th><th>ENTRY</th><th>AMOUNT</th><th>NOTE</th></tr>${d.entries.map(x=>`<tr><td>${new Date(x.created_at).toLocaleDateString()}</td><td>${x.entry_type}</td><td>₹${Number(x.amount).toLocaleString('en-IN')}</td><td>${esc(x.memo)}</td></tr>`).join('')}</table>`:'<div class="empty">No captured payments have been credited yet.</div>'}`;drawLedgerChart(d.entries,'ledgerChart')}
function showBookingQr(code){const old=document.getElementById('qrOverlay');if(old)old.remove();document.body.insertAdjacentHTML('beforeend',`<div id="qrOverlay" class="auth-overlay open" onclick="if(event.target===this)this.remove()"><div class="authbox" style="text-align:center"><div class="authhead"><b>Booking pass</b><button class="xbtn" onclick="document.getElementById('qrOverlay').remove()">×</button></div><div id="qrCode" style="display:flex;justify-content:center;padding:20px"></div><b>${esc(code)}</b><p class="muted">Show this booking reference at the venue. This QR is an identifier, not proof of payment.</p></div></div>`);if(window.QRCode)new QRCode(document.getElementById('qrCode'),{text:code,width:190,height:190});else toast('QR library could not load. Booking code: '+code)}
async function payBooking(id){
  try{const d=await api('/demo-payments/create',{method:'POST',body:JSON.stringify({bookingId:id})});showDemoPaymentQr(d)}catch(e){toast(e.message)}
}
function showDemoPaymentQr(d){
  const old=document.getElementById('demoPayOverlay');if(old)old.remove();
  if(window._athloraDemoPaymentPoll){clearInterval(window._athloraDemoPaymentPoll);window._athloraDemoPaymentPoll=null;}
  document.body.insertAdjacentHTML('beforeend',`<div id="demoPayOverlay" class="auth-overlay open" onclick="if(event.target===this)closeDemoPaymentQr()"><div class="authbox" style="text-align:center;max-width:520px"><div class="authhead"><b>Athlora demo payment</b><button class="xbtn" onclick="closeDemoPaymentQr()">×</button></div><span class="eyebrow">DEMO ONLY · NO REAL MONEY</span><h2 style="margin:12px 0 4px">₹${Number(d.amount).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})}</h2><p class="muted">Booking ${esc(d.bookingCode)}</p><div id="demoPayQr" style="display:flex;justify-content:center;background:#fff;padding:20px;border-radius:16px;margin:18px auto;min-height:230px;align-items:center"></div><p><b>Scan this QR with Google Lens on your phone.</b></p><p class="muted">Your phone will show the amount and only two options: PAY or DON'T PAY.</p><div id="demoPayState" class="notice">Waiting for your choice on the phone… QR expires in 10 minutes.</div><p class="muted" style="font-size:11px">This is a simulated Athlora payment. No UPI transfer or bank charge occurs.</p><button class="action" onclick="closeDemoPaymentQr()">Close</button></div></div>`);
  const qr=document.getElementById('demoPayQr');
  if(window.QRCode)new QRCode(qr,{text:d.qrUrl,width:220,height:220,correctLevel:QRCode.CorrectLevel.M});
  else qr.innerHTML=`<a href="${esc(d.qrUrl)}" target="_blank" rel="noopener">Open demo payment link</a>`;
  window._athloraDemoPaymentPoll=setInterval(async()=>{
    try{const s=await api(`/demo-payments/${d.sessionId}/status`);const state=document.getElementById('demoPayState');if(!state)return;
      if(s.status==='paid'){clearInterval(window._athloraDemoPaymentPoll);window._athloraDemoPaymentPoll=null;state.innerHTML='<b>Payment completed (DEMO).</b><br>No real money was transferred. Transaction history and demo ledger entries are updated.';state.classList.add('success');toast('Demo payment recorded.');setTimeout(()=>{closeDemoPaymentQr();loadSection()},1800)}
      else if(s.status==='cancelled'){clearInterval(window._athloraDemoPaymentPoll);window._athloraDemoPaymentPoll=null;state.innerHTML='<b>Payment not made.</b><br>The booking remains unpaid. You can create a new QR when ready.';state.classList.add('warning');loadSection()}
      else if(s.status==='expired'){clearInterval(window._athloraDemoPaymentPoll);window._athloraDemoPaymentPoll=null;state.innerHTML='<b>QR expired.</b><br>Close this window and create a new payment QR.';state.classList.add('warning')}
    }catch(e){const state=document.getElementById('demoPayState');if(state)state.textContent='Connection interrupted. Keep the page open and retry the status check.'}
  },2000);
}
function closeDemoPaymentQr(){const el=document.getElementById('demoPayOverlay');if(el)el.remove();if(window._athloraDemoPaymentPoll){clearInterval(window._athloraDemoPaymentPoll);window._athloraDemoPaymentPoll=null}}

async function esports(p){
  const [ch,lb,friends,requests]=await Promise.all([api('/esports/challenges'),api('/esports/leaderboard'),api('/esports/friends'),api('/esports/friend-requests')]);
  let myProfile=null;try{const r=await api('/esports/players?q='+encodeURIComponent(me.full_name));myProfile=r.find(x=>x.full_name===me.full_name)}catch{}
  const incoming=requests.filter(x=>Number(x.requested_id)===Number(me.id));const outgoing=requests.filter(x=>Number(x.requester_id)===Number(me.id));
  p.innerHTML=`<div class="esports-head"><div><h3>Esports community arena</h3><p class="muted">Discover players, compare game rankings, send challenges and chat privately with accepted friends.</p></div><button class="action" onclick="loadSection()">Refresh</button></div>
  <section class="esports-profile-card"><div><div class="card-meta"><span>YOUR ATHLORA PLAYER TAG</span></div><h2>${esc(myProfile?.player_tag||'Create your Player Tag')}</h2><p class="muted">Your public player identity is used for searches, friend requests and match challenges. Your internal database ID stays private.</p></div><button class="btn" onclick="editEsportsProfile()">${myProfile?'Edit player profile':'Create player profile'}</button></section>
  <section class="panel-lite" style="margin-top:16px"><div class="esports-head"><div><h3>Competitive leaderboards</h3><p class="muted">Rankings are separated by game. Only registered, discoverable players appear here.</p></div><select id="leaderboardGame" onchange="filterLeaderboardGame()"><option value="All">All games</option>${[...new Set(lb.map(x=>x.game).filter(Boolean))].sort().map(g=>`<option value="${esc(g)}">${esc(g)}</option>`).join('')}</select></div><div id="leaderboardRows">${leaderboardGroups(lb)}</div></section>
  <div class="esports-grid"><section class="panel-lite"><h3>Find players</h3><div class="maptools"><input class="inline-input" id="playerSearch" placeholder="Search name or Player Tag" onkeydown="if(event.key==='Enter')searchEsportsPlayers()"><button onclick="searchEsportsPlayers()">Search</button></div><div id="esportsPlayers">${playerRows(lb)}</div></section><section class="panel-lite"><h3>Friend requests</h3>${incoming.length?incoming.map(x=>`<div class="friend-row"><div><b>${esc(x.requester_name)}</b><small>${esc(x.requester_tag||'Player')}</small></div><button class="action" onclick="friendRequestAction(${x.id},'accept')">Accept</button><button class="action danger" onclick="friendRequestAction(${x.id},'decline')">Decline</button></div>`).join(''):'<div class="empty">No incoming friend requests.</div>'}<h3 style="margin-top:18px">Sent requests (${outgoing.length})</h3>${outgoing.length?outgoing.map(x=>`<div class="friend-row"><div><b>${esc(x.requested_name)}</b><small>${esc(x.requested_tag||'Player')} · Waiting for acceptance</small></div><span class="muted">Pending</span></div>`).join(''):'<p class="muted">No outgoing requests.</p>'}<h3 style="margin-top:22px">Your friends (${friends.length})</h3>${friends.length?friends.map(x=>`<div class="friend-row"><div><b>${esc(x.full_name)}</b><small>${esc(x.player_tag||'Athlora friend')} · ${esc(x.game||'Game not set')}</small></div><button class="action" onclick="openFriendChat('${esc(x.player_tag||'')}')">Chat</button></div>`).join(''):'<div class="empty">Accepted friends appear here. Chat is unlocked only after acceptance.</div>'}</section></div>
  <section class="panel-lite" style="margin-top:18px"><h3>Your challenges and matches</h3>${ch.length?ch.map(x=>`<div class="challenge-row"><div><b>${esc(x.challenger_tag||x.challenger_name)} vs ${esc(x.opponent_tag||x.opponent_name)}</b><small>${esc(x.game)} · ${esc(x.match_format||'1v1')} · ${esc(x.match_type||'casual')} · ${esc(x.status)}</small>${x.scheduled_at?`<small>${new Date(x.scheduled_at).toLocaleString()}</small>`:''}</div><div class="challenge-actions">${x.status==='pending'&&Number(x.opponent_id)===Number(me.id)?`<button class="action" onclick="challengeAction(${x.id},'accept')">Accept</button><button class="action danger" onclick="challengeAction(${x.id},'decline')">Decline</button>`:''}${x.status==='accepted'?`<button class="action" onclick="reportMatch(${x.id},'${esc(x.challenger_tag)}','${esc(x.opponent_tag)}')">Report result</button>`:''}${x.status==='reported'&&Number(x.result_reported_by)!==Number(me.id)?`<button class="action" onclick="challengeAction(${x.id},'confirm')">Confirm result</button><button class="action danger" onclick="challengeAction(${x.id},'dispute')">Dispute</button>`:''}</div></div>`).join(''):'<div class="empty">Your challenges and accepted matches will appear here.</div>'}</section>
  <div class="maptools" style="margin-top:16px"><button onclick="loadGameCatalog()">Explore game catalogue</button><button onclick="loadFootball()">Football clubs &amp; match updates</button></div><div id="esportsExternal" class="muted"></div>`;
  window._athloraLeaderboard=lb;
}
function leaderboardGroups(list){if(!list?.length)return '<div class="empty">No public player rankings yet. Create an esports profile and record verified matches to appear here.</div>';const groups={};list.forEach(x=>(groups[x.game||'Unspecified game']??=[]).push(x));return Object.entries(groups).map(([g,rows])=>`<section class="leaderboard-group"><h4>${esc(g)}</h4>${playerRows(rows)}</section>`).join('')}
function filterLeaderboardGame(){const game=$('#leaderboardGame')?.value||'All';const list=window._athloraLeaderboard||[];$('#leaderboardRows').innerHTML=game==='All'?leaderboardGroups(list):leaderboardGroups(list.filter(x=>x.game===game))}
function playerRows(list){if(!list?.length)return '<div class="empty">No discoverable esports players yet. Players appear after they create a public Player Tag.</div>';return `<div class="player-list">${list.map((x,i)=>`<div class="player-row"><div class="player-rank">#${i+1}</div><img src="${esc(x.avatar_url||'/assets/just-to-play.webp')}" alt=""><div class="player-info"><b>${esc(x.full_name)}</b><small>${esc(x.player_tag)} · ${esc(x.game||'Game not set')}</small><small>${Number(x.wins||0)}W · ${Number(x.losses||0)}L · ${Number(x.win_rate||0)}% wins</small></div><b class="player-rating">${Number(x.rating||1000)} pts</b><div class="player-actions"><button class="action" onclick="sendPlayerFriend('${esc(x.player_tag)}')">Add friend</button><button class="action" onclick="openChallengeModal('${esc(x.player_tag)}','${esc(x.game||'')}')">Challenge</button></div></div>`).join('')}</div>`}
async function searchEsportsPlayers(){const q=$('#playerSearch')?.value||'';try{const list=await api('/esports/players?q='+encodeURIComponent(q));$('#esportsPlayers').innerHTML=playerRows(list)}catch(e){toast(e.message)}}
async function sendPlayerFriend(playerTag){try{const d=await api('/esports/friend-requests',{method:'POST',body:JSON.stringify({playerTag})});toast(d.accepted?'You are now friends. Chat is unlocked.':'Friend request sent. Chat unlocks after acceptance.');loadSection()}catch(e){toast(e.message)}}
async function friendRequestAction(id,action){try{await api(`/esports/friend-requests/${id}`,{method:'PATCH',body:JSON.stringify({action})});toast(action==='accept'?'Friend request accepted. You can now chat.':'Friend request declined.');loadSection()}catch(e){toast(e.message)}}
async function openFriendChat(playerTag){goSection('messages');setTimeout(async()=>{try{const cs=await api('/conversations');const c=cs.find(x=>x.player_tag===playerTag);if(c)openConversation(c.id,c.other_name);else toast('Conversation is being created after friendship acceptance.')}catch(e){toast(e.message)}},250)}
function editEsportsProfile(){const tag=prompt('Choose your Athlora Player Tag (example: Riya#4821). Leave blank to generate one.');const gamer=prompt('Your in-game username (optional)','');const game=prompt('Your primary game (e.g. Valorant, BGMI)','Valorant');if(game===null)return;api('/esports/profile',{method:'PUT',body:JSON.stringify({playerTag:tag||'',gamerTag:gamer||'',game,publicOptIn:true})}).then(d=>{toast('Player profile saved: '+d.playerTag);loadSection()}).catch(e=>toast(e.message))}
function ensureChallengeModal(){let m=$('#challengeModal');if(m)return m;document.body.insertAdjacentHTML('beforeend',`<div class="auth-overlay" id="challengeModal" onclick="if(event.target===this)closeChallengeModal()"><div class="authbox"><div class="authhead"><h2>Send a match challenge</h2><button class="xbtn" onclick="closeChallengeModal()">×</button></div><p class="sub" id="challengeTarget"></p><form class="formgrid" onsubmit="submitChallenge(event)"><input type="hidden" name="opponentTag" id="challengeOpponentTag"><label>Game<input name="game" id="challengeGame" required></label><label>Match format<select name="matchFormat"><option>1v1</option><option>2v2</option><option>5v5</option></select></label><label>Match type<select name="matchType"><option value="casual">Casual</option><option value="ranked">Ranked</option><option value="tournament">Tournament</option></select></label><label>Proposed date and time<input type="datetime-local" name="scheduledAt"></label><label>Optional note<textarea name="note" rows="2" maxlength="500" placeholder="Let's play a match!"></textarea></label><button class="btn">Send challenge ↗</button></form></div></div>`);return $('#challengeModal')}
function openChallengeModal(tag,game){ensureChallengeModal().classList.add('open');$('#challengeOpponentTag').value=tag;$('#challengeTarget').textContent=`Challenge ${tag}`;$('#challengeGame').value=game||''}
function closeChallengeModal(){$('#challengeModal')?.classList.remove('open')}
async function submitChallenge(e){e.preventDefault();const f=new FormData(e.target);const scheduled=f.get('scheduledAt');try{await api('/esports/challenges',{method:'POST',body:JSON.stringify({opponentTag:f.get('opponentTag'),game:f.get('game'),matchFormat:f.get('matchFormat'),matchType:f.get('matchType'),scheduledAt:scheduled?new Date(scheduled).toISOString():null,note:f.get('note')})});closeChallengeModal();toast('Challenge sent. The other player can accept or decline.');loadSection()}catch(e){toast(e.message)}}
async function saveEsportsProfile(e){e.preventDefault();const f=new FormData(e.target);try{await api('/esports/profile',{method:'PUT',body:JSON.stringify({gamerTag:f.get('gamerTag'),game:f.get('game')})});toast('Gamer profile saved.')}catch(e){toast(e.message)}}
async function loadGameCatalog(){const q=prompt('Search game title');if(q===null)return;try{const d=await api('/esports/games?q='+encodeURIComponent(q));$('#esportsExternal').innerHTML=Array.isArray(d)&&d.length?d.map(x=>`<div style="padding:8px;border-bottom:1px solid var(--line)">${esc(x.name)}</div>`).join(''):'No game results returned.'}catch(e){$('#esportsExternal').textContent=e.message}}
async function loadFootball(){
  const host=$('#esportsExternal');if(!host)return;
  host.innerHTML=`<section class="panel-lite" style="margin-top:14px">
    <div class="esports-head"><div><h3>Football clubs &amp; match centre</h3><p class="muted">Search football clubs worldwide, then view their upcoming fixtures and recent results.</p></div></div>
    <form class="maptools" onsubmit="searchFootballTeams(event)">
      <input class="inline-input" id="footballTeamQuery" placeholder="Search a club — e.g. Arsenal" value="Arsenal" required>
      <button type="submit">Search clubs</button>
    </form>
    <div id="footballTeamResults" class="muted" style="margin-top:12px">Search for a club to see matching teams.</div>
    <div id="footballMatchResults" style="margin-top:16px"></div>
    <p class="muted" style="font-size:12px;margin-top:12px">Football data provided by TheSportsDB. Match availability depends on the provider's coverage.</p>
  </section>`;
  await searchFootballTeams();
}
async function searchFootballTeams(event){
  if(event)event.preventDefault();
  const query=$('#footballTeamQuery')?.value.trim();const results=$('#footballTeamResults');const matches=$('#footballMatchResults');
  if(!query)return toast('Enter a football club name first.');
  if(results)results.innerHTML='<div class="muted">Searching football clubs…</div>';
  if(matches)matches.innerHTML='';
  try{
    const data=await api('/sports/teams?q='+encodeURIComponent(query));
    const teams=Array.isArray(data.teams)?data.teams:[];
    if(!teams.length){results.innerHTML='<div class="empty">No matching clubs found. Try another spelling or club name.</div>';return}
    results.innerHTML=`<h4 style="margin:8px 0">Matching clubs (${teams.length})</h4><div class="category-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">${teams.map(t=>`<article class="panel-lite" style="display:flex;gap:12px;align-items:center"><img src="${esc(t.strBadge||t.strTeamBadge||t.strLogo||'/assets/sports.webp')}" alt="" style="width:64px;height:64px;object-fit:contain" onerror="this.style.display='none'"><div style="min-width:0;flex:1"><b>${esc(t.strTeam||'Unknown club')}</b><p class="muted" style="margin:4px 0;font-size:12px">${esc([t.strLeague,t.strCountry,t.strStadium].filter(Boolean).join(' · ')||'Club details')}</p><button class="action" onclick="loadFootballTeam('${esc(t.idTeam||'')}','${esc(t.strTeam||'Football club')}')">View matches</button></div></article>`).join('')}</div>`;
    if(teams.length===1)await loadFootballTeam(teams[0].idTeam,teams[0].strTeam);
  }catch(e){results.innerHTML=`<div class="empty">${esc(e.message)}</div>`}
}
async function loadFootballTeam(teamId,teamName){
  const host=$('#footballMatchResults');if(!host)return;
  if(!teamId){host.innerHTML='<div class="empty">This club did not return a usable team ID.</div>';return}
  host.innerHTML=`<h3>${esc(teamName||'Club')} — fixtures &amp; results</h3><div class="muted">Loading matches…</div>`;
  try{
    const data=await api('/sports/football?teamId='+encodeURIComponent(teamId));
    const upcoming=Array.isArray(data.upcoming)?data.upcoming:[];
    const previous=Array.isArray(data.previous)?data.previous:[];
    const matchCard=(m,upcomingMatch)=>`<div class="friend-row" style="align-items:center"><div style="flex:1"><b>${esc(m.strEvent||[m.strHomeTeam,m.strAwayTeam].filter(Boolean).join(' vs ')||'Football match')}</b><small>${esc([m.strLeague,m.date,m.strTime].filter(Boolean).join(' · '))}</small></div><b>${esc(upcomingMatch?'Upcoming':`${m.intHomeScore??'—'} - ${m.intAwayScore??'—'}`)}</b></div>`;
    host.innerHTML=`<h3>${esc(teamName||'Club')} — fixtures &amp; results</h3><section class="panel-lite"><h4>Upcoming matches</h4>${upcoming.length?upcoming.map(m=>matchCard(m,true)).join(''):'<div class="empty">No upcoming matches are currently listed for this club.</div>'}</section><section class="panel-lite" style="margin-top:12px"><h4>Recent results</h4>${previous.length?previous.map(m=>matchCard(m,false)).join(''):'<div class="empty">No recent results are currently listed for this club.</div>'}</section>`;
  }catch(e){host.innerHTML=`<div class="empty">Could not load this club's matches: ${esc(e.message)}</div>`}
}
async function sendChallenge(e){e.preventDefault();toast('Choose a player from the leaderboard and use the Challenge option.')}
async function challengeAction(id,action){try{await api(`/esports/challenges/${id}`,{method:'PATCH',body:JSON.stringify({action})});toast('Challenge updated.');loadSection()}catch(e){toast(e.message)}}
async function reportMatch(id,tagA,tagB){const winnerTag=prompt(`Enter the winner's Athlora Player Tag (${tagA} or ${tagB})`);if(![tagA,tagB].includes(winnerTag))return toast('Winner must be one of the two Player Tags.');try{await api(`/esports/challenges/${id}`,{method:'PATCH',body:JSON.stringify({action:'report',winnerTag})});toast('Result submitted for opponent confirmation.');loadSection()}catch(e){toast(e.message)}}
async function trainees(p){const b=await api('/bookings');const t=[...new Map(b.filter(x=>Number(x.coach_id)===Number(me.id)&&x.trainee_id).map(x=>[x.trainee_id,{id:x.trainee_id,name:x.trainee_name}])).values()];p.innerHTML=`<h3>My trainees</h3>${t.length?t.map(x=>`<div style="padding:12px;border-bottom:1px solid var(--line)">${esc(x.name)} <span class="muted">#${x.id}</span></div>`).join(''):'<div class="empty">Trainees appear here after they request sessions with you.</div>'}`}
async function messages(p){
  const cs=await api('/conversations');
  p.innerHTML=`<h3>Messages</h3><p class="muted">Esports chat unlocks only after a friend request is accepted. Coaching chat is available to the trainee and coach on an accepted or completed session.</p><div class="two-col" style="margin-top:18px"><div>${cs.length?cs.map(c=>`<button class="action" style="display:block;width:100%;text-align:left;padding:13px;margin:5px 0" onclick="openConversation(${c.id},'${esc(c.other_name)}')">${esc(c.other_name)} <small>${esc(c.player_tag||'')}</small><br><small>${esc(c.last_message||'No messages yet')}</small></button>`).join(''):'<div class="empty">No accepted friends yet. Accept or send a friend request in Esports to unlock chat.</div>'}</div><div id="chatWindow" class="stat">Choose an accepted friend to open your private chat.</div></div>`;
}
async function openConversation(id,name){const w=$('#chatWindow');if(!w)return;try{const m=await api(`/conversations/${id}/messages`);w.innerHTML=`<b>${esc(name)}</b><div style="max-height:300px;overflow:auto;margin:12px 0">${m.map(x=>`<p style="padding:9px;background:${Number(x.sender_id)===Number(me.id)?'#edf5ef':'white'};border-radius:9px"><b>${esc(x.sender_name)}</b><br>${esc(x.body)}<br><small>${new Date(x.created_at).toLocaleString()}</small></p>`).join('')}</div><form onsubmit="sendMessage(event,${id},'${esc(name)}')" class="maptools"><input class="inline-input" name="body" placeholder="Write a message…" required><button>Send</button></form>`}catch(e){toast(e.message)}}
async function sendMessage(e,id,name){e.preventDefault();const body=new FormData(e.target).get('body');try{await api(`/conversations/${id}/messages`,{method:'POST',body:JSON.stringify({body})});openConversation(id,name)}catch(e){toast(e.message)}}
function profile(p){
  p.innerHTML=`<h3>Account profile</h3><p class="muted">Manage your name, photograph, contact details and saved location. Your avatar also appears in the top-right profile menu.</p><div class="profile-editor"><div class="profile-preview" id="profilePreview">${me.avatar_url?`<img src="${esc(me.avatar_url)}" alt="Profile photo">`:(me.full_name||'A').split(/\s+/).map(x=>x[0]).slice(0,2).join('').toUpperCase()}</div><label>Upload profile picture<input id="profilePhotoFile" type="file" accept="image/png,image/jpeg,image/webp" onchange="uploadProfilePhoto(this)"></label></div><form class="formgrid" onsubmit="saveProfile(event)"><label>Full name<input name="full_name" value="${esc(me.full_name||'')}" required></label><label>Phone<input name="phone" value="${esc(me.phone||'')}"></label>${me.account_type==='organization'?`<label class="wide">Organization name<input name="organization_name" value="${esc(me.organization_name||'')}"></label>`:''}<label class="wide">Bio<textarea name="bio">${esc(me.bio||'')}</textarea></label><label class="wide">Saved location<input name="location_label" value="${esc(me.location_label||'')}" placeholder="City / area"></label><div class="two-col"><label>Latitude<input name="latitude" type="number" step="any" value="${me.latitude??''}"></label><label>Longitude<input name="longitude" type="number" step="any" value="${me.longitude??''}"></label></div><button class="btn">Save profile</button></form>`;
}
async function uploadProfilePhoto(input){const file=input.files?.[0];if(!file)return;if(file.size>8*1024*1024)return toast('Profile images must be 8 MB or smaller.');const base64=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=reject;r.readAsDataURL(file)});try{const result=await api('/media/upload',{method:'POST',body:JSON.stringify({fileName:file.name,contentType:file.type,base64})});me.avatar_url=result.publicUrl;await api('/me',{method:'PATCH',body:JSON.stringify({avatar_url:result.publicUrl})});updateNav();const preview=$('#profilePreview');if(preview)preview.innerHTML=`<img src="${esc(result.publicUrl)}" alt="Profile photo">`;toast('Profile picture uploaded and saved.')}catch(e){toast(e.message)}}
async function saveProfile(e){e.preventDefault();const f=new FormData(e.target),obj={};for(const k of ['full_name','phone','bio','location_label'])obj[k]=f.get(k);if(me.account_type==='organization')obj.organization_name=f.get('organization_name');obj.latitude=f.get('latitude')||null;obj.longitude=f.get('longitude')||null;try{await api('/me',{method:'PATCH',body:JSON.stringify(obj)});await loadMe();toast('Profile updated.');renderDashboard()}catch(e){toast(e.message)}}
function setActivity(a){if($('#heroActivity'))$('#heroActivity').value=a;discoverCategory(a)}
async function discoverCategory(category){
  if(!me){pendingCategory=category;openAuth('login');toast('Log in or create an account before exploring activities.');return false;}
  return openCategorySelection(category);
}
async function openCategorySelection(category){
  if(!me){pendingCategory=category;openAuth('login');return}
  try{
    const list=await api('/subcategories?category='+encodeURIComponent(category));
    const modal=$('#categoryOverlay');$('#categoryTitle').textContent=category;$('#categorySubTitle').textContent=`Choose an activity within ${category}. Organization-added subcategories appear here after they are published.`;
    $('#categoryChoices').innerHTML=`<button class="subcategory-choice all-choice" onclick="selectDiscoverySubcategory('${esc(category)}','All')"><span>All ${esc(category)}</span><small>See every published venue in this category</small></button>`+(list.length?list.map(x=>`<button class="subcategory-choice" onclick="selectDiscoverySubcategory('${esc(category)}','${esc(x.name)}')"><span>${esc(x.name)}</span><small>Explore ${esc(x.name)} venues and coaches</small></button>`).join(''):'<div class="empty">No subcategories have been published yet. An organization can add one from Add a venue.</div>');
    modal.classList.add('open');
  }catch(e){toast(e.message)}
}
function closeCategorySelection(){$('#categoryOverlay')?.classList.remove('open')}
function selectDiscoverySubcategory(category,subcategory){
  closeCategorySelection();discoveryFilter={category,subcategory};
  if(mode==='organization'){showAccount();goSection('myvenues');return}
  showAccount();goSection('venues');
}
async function openAdventure(which){
  if(!me){pendingAction=which;openAuth('login');toast('Log in to explore Athlora activities.');return}
  if(which==='surprise'){return surpriseAdventure()}
  if(which==='coach'){showAccount();goSection('coaches');return}
  if(which==='players'){showAccount();goSection('esports');return}
  if(which==='crew'&&allowedModes().includes('play')&&mode!=='play'){await switchMode('play')}
  const targets={football:['Sports & Games','Football'],fitness:['Dance','Zumba'],swimming:['Sports & Games','Swimming'],venues:['All','All'],crew:['Sports & Games','All']};
  const [category,subcategory]=targets[which]||['All','All'];
  discoveryFilter={category,subcategory};showAccount();goSection('venues');
}
async function surpriseAdventure(){
  if(!me){pendingAction='surprise';openAuth('login');toast('Log in to try Surprise me.');return}
  try{const all=await api('/subcategories');if(!all.length){showAccount();goSection('venues');return}
    const chosen=all[Math.floor(Math.random()*all.length)];discoveryFilter={category:chosen.category,subcategory:chosen.name};toast(`Your next adventure: ${chosen.name}!`);showAccount();goSection('venues');
  }catch(e){toast(e.message)}
}
async function discoverSearch(){
  if(!me){openAuth('login');toast('Log in to discover categories and venues.');return}
  const q=$('#heroActivity').value.trim();const loc=$('#heroLocation').value.trim();
  if(q){
    try{const taxonomy=await api('/subcategories');const exact=taxonomy.find(x=>x.name.toLowerCase()===q.toLowerCase());if(exact){discoveryFilter={category:exact.category,subcategory:exact.name};showAccount();goSection('venues');return}
    const matches=['Dance','Esports','Sports & Games','Combat Training'];const found=matches.find(x=>q.toLowerCase().includes(x.toLowerCase()));if(found)return openCategorySelection(found)}catch{}
  }
  discoveryFilter={category:'All',subcategory:'All'};showAccount();goSection('venues');setTimeout(()=>{if($('#venueQ'))$('#venueQ').value=[q,loc].filter(Boolean).join(' ');searchVenues()},300);
}
document.querySelectorAll('.filter').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.filter').forEach(x=>x.classList.remove('active'));b.classList.add('active');if(b.dataset.filter!=='all')discoverCategory(b.dataset.filter);else document.querySelectorAll('#categoryGrid .category-card').forEach(c=>c.classList.remove('hidden'))}));
document.querySelectorAll('#categoryGrid .category-card').forEach(card=>{card.style.cursor='pointer';card.addEventListener('click',e=>{if(e.target.closest('a'))return;discoverCategory(card.dataset.category)})});
document.querySelectorAll('.gallery img').forEach((img,i)=>{const targets=['coach','Sports & Games','players','All','Dance','Swimming','Sports & Games'];img.tabIndex=0;img.role='button';img.title='Explore '+targets[i];img.addEventListener('click',()=>openAdventure(targets[i]==='coach'?'coach':targets[i]==='players'?'players':'venues'))});
(async()=>{try{const cfg=await fetch('/api/config').then(r=>r.json());if(cfg.sentryDsn){const s=document.createElement('script');s.src='https://browser.sentry-cdn.com/8.47.0/bundle.min.js';s.crossOrigin='anonymous';s.onload=()=>Sentry.init({dsn:cfg.sentryDsn,sendDefaultPii:false});document.head.appendChild(s)}}catch{}applyTheme(localStorage.getItem('athlora_theme')||'light');updateNav();if(token){try{await loadMe()}catch{token='';localStorage.removeItem('athlora_token');me=null;updateNav()}}})();
