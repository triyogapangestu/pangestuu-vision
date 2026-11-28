'use strict';
const $=id=>document.getElementById(id), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let cameras=[],selected=null,settings={},dirty=false,focus=null,lastCounts={},lastSelected=null,polling=false;
const previewSockets=new Map();
function stopPreviewSocket(serial){const item=previewSockets.get(serial);if(!item)return;previewSockets.delete(serial);if(item.retryTimer)clearTimeout(item.retryTimer);if(item.ws){item.ws.onclose=null;item.ws.onerror=null;item.ws.onmessage=null;item.ws.close()}if(item.url)URL.revokeObjectURL(item.url)}
function startPreviewSocket(serial){if(previewSockets.has(serial))return;const item={ws:null,url:null,retryTimer:null,connected:false};previewSockets.set(serial,item);function connect(){if(previewSockets.get(serial)!==item)return;const protocol=location.protocol==='https:'?'wss:':'ws:';const ws=new WebSocket(protocol+'//'+location.host+'/ws/preview/'+encodeURIComponent(serial));item.ws=ws;ws.binaryType='blob';ws.onopen=()=>{item.connected=true};ws.onmessage=e=>{if(previewSockets.get(serial)!==item)return;const tile=Array.from(document.querySelectorAll('.camera-tile')).find(x=>x.dataset.serial===serial);if(!tile)return;const img=tile.querySelector('img');const placeholder=tile.querySelector('.placeholder');const nextUrl=URL.createObjectURL(e.data);const oldUrl=item.url;item.url=nextUrl;img.src=nextUrl;img.hidden=false;placeholder.hidden=true;if(oldUrl)setTimeout(()=>URL.revokeObjectURL(oldUrl),1000)};ws.onclose=()=>{item.connected=false;if(previewSockets.get(serial)===item)item.retryTimer=setTimeout(connect,2000)};ws.onerror=()=>{item.connected=false;ws.close()}}connect()}
function syncPreviewSockets(){const active=new Set(cameras.filter(c=>c.state.running).map(c=>c.serial));for(const serial of previewSockets.keys()){if(!active.has(serial))stopPreviewSocket(serial)}for(const serial of active){startPreviewSocket(serial)}}
const formIds=['interval','triggerMode','triggerLine','triggerEdge','exposure','autoExposure','gain','autoGain','gamma','gammaEnabled','rotation','saveFolder','imageFormat','prefix','saveMode','saveEnabled'];
const fieldMap={interval:'interval',triggerMode:'trigger_mode',triggerLine:'trigger_line',triggerEdge:'trigger_edge',exposure:'exposure',autoExposure:'auto_exposure',gain:'gain',autoGain:'auto_gain',gamma:'gamma',gammaEnabled:'gamma_enabled',rotation:'rotation',saveFolder:'save_folder',imageFormat:'image_format',prefix:'prefix',saveMode:'save_mode',saveEnabled:'save_enabled'};
const titles={dashboard:['Dashboard','Multi-camera live monitoring'],device:['Device Camera','Scan, register, connect and manage devices'],trigger:['Trigger Settings','Software / Hardware Trigger'],image:['Image Settings','Exposure, Gamma and Gain'],storage:['Image Storage','Capture file and folder settings'],logs:['System Logs','Camera activity and errors'],communication:['Komunikasi','TCP Server Settings'],'capture-images':['Capture Images','ROI and detection capture'],'yolo-model':['KALARRA AI Model Settings','Select active KALARRA AI inspection model']};
function notice(msg,ok=false){const el=$('notice');el.textContent=msg;el.className='notice'+(ok?' ok':'');el.hidden=false;setTimeout(()=>{if(el.textContent===msg)el.hidden=true},6000)}
async function api(path,method='GET',body){const opt={method};if(body!==undefined){opt.headers={'Content-Type':'application/json'};opt.body=JSON.stringify(body)}const r=await fetch(path,opt);const d=await r.json();if(!r.ok||!d.ok)throw Error(d.error||'Request gagal');return d}
async function action(path,body={}){try{await api(path,'POST',body);await refresh();return true}catch(e){notice(e.message);return false}}
function go(page){document.querySelectorAll('.nav').forEach(e=>e.classList.toggle('active',e.dataset.page===page));document.querySelectorAll('.page').forEach(e=>e.classList.toggle('active',e.id==='page-'+page));$('pageTitle').textContent=titles[page][0];$('pageSubtitle').textContent=titles[page][1]}
document.querySelectorAll('.nav').forEach(e=>e.onclick=()=>go(e.dataset.page));
function formSet(s){settings=s;for(const [id,key] of Object.entries(fieldMap)){const el=$(id);if(el.type==='checkbox')el.checked=!!s[key];else el.value=s[key]??''}showTrigger();updateFormLock();dirty=false}
function formGet(){const data={serial:selected};for(const [id,key] of Object.entries(fieldMap)){const el=$(id);data[key]=el.type==='checkbox'?el.checked:['interval','exposure','gain','gamma'].includes(id)?el.value:el.value}return data}
function showTrigger(){const hardware=$('triggerMode').value==='hardware';$('intervalRow').hidden=hardware;document.querySelectorAll('.hardware-row').forEach(e=>e.hidden=!hardware)}
function updateFormLock(){const cam=cameras.find(c=>c.serial===selected),locked=!!(cam&&(cam.state.running||cam.state.busy));formIds.forEach(id=>$(id).disabled=locked||!cam);$('exposure').disabled=locked||!cam||$('autoExposure').checked;$('gain').disabled=locked||!cam||$('autoGain').checked;$('gamma').disabled=locked||!cam||!$('gammaEnabled').checked;document.querySelectorAll('.save-settings,.start-selected,#deviceStart').forEach(e=>e.disabled=locked||!cam);document.querySelectorAll('.stop-selected,#deviceStop').forEach(e=>e.disabled=!locked);$('removeBtn').disabled=locked||!cam;$('manualSaveBtn').disabled=!cam}
formIds.forEach(id=>$(id).addEventListener('change',()=>{dirty=true;showTrigger();updateFormLock()}));
function updateMvsButton(){const cam=cameras.find(c=>c.serial===selected);const locked=!cam||cam.state.running||cam.state.busy;const btn=$('loadMvsSettings');if(btn)btn.disabled=locked;}
async function choose(serial){if(!serial||serial===selected)return;try{if(dirty){if(!confirm('Pengaturan belum disimpan. Pindah kamera?'))return}await api('/api/select','POST',{serial});selected=serial;dirty=false;await refresh(true)}catch(e){notice(e.message)}}
function renderDevice(){const el=$('deviceList');el.innerHTML=cameras.length?cameras.map(c=>`<div class="device-card ${c.serial===selected?'selected':''}" data-serial="${esc(c.serial)}"><strong>${esc(c.name)}</strong><small>${esc(c.model)}<br>${esc(c.ip||c.transport)}<br>SN: ${esc(c.serial)}<br>${c.state.running?'● Running':c.state.busy?'◌ Connecting':'○ Stopped'} · ${c.state.count} captures</small></div>`).join(''):'<div class="hint">Belum ada kamera. Klik Scan Camera atau Add Camera.</div>';el.querySelectorAll('.device-card').forEach(e=>e.onclick=()=>choose(e.dataset.serial));const c=cameras.find(c=>c.serial===selected);$('cameraInfo').innerHTML=c?`<span>Name</span><strong>${esc(c.name)}</strong><span>Model</span><strong>${esc(c.model)}</strong><span>Serial</span><strong>${esc(c.serial)}</strong><span>IP Address</span><strong>${esc(c.ip||'—')}</strong><span>Status</span><strong>${c.state.running?'Running':c.state.busy?'Busy':'Stopped'}</strong>`:'Pilih kamera terlebih dahulu.';document.querySelectorAll('.camera-select').forEach(sel=>{sel.innerHTML=cameras.map(c=>`<option value="${esc(c.serial)}">${esc(c.name)} (${esc(c.serial)})</option>`).join('');sel.value=selected||''})}
function renderGrid(){const grid=$('cameraGrid');$('emptyDashboard').hidden=cameras.length>0;grid.className='camera-grid'+(focus?' focus':cameras.length===1?' one':cameras.length===2?' two':cameras.length<=4?'':cameras.length<=6?' six':' eight');const visible=focus?cameras.filter(c=>c.serial===focus):cameras;const serials=visible.map(c=>c.serial).join('|');if(grid.dataset.serials!==serials){grid.dataset.serials=serials;grid.innerHTML=visible.map(c=>`<article class="camera-tile" data-serial="${esc(c.serial)}"><div class="tile-head"><div><strong>${esc(c.name)}</strong><small>${esc(c.model)} | ${esc(c.ip||c.serial)}</small></div><div class="tile-actions"><span class="tile-status"></span><button class="tile-focus" title="Perbesar/kembali">⛶</button></div></div><div class="camera-screen"><span class="placeholder">Camera stopped / waiting for frame</span><img alt="Preview ${esc(c.name)}" hidden></div><div class="tile-footer"><span class="tile-count">0 captures</span><span class="tile-resolution">No image</span></div></article>`).join('');grid.querySelectorAll('.tile-focus').forEach(b=>b.onclick=()=>{focus=focus===b.closest('.camera-tile').dataset.serial?null:b.closest('.camera-tile').dataset.serial;renderGrid()})}
for(const c of visible){const tile=Array.from(grid.children).find(e=>e.dataset.serial===c.serial);if(!tile)continue;const st=c.state;tile.querySelector('.tile-status').innerHTML=`<span class="led ${st.running?'live':''}"></span>${st.running?'LIVE':st.busy?'CONNECTING':'STOPPED'}`;tile.querySelector('.tile-count').textContent=st.count+' captures';tile.querySelector('.tile-resolution').textContent=st.resolution||'No image';const img=tile.querySelector('img');
if(st.has_preview){if(!previewSockets.get(c.serial)?.connected&&(lastCounts[c.serial]!==st.count||img.hidden)){img.src='/api/preview/'+encodeURIComponent(c.serial)+'.jpg?t='+Date.now();img.hidden=false;tile.querySelector('.placeholder').hidden=true;lastCounts[c.serial]=st.count}}else{img.hidden=true;tile.querySelector('.placeholder').hidden=false}}}
async function refreshTcpMonitor(){
 try{
  const s=await api('/api/tcp/status');
  const t=s.status;
  const el=$('tcpStatus');
  if(el) el.textContent=`TCP Client: ${t.client_connected?'CONNECTED':'DISCONNECTED'} | ${t.client_ip||'-'}:${t.client_port||'-'} | RX ${t.rx_count}`;
  const l=await api('/api/tcp/log');
  const log=$('tcpLog');
  if(log) log.textContent=l.logs.map(x=>x.time+'  '+x.data).join('\\n')||'No data received';
 }catch(e){}
}

