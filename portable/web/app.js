'use strict';
const $ = id => document.getElementById(id);
const desktop = location.search === '?desktop' && location.hostname === '127.0.0.1';
const android = window.DuetAndroid;
const ios = window.webkit?.messageHandlers?.duet;
const movie = $('movie');
let view = {platform:'',devices:[],active:[]}, selected = ['',''], busy = false, lastURL = '';
let dual = false, ctx, localSource, branches = [], live, pending = false;
const helpText = {
 linux:'Pair both headsets in Bluetooth settings. Pick them here, then start sharing. Duet switches the desktop output and restores your previous preference when you stop.',
 darwin:'Connect two devices in Bluetooth settings. Duet creates a temporary Mac multi-output device. Fixed-volume devices use their own physical controls.',
 windows:'Make your first headset the default in Windows Sound. Choose the second output here. Duet mirrors shared-mode playback from the first headset. Exclusive, protected or separately routed audio can bypass sharing.',
 browser:'Two browser outputs work for files you open here. Choose two distinct physical devices. Each slider changes the level of this player on one output.'
};
const instructions = {
 apple:['Apple Audio Sharing','Connect compatible AirPods or Beats. In Control Center, tap the audio destination button.','Choose Share Audio and bring the second pair close.','Press and hold the volume control to set each level.'],
 samsung:['Galaxy Dual Audio','Pair both sets in Bluetooth settings.','Swipe down to Quick Settings. Open Media output and check both pairs.','Use the separate sliders in Media output. Availability depends on your Galaxy model.'],
 android:['Android audio sharing','Connect LE Audio headphones on a supported phone.','Open Bluetooth in Quick Settings and choose Share audio. Pair the second set or use the broadcast QR code.','Use Audio sharing in Connected devices for separate levels. If it’s missing, try your phone’s Media output panel.'],
 windows:['Windows audio','For system audio, start the Windows edition of Duet. Select one pair as the default under Sound and choose the other in Duet.','For files in this browser, use two browser outputs if available.'],
 mac:['Mac audio','Use the Mac edition of Duet, or create a Multi-Output Device in Audio MIDI Setup. Select both pairs and enable drift correction for the second.','Choose that device in Sound settings. Use the individual outputs to set the volumes.'],
 browser:['Play a local file','Select two browser outputs if available, then open a video or song.','If only one output is available, use the device’s own sharing controls first.'],
 other:['System audio sharing','Pair your headphones. Look for Dual Audio, Share Audio or multiple outputs in your sound settings.','If the device only plays to one set, a compatible dual Bluetooth transmitter or a supported computer is needed.']
};
function message(text,kind='error'){
 $(kind).textContent=text||'';$(kind).hidden=!text;
}
function action(text,icon){
 $('main').querySelector('span').textContent=text;
 $('main').querySelector('use').setAttribute('href','#'+icon);
}
function profile(){
 const ua=navigator.userAgent;
 if(ios||/iPad|iPhone|iPod/.test(ua)||(/Macintosh/.test(ua)&&navigator.maxTouchPoints>1))return 'apple';
 if((android&&android.isSamsung())||/Samsung|SM-[A-Z]/i.test(ua))return 'samsung';
 if(android||/Android/i.test(ua))return 'android';
 if(/Mac/.test(ua))return 'mac';
 if(/Windows/.test(ua))return 'windows';
 return 'browser';
}
function guide(){
 const name=$('platform').value;
 const [title,...steps]=instructions[name];
 $('mode').textContent=title;
 $('instructions').replaceChildren(...steps.map(s=>{const li=document.createElement('li');li.textContent=s;return li}));
 $('how').textContent='Your device controls Bluetooth sharing. Duet can play a local file or a test sound through the selected route. A connected headset may still need to be selected in the system output panel.';
 $('note').textContent='Playback follows your system’s selected output.';
 $('airplay').hidden=name!=='apple'||(!movie.webkitShowPlaybackTargetPicker&&!ios);
 $('enable').hidden=!!android||!!ios||!navigator.mediaDevices||!HTMLMediaElement.prototype.setSinkId||!window.AudioContext;
 if(android){
   $('phoneVolume').hidden=false;
   $('bluetooth').hidden=false;
   $('phoneDevices').textContent=android.devices();
 }
}
function filePicker(){ $('filePicker').click() }
$('filePicker').onchange=e=>{
 const file=e.target.files[0]; if(!file)return;
 message('');
 if(lastURL)URL.revokeObjectURL(lastURL);
 movie.src=lastURL=URL.createObjectURL(file);
 movie.classList.toggle('audio',file.type.startsWith('audio/'));
 $('filename').textContent=file.name;
 $('player').hidden=false;
 $('player').scrollIntoView({block:'nearest'});
 e.target.value='';
 movie.play().catch(()=>message('Press Play to start. If this file won’t play, try MP4 or MP3.'));
};
movie.onerror=()=>{if(lastURL)message('This device couldn’t read that file. Try MP4 or MP3.')};
$('clear').onclick=()=>{
 movie.pause();movie.removeAttribute('src');movie.load();$('player').hidden=true;
 URL.revokeObjectURL(lastURL);lastURL='';message('');
};
$('openFile').onclick=filePicker;
$('helpButton').onclick=()=>{if($('help').showModal)$('help').showModal();else $('help').open=true};
$('help').querySelector('form').onsubmit=e=>{e.preventDefault();if($('help').close)$('help').close();else $('help').open=false};
$('platform').onchange=guide;
$('airplay').onclick=()=>{if(ios)ios.postMessage('route');else movie.webkitShowPlaybackTargetPicker()};
$('phoneVolume').onclick=()=>android.volume();
$('bluetooth').onclick=()=>android?android.bluetooth():request('settings');
$('sound').onclick=()=>request('sound');
$('end').onclick=()=>request('stop');
function audioContext(){
 if(!ctx)ctx=new (window.AudioContext||window.webkitAudioContext)();
 return ctx
}
async function chime(){
 const a=audioContext();await a.resume();
 for(const [i,hz] of [523.25,659.25].entries()){
   const start=a.currentTime+i*.32;
   const tone=a.createOscillator(),gain=a.createGain();
   tone.frequency.value=hz;
   tone.connect(gain);
   if(branches.length)branches.forEach(b=>gain.connect(b.gain));else gain.connect(a.destination);
   gain.gain.setValueAtTime(.0001,start);
   gain.gain.exponentialRampToValueAtTime(.065,start+.025);
   gain.gain.exponentialRampToValueAtTime(.0001,start+.305);
   tone.start(start);tone.stop(start+.31);
 }
}
$('test').onclick=async()=>{
 if(view.platform==='linux')return request('test');
 try{await chime()}catch{message('Audio could not start. Check your device’s playback settings.')}
};
function card(index){
 const node=$('output').content.firstElementChild.cloneNode(true);
 const get=q=>node.querySelector(q);
 const picker=get('select'),slider=get('input'),number=get('output');
 get('.caption').textContent='Listener '+(index+1);
 picker.setAttribute('aria-label','Output for listener '+(index+1));
 picker.onchange=()=>{selected[index]=picker.value;message('');paint()};
 function update(value){
   const pct=Math.min(100,Math.max(0,value));
   slider.value=pct;number.textContent=pct+'%';
   slider.style.setProperty('--pct',pct+'%');
   get('.minus').disabled=pct<=0;get('.plus').disabled=pct>=100;
 }
 const change=value=>{
   const level=Math.min(100,Math.max(0,value));
   update(level);
   request('volume',{id:selected[index],level});
 };
 slider.oninput=()=>update(+slider.value);
 slider.onchange=()=>change(+slider.value);
 get('.minus').onclick=()=>change(+slider.value-5);
 get('.plus').onclick=()=>change(+slider.value+5);
 get('.unmute').onclick=()=>request('unmute',{id:selected[index]});
 $('cards').append(node);
 return function display(){
   const id=selected[index],d=view.devices.find(x=>x.id===id);
   const options=view.devices.map(x=>[x.id,x.name+(view.devices.filter(o=>o.name===x.name).length>1?' · '+x.id.slice(-5):''),x.id===selected[1-index]]);
   if(!d)options.unshift([id||'',id?'Disconnected':'Choose headphones',false]);
   const key=JSON.stringify(options);
   if(picker.dataset.key!==key){
     picker.dataset.key=key;
     picker.replaceChildren(...options.map(([id,name,off])=>{const opt=new Option(name,id);opt.disabled=off;return opt}));
   }
   picker.value=id;
   const live=view.active.length===2,linked=!!d?.connected;
   picker.disabled=live||(view.platform==='windows'&&index===0)||!view.devices.length;
   let state=!d?'Waiting for a device':linked?(live?'Sharing audio':d.primary?'System default':'Connected'):'Paired · Disconnected';
   if(live&&!linked)state='Connection lost';
   else if(live&&d?.muted)state='Muted';
   else if(live&&d?.level===0)state='Volume is at zero';
   else if(live&&linked&&d.level<0)state='Use headset volume buttons';
   get('.state').textContent=state;
   get('.state').className='state '+(live&&(!linked||d?.muted||d?.level===0)?'warning':linked?'ok':'');
   get('.unmute').hidden=!(live&&linked&&d.muted);
   get('.volume').hidden=!(live&&linked&&!d.muted&&d.level>=0);
   if(d){
     slider.setAttribute('aria-label',d.name+' volume');
     for(const [css,verb] of [['.minus','Decrease'],['.plus','Increase']])get(css).setAttribute('aria-label',verb+' '+d.name+' volume');
     if(!slider.matches(':active')&&!pending)update(d.level);
   }
 };
}
const cards=[card(0),card(1)];
function paint(){
 const live=view.active.length===2;
 if(live)selected=[...view.active];
 else {
   if(view.platform==='windows')selected[0]=view.devices.find(x=>x.primary)?.id||'';
   for(let i=0;i<2;i++){
     if(view.platform==='windows'&&i===0)continue;
     if(!view.devices.some(d=>d.id===selected[i])||selected[i]===selected[1-i])
       selected[i]=view.devices.find(d=>d.id!==selected[1-i])?.id||'';
   }
 }
 const devices=selected.map(id=>view.devices.find(d=>d.id===id));
 const missing=devices.some(d=>!d),offline=devices.some(d=>!d?.connected);
 const silent=devices.filter(d=>d?.muted||d?.level===0);
 document.body.classList.toggle('sharing',live&&!offline);
 $('title').textContent=!live?'Listen together':offline?'Connection lost':'Sharing audio';
 $('hint').textContent=live?(offline?'Reconnect the missing headset to listen together.':dual?'Both outputs play the file you open here.':'Both outputs share your computer’s audio.'):'Share one soundtrack with two pairs of headphones.';
 $('how').textContent=helpText[view.platform];
 $('test').disabled=!live||offline||busy;
 $('main').disabled=busy;
 $('end').hidden=!(live&&offline&&view.platform==='linux');
 $('sound').hidden=dual;
 $('more').hidden=false;
 $('note').textContent=dual?'These outputs apply only to files played in Duet.':live?'Keep this tab open while sharing.':'Connect your headphones in Bluetooth settings first.';
 let tip='';
 if(live&&silent.length)tip=silent.map(d=>d.name).join(' and ')+' may be silent. Check the individual volume controls.';
 else if(!live&&view.platform==='windows')tip='Make the first headset your Windows default output. Duet sends that mix to the second listener.';
 message(tip,'advice');
 if(busy)action('Working…','wave');
 else if(live&&offline&&view.platform==='linux')action('Reconnect','bt');
 else if(live)action('Stop sharing','stop');
 else if(missing&&!dual)action('Connect devices','bt');
 else action(offline?'Connect & share':'Start sharing','wave');
 cards.forEach(show=>show());
}
let queue=Promise.resolve(),revision=0;
function request(actionName,extra={}){
 if(dual)return browserAction(actionName,extra);
 if(!desktop)return;
 const actionID=++revision;
 const fast=actionName==='volume'||actionName==='unmute';
 if(actionName!=='status'){
   message('');if(fast)pending=true;
   else {busy=true;paint()}
 }
 queue=queue.then(async()=>{
   try{
     const response=await fetch('control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:actionName,...extra})});
     if(!response.ok)throw Error();
     const data=await response.json();
     view={...data,active:data.active||[],devices:data.devices||[]};
     if(data.message)message(data.message);
     else if(actionName!=='status')message('');
     $('desktop').hidden=false;$('bluetooth').hidden=false;
   }catch{message('The Duet desktop app isn’t responding. Reopen the app to reconnect.')}
   finally{
     if(actionID===revision){pending=false;busy=false;paint()}
   }
 });
 return queue
}
$('main').onclick=()=>{
 if(!dual&&!desktop)return filePicker();
 if(view.active.length){
   if(!$('end').hidden)return request('reconnect');
   return request('stop')
 }
 if(selected.some(id=>!id))return request('settings');
 return request('start',{pair:[...selected]})
};
async function loadOutputs(){
 const api=navigator.mediaDevices;
 if(api.selectAudioOutput){
   const one=await api.selectAudioOutput();
   const two=await api.selectAudioOutput();
   return [one,two]
 }
 if(!confirm('This browser requires microphone permission to list headphones. Duet immediately stops the microphone track without saving or playing it. Continue?'))return [];
 const permission=await api.getUserMedia({audio:true});
 permission.getTracks().forEach(t=>t.stop());
 return (await api.enumerateDevices()).filter(d=>d.kind==='audiooutput'&&d.deviceId&&!['default','communications'].includes(d.deviceId))
}
$('enable').onclick=async()=>{
 try{
   const found=await loadOutputs();
   if(new Set(found.map(d=>d.deviceId)).size<2)return message('Choose two different audio outputs. If unavailable, use your system’s audio sharing feature.');
   view={platform:'browser',active:[],devices:found.map((d,i)=>({id:d.deviceId,name:d.label||'Output '+(i+1),connected:true,level:70}))};
   dual=true;message('');$('portable').hidden=true;$('desktop').hidden=false;
   $('bluetooth').hidden=false;$('bluetooth').textContent='System mode';
   $('bluetooth').onclick=()=>{browserAction('stop');dual=false;location.reload()};
   paint();
 }catch{message('Output selection was cancelled or unavailable. Check the browser permissions and try again.')}
};
function stopBrowser(){
 if(localSource){localSource.disconnect();localSource.connect(ctx.destination)}
 for(const {audio,stream,gain} of branches){
   audio.pause();audio.srcObject=null;
   stream.stream.getTracks().forEach(t=>t.stop());gain.disconnect();
 }
 branches=[];view.active=[];
}
async function browserAction(name,extra={}){
 message('');
 if(name==='volume'){
   const i=view.active.indexOf(extra.id);if(i<0)return;
   branches[i].gain.gain.setTargetAtTime(extra.level/100,ctx.currentTime,.015);
   view.devices.find(d=>d.id===extra.id).level=extra.level;
 }else if(name==='start'){
   busy=true;paint();
   try{
     const a=audioContext();await a.resume();
     if(!localSource)localSource=a.createMediaElementSource(movie);
     localSource.disconnect();
     for(const id of extra.pair){
       const gain=a.createGain(),stream=a.createMediaStreamDestination(),audio=new Audio();
       branches.push({audio,stream,gain});
       gain.gain.value=view.devices.find(d=>d.id===id).level/100;
       await audio.setSinkId(id);audio.srcObject=stream.stream;
       localSource.connect(gain);gain.connect(stream);await audio.play();
     }
     view.active=extra.pair;
   }catch{movie.pause();stopBrowser();message('This browser couldn’t play through both outputs. Choose system mode or try another browser.')}
   busy=false;
 }else stopBrowser();
 paint()
}
navigator.mediaDevices?.addEventListener?.('devicechange',async()=>{
 if(!dual||!view.active.length)return;
 const ids=(await navigator.mediaDevices.enumerateDevices()).map(d=>d.deviceId);
 if(view.active.some(id=>!ids.includes(id))){movie.pause();stopBrowser();paint();message('An output disconnected. Switch to system mode to select your devices again.')}
});
if(desktop){
 live=new EventSource('live');
 $('main').disabled=true;request('status');
 setInterval(()=>{if(!busy&&!pending&&!document.hidden)request('status')},2500);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!busy&&!pending)request('status')});
}else{
 $('portable').hidden=false;$('platform').value=profile();guide();
 if(android)window.addEventListener('focus',guide);
 if('serviceWorker' in navigator&&location.protocol==='https:'&&!android&&!ios)navigator.serviceWorker.register('worker.js').catch(()=>{});
}