async function refresh(force=false){if(polling)return;polling=true;try{const d=await api('/api/state');cameras=d.cameras;const changed=selected!==d.selected;selected=d.selected;if(changed||force||(!dirty&&!Object.keys(settings).length)){formSet(d.settings)}$('connectionSummary').textContent=cameras.filter(c=>c.state.running).length+' LIVE / '+cameras.length+' Registered';$('sdkStatus').textContent=d.sdk_error?'MVS SDK NOT READY':'MVS SDK READY';if(d.sdk_error&&!window.sdkWarned){notice('MVS SDK: '+d.sdk_error);window.sdkWarned=true}
renderDevice();renderGrid();syncPreviewSockets();updateFormLock();updateMvsButton();$('logRows').innerHTML=d.logs.length?d.logs.map(l=>`<tr><td>${esc(l.time)}</td><td>${esc(l.level)}</td><td>${esc(l.message)}</td></tr>`).join(''):'<tr><td colspan="3">Belum ada log</td></tr>';for(const c of cameras){if(c.state.error&&window['error_'+c.serial]!==c.state.error){window['error_'+c.serial]=c.state.error;notice(c.name+': '+c.state.error)}}}catch(e){if(!window.networkWarned){notice('Koneksi server: '+e.message);window.networkWarned=true}}finally{polling=false}}
for(const sel of document.querySelectorAll('.camera-select'))sel.onchange=e=>choose(e.target.value);
document.querySelectorAll('.save-settings').forEach(b=>b.onclick=async()=>{if(!selected)return;const ok=await action('/api/settings',formGet());if(ok){dirty=false;notice('Settings tersimpan',true);await refresh(true)}});
if($('loadMvsSettings'))$('loadMvsSettings').onclick=async()=>{if(!selected)return notice('Pilih kamera terlebih dahulu');const cam=cameras.find(c=>c.serial===selected);if(!cam||cam.state.running||cam.state.busy)return notice('STOP kamera terlebih dahulu');if(!confirm('Kembalikan Exposure, Gain, dan Gamma ke MVS UserSet1?'))return;try{await api('/api/mvs-default','POST',{serial:selected});await refresh(true);dirty=false;if($('mvsSettingsStatus'))$('mvsSettingsStatus').textContent='Source: MVS UserSet1';notice('Pengaturan MVS UserSet1 berhasil dimuat',true)}catch(e){notice(e.message)}};
document.querySelectorAll('.start-selected,#deviceStart').forEach(b=>b.onclick=async()=>{if(dirty){const ok=await action('/api/settings',formGet());if(!ok)return;dirty=false}await action('/api/start',{serial:selected})});
document.querySelectorAll('.stop-selected,#deviceStop').forEach(b=>b.onclick=()=>action('/api/stop',{serial:selected}));
$('startAll').onclick=()=>action('/api/start-all');$('stopAll').onclick=()=>action('/api/stop-all');
$('scanBtn').onclick=async()=>{try{const d=await api('/api/scan');notice(d.devices.length+' kamera terdeteksi',true)}catch(e){notice(e.message)}};
$('addBtn').onclick=async()=>{try{const d=await api('/api/scan');if(!d.devices.length){notice('Tidak ada kamera terdeteksi. Periksa koneksi GigE dan MVS.');return}$('deviceSelect').innerHTML=d.devices.map(c=>`<option value="${esc(c.serial)}">${esc(c.model)} | ${esc(c.serial)} | ${esc(c.ip)}</option>`).join('');$('newCameraName').value='CAMERA '+String(cameras.length+1).padStart(2,'0');$('modal').hidden=false}catch(e){notice(e.message)}};
$('cancelModal').onclick=()=>$('modal').hidden=true;
$('confirmAdd').onclick=async()=>{try{await api('/api/cameras','POST',{serial:$('deviceSelect').value,name:$('newCameraName').value});$('modal').hidden=true;notice('Kamera berhasil didaftarkan',true);await refresh(true)}catch(e){notice(e.message)}};
$('removeBtn').onclick=async()=>{if(!selected||!confirm('Hapus kamera ini dari daftar?'))return;try{await api('/api/cameras/'+encodeURIComponent(selected),'DELETE');notice('Kamera dihapus',true);await refresh(true)}catch(e){notice(e.message)}};
$('browseBtn').onclick=async()=>{try{const d=await api('/api/browse-folder','POST',{});if(d.folder){$('saveFolder').value=d.folder;dirty=true}}catch(e){notice(e.message)}};
$('manualSaveBtn').onclick=async()=>{try{const d=await api('/api/save-current','POST',{serial:selected});notice('Saved: '+d.filename,true)}catch(e){notice(e.message)}};
function clock(){$('clock').textContent=new Date().toLocaleString('id-ID')}clock();setInterval(clock,1000);refresh(true);setInterval(()=>refresh(),1000);

document.addEventListener('DOMContentLoaded',()=>{
 const tcp=async()=>{
  try{
   let d=await api('/api/communication');
   tcpIp.value=d.communication.ip; tcpPort.value=d.communication.port; tcpTimer.value=d.communication.listen_timer_ms;
  }catch(e){}
 };
 saveTcp.onclick=async()=>{try{await api('/api/communication','POST',{ip:tcpIp.value,port:+tcpPort.value,listen_timer_ms:+tcpTimer.value});notice('TCP saved',true)}catch(e){notice(e.message)}};
 manualCapture.onclick=async()=>{try{let d=await api('/api/capture-manual','POST',{serial:selected});notice(d.image,true)}catch(e){notice(e.message)}};
 tcp();
 (async()=>{
  try{
   const d=await api('/api/capture-config');
   const c=d.capture||{};
   if($('detectFolder')) $('detectFolder').value=c.output_folder||'';
   if($('expandH')) $('expandH').value=c.expand_horizontal||0;
   if($('expandV')) $('expandV').value=c.expand_vertical||0;
   if($('noreadDelay')) $('noreadDelay').value=c.noread_delay_ms||100;
  }catch(e){}
 })();

 if($('browseDetectFolder')){
  $('browseDetectFolder').onclick=async()=>{
   try{
    const d=await api('/api/browse-folder','POST',{});
    if(d.folder){
     $('detectFolder').value=d.folder;
     await api('/api/capture-config','POST',{
      output_folder:d.folder,
      expand_horizontal:+$('expandH').value,
      expand_vertical:+$('expandV').value,
      noread_delay_ms:+$('noreadDelay').value
     });
     notice('Output folder tersimpan',true);
    }
   }catch(e){notice(e.message)}
  };
 }
});




let roiStart=null, roiCurrent=null, roiDrawing=false, roiMode=false, roiReady=false;

function initROI(){
 const c=$('roiCanvas');
 const img=$('roiLive');
 if(!c || !img) return;

 const ctx=c.getContext('2d');

 function syncCanvas(){
   const r=img.getBoundingClientRect();
   c.width=img.naturalWidth || 800;
   c.height=img.naturalHeight || 500;
 }

 img.onload=()=>{syncCanvas(); redraw();};

 function resetROI(){
   roiStart=null;
   roiCurrent=null;
   roiDrawing=false;
   roiMode=false;
   roiReady=false;
   c.style.cursor='default';
   ctx.clearRect(0,0,c.width,c.height);
 }

 function point(e){
   const r=c.getBoundingClientRect();
   return {
     x:(e.clientX-r.left)*(c.width/r.width),
     y:(e.clientY-r.top)*(c.height/r.height)
   };
 }

 function redraw(){
   ctx.clearRect(0,0,c.width,c.height);
   if(!roiStart || !roiCurrent) return;

   const x=Math.min(roiStart.x,roiCurrent.x);
   const y=Math.min(roiStart.y,roiCurrent.y);
   const w=Math.abs(roiCurrent.x-roiStart.x);
   const h=Math.abs(roiCurrent.y-roiStart.y);

   ctx.strokeStyle='#ff0000';
   ctx.lineWidth=3;
   ctx.strokeRect(x,y,w,h);
 }

 $('drawRoi').onclick=()=>{
    roiMode=true;
    roiDrawing=false;
    roiReady=false;
    c.style.cursor='crosshair';
    notice('Draw ROI aktif - drag lalu release mouse',true);
 };

 c.onmousedown=(e)=>{
    if(!roiMode) return;
    e.preventDefault();
    roiDrawing=true;
    roiReady=false;
    roiStart=point(e);
    roiCurrent={...roiStart};
 };

 c.onmousemove=(e)=>{
    if(!roiDrawing) return;
    roiCurrent=point(e);
    redraw();
 };

 document.onmouseup=()=>{
    if(!roiDrawing) return;
    roiDrawing=false;
    roiReady=true;
    roiMode=false;
    c.style.cursor='default';
    redraw();
    notice('ROI selesai. Tekan Save ROI',true);
 };

 $('clearRoi').onclick=()=>{
    resetROI();
    notice('ROI dihapus',true);
 };

 $('saveRoi').onclick=async()=>{
    if(!roiReady || !roiStart || !roiCurrent){
       notice('ROI belum selesai dibuat');
       return;
    }

    const x=Math.round(Math.min(roiStart.x,roiCurrent.x));
    const y=Math.round(Math.min(roiStart.y,roiCurrent.y));
    const w=Math.round(Math.abs(roiCurrent.x-roiStart.x));
    const h=Math.round(Math.abs(roiCurrent.y-roiStart.y));

    if(w<5 || h<5){
       notice('Ukuran ROI terlalu kecil');
       return;
    }

    try{
       await api('/api/roi','POST',{x,y,w,h});
       notice('ROI tersimpan',true);
    }catch(e){
       notice(e.message);
    }
 };
}
document.addEventListener('DOMContentLoaded',()=>{
    initROI();
    setInterval(()=>{
        const img=$('roiLive');
        if(!img) return;
        if(typeof selected!=='undefined' && selected){
            img.src='/api/preview/'+encodeURIComponent(selected)+'.jpg?t='+Date.now();
        }
    },500);
});

setInterval(refreshTcpMonitor,1000);

['expandH','expandV','noreadDelay'].forEach(id=>{
 const el=$(id);
 if(el) el.onchange=async()=>{
  try{
   await api('/api/capture-config','POST',{
    output_folder:$('detectFolder').value,
    expand_horizontal:+$('expandH').value,
    expand_vertical:+$('expandV').value,
    noread_delay_ms:+$('noreadDelay').value
   });
  }catch(e){notice(e.message)}
 };
});

async function loadYoloModel(){try{const d=await api('/api/yolo/model');$('yoloModelSelect').value=d.active_model;$('yoloModelStatus').textContent='Active Model: '+(d.active_model==='lama'?'Model Lama - best.pt':'Model Baru - best_baru.pt')+' | Status: '+d.status}catch(e){$('yoloModelStatus').textContent='Error: '+e.message}}$('saveYoloModel').onclick=async()=>{const b=$('saveYoloModel');b.disabled=true;try{await api('/api/yolo/model','POST',{model:$('yoloModelSelect').value});notice('YOLO model berhasil dipilih',true)}catch(e){notice(e.message)}finally{await loadYoloModel();b.disabled=false}};document.querySelector('[data-page="yolo-model"]').addEventListener('click',loadYoloModel);loadYoloModel();
