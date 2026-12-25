"use strict";
const $=id=>document.getElementById(id);
const state={config:null,recordings:[],cameraStream:null,recording:null,voiceRecording:null,capturedFile:null,lastQuery:null};
function setStatus(el,message,error=false){el.textContent=message;el.classList.toggle("error",error);el.classList.toggle("ok",!error&&message!=="");}
async function api(path,options={}){
  const response=await fetch(path,options);
  if(!response.ok){let detail;try{const e=await response.json();detail=typeof e.detail==="string"?e.detail:JSON.stringify(e.detail);}catch{detail=response.statusText;}throw Error(detail||"Request failed");}
  return response;
}
const json=(body)=>({method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
function node(tag,cls,text){const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el;}
function time(ms){let s=Math.floor(ms/1000),m=Math.floor(s/60),h=Math.floor(m/60);return [h,m%60,s%60].map(x=>String(x).padStart(2,"0")).join(":") + "." + String(ms%1000).padStart(3,"0");}
async function loadConfig(){
  state.config=await (await api("/api/health")).json();
  $("engine-status").textContent=(state.config.engine==="color"?"COLOR BASELINE":state.config.engine==="foreground"?"FOREGROUND COLOR":"SIGLIP 2 LOCAL")+" · "+(state.config.sarvam_configured?"Sarvam configured":"Sarvam not configured");
  $("mode-note").textContent=state.config.engine==="color"
    ?"Offline engineering mode: this pixel-color baseline accepts a single color such as red, blue, or green. It does not recognize objects or actions."
    :state.config.engine==="foreground" ? "Offline fixed-camera foreground mode: search for changed red, white, or other colored pixels using one color name, or type change. It cannot recognize objects or actions."
    :"Local semantic mode. First use downloads pretrained model weights if not already cached. Search results are candidates until reviewed.";
  $("query").placeholder=state.config.engine==="color"?"Try a color: red, blue, yellow":state.config.engine==="foreground"?"Try: red, white, change":"Describe an object, scene or event…";
  const select=$("language");select.replaceChildren();
  for(const [code,label] of Object.entries(state.config.language_targets)){const o=node("option",null,label);o.value=code;select.append(o);}
}
async function loadSources(){
  state.recordings=await (await api("/api/recordings")).json();
  $("source-count").textContent=state.recordings.length;
  const list=$("sources");list.replaceChildren();
  const select=$("search-camera"),previous=select.value;select.replaceChildren(new Option("All cameras",""));
  for(const camera of [...new Set(state.recordings.map(x=>x.camera))])select.add(new Option(camera,camera));
  if([...select.options].some(o=>o.value===previous))select.value=previous;
  if(!state.recordings.length)list.append(node("p","small","No recordings indexed."));
  for(const r of state.recordings){
    const card=node("div","source");card.append(node("b",null,r.camera),node("p","small",r.filename),node("p","small",time(r.duration_ms)+" · "+r.sample_count+" frames"));
    const del=node("button",null,"Remove recording");del.type="button";del.addEventListener("click",async()=>{
      if(!confirm("Remove this recording and all local index data?"))return;
      del.disabled=true;try{await api("/api/recordings/"+encodeURIComponent(r.id),{method:"DELETE"});await loadSources();$("results").replaceChildren(node("p","small","Search again to refresh results."));}catch(e){setStatus($("upload-status"),e.message,true);}finally{del.disabled=false;}
    });card.append(del);list.append(card);
  }
}
async function upload(file){
  if(!file)throw Error("Select or record a video first.");
  if(!$("authorized").checked)throw Error("Confirm that you have permission to process the footage.");
  const form=new FormData();form.append("file",file,file.name);form.append("camera",$("camera").value);form.append("authorized","true");
  $("upload").disabled=true;setStatus($("upload-status"),"Indexing recording. This may take a while…");
  try{const record=await (await api("/api/recordings",{method:"POST",body:form})).json();setStatus($("upload-status"),record.sample_count+" frames indexed.");await loadSources();state.capturedFile=null;$("file").value="";}
  catch(e){setStatus($("upload-status"),e.message,true);throw e;}finally{$("upload").disabled=false;}
}
$("upload-form").addEventListener("submit",async e=>{e.preventDefault();try{await upload($("file").files[0]||state.capturedFile);}catch(err){setStatus($("upload-status"),err.message,true);}});
$("refresh").addEventListener("click",()=>loadSources().catch(e=>setStatus($("upload-status"),e.message,true)));
function showClip(hit){
  $("clip-title").textContent=hit.camera+" · "+time(hit.timestamp_ms);
  $("clip-player").src=hit.clip_url;$("clip-dialog").showModal();$("clip-player").play().catch(()=>{});
}
$("close-dialog").addEventListener("click",()=>$("clip-dialog").close());
$("clip-dialog").addEventListener("close",()=>{$("clip-player").pause();$("clip-player").removeAttribute("src");$("clip-player").load();});
function hitCard(hit,request){
  const card=node("article","hit");const img=node("img");img.src=hit.preview_url;img.alt="Sample from "+hit.camera;
  const content=node("div","hit-content");content.append(node("div","hit-title",hit.camera),node("div","timestamp",time(hit.timestamp_ms)),node("div","small","Cosine similarity "+hit.similarity.toFixed(3)),node("div","badge","Retrieval candidate"));
  const actions=node("div","hit-actions"),play=node("button","secondary","Play clip"),verify=node("button",null,"Verify");play.type=verify.type="button";
  play.addEventListener("click",()=>showClip(hit));
  verify.addEventListener("click",async()=>{
    if(!$("cloud-frames").checked){setStatus($("result-status"),"Enable consent to send selected frames for verification.",true);return;}
    verify.disabled=true;let result=content.querySelector(".verification");if(!result){result=node("div","verification");content.append(result);}
    result.textContent="Reviewing sampled frames…";
    try{const data=await(await api("/api/verify",json({query:request.query,language:request.language,frame_ids:[hit.id],cloud_consent:true}))).json();const item=data.results[0];result.textContent=(item.status==="model_supported"?"AI-supported":"Inconclusive")+"\n"+item.description+"\nDecision score: "+item.decision_score;
      if(state.config.speech_output_languages.includes(request.language)){
        const speak=node("button","secondary","Speak result");speak.type="button";speak.addEventListener("click",async()=>{if(!$("cloud-query").checked){setStatus($("result-status"),"Enable query-text consent before using speech.",true);return;}speak.disabled=true;try{const res=await api("/api/speak",json({text:item.description,language:request.language,cloud_consent:true}));const url=URL.createObjectURL(await res.blob());const audio=new Audio(url);audio.addEventListener("ended",()=>URL.revokeObjectURL(url),{once:true});await audio.play();}catch(e){setStatus($("result-status"),e.message,true);}finally{speak.disabled=false;}});result.append(speak);
      }
    }catch(e){result.textContent=e.message;result.classList.add("error");}finally{verify.disabled=false;}
  });actions.append(play,verify);content.append(actions);card.append(img,content);return card;
}
$("search-form").addEventListener("submit",async e=>{
  e.preventDefault();$("search").disabled=true;setStatus($("result-status"),"Searching indexed frames…");$("results").replaceChildren();
  const val=id=>$(id).value===""?null:Math.round(Number($(id).value)*1000);
  const req={query:$("query").value,language:$("language").value,camera:$("search-camera").value||null,start_ms:val("from"),end_ms:val("to"),top_k:6,cloud_query_consent:$("cloud-query").checked};
  if(state.config?.engine==="color"||state.config?.engine==="foreground")req.min_score=.002;
  try{const result=await(await api("/api/search",json(req))).json();state.lastQuery=req;setStatus($("result-status"),(result.hits?.length||0)+" candidates · "+(result.scanned_frames||0)+" frames reviewed");if(!result.hits?.length){$("results").append(node("div","empty",result.message||"No candidates retrieved."));}else{for(const hit of result.hits)$("results").append(hitCard(hit,req));}}
  catch(err){setStatus($("result-status"),err.message,true);}finally{$("search").disabled=false;}
});
async function recordMedia(kind,seconds,showPreview=false){
  if(!navigator.mediaDevices?.getUserMedia||typeof MediaRecorder==="undefined")throw Error("Media recording is unavailable. Open on localhost or a secure browser origin.");
  const stream=await navigator.mediaDevices.getUserMedia(kind==="video"?{video:true,audio:false}:{audio:true,video:false});
  const chunks=[];
  const formats=kind==="video"?["video/webm;codecs=vp8","video/webm","video/mp4"]:["audio/webm;codecs=opus","audio/webm","audio/mp4"];
  const mimeType=formats.find(t=>MediaRecorder.isTypeSupported(t));
  let rec;
  try{
    rec=new MediaRecorder(stream,mimeType?{mimeType}:{});
    if(showPreview){$("camera-preview").srcObject=stream;$("camera-preview").hidden=false;}
    const promise=new Promise((resolve,reject)=>{
      rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
      rec.onstop=()=>resolve(new Blob(chunks,{type:rec.mimeType||mimeType||"application/octet-stream"}));
      rec.onerror=()=>reject(Error("Could not record media."));
    });
    rec.start();const timer=setTimeout(()=>{if(rec.state!=="inactive")rec.stop();},seconds*1000);
    try{return await promise;}finally{clearTimeout(timer);}
  }finally{stream.getTracks().forEach(t=>t.stop());if(showPreview){$("camera-preview").srcObject=null;$("camera-preview").hidden=true;}}
}
$("record-camera").addEventListener("click",async()=>{
  if(!$("authorized").checked){setStatus($("recording-status"),"Confirm permission before recording.",true);return;}
  const button=$("record-camera");button.disabled=true;setStatus($("recording-status"),"Recording a 15-second clip…");
  try{const blob=await recordMedia("video",15,true);const ext=blob.type.includes("mp4")?"mp4":"webm";setStatus($("recording-status"),"Clip recorded. Indexing…");await upload(new File([blob],"camera-recording."+ext,{type:blob.type}));setStatus($("recording-status"),"Camera clip indexed.");}
  catch(e){setStatus($("recording-status"),e.message,true);}finally{button.disabled=false;}
});
$("voice").addEventListener("click",async()=>{
  if(!$("cloud-query").checked){setStatus($("result-status"),"Enable microphone processing consent first.",true);return;}
  $("voice").disabled=true;setStatus($("result-status"),"Recording a 10-second voice query…");
  try{const blob=await recordMedia("audio",10);const ext=blob.type.includes("mp4")?"m4a":"webm";const form=new FormData();form.append("file",blob,"query."+ext);form.append("language",$("language").value);form.append("cloud_consent","true");const result=await(await api("/api/transcribe",{method:"POST",body:form})).json();$("query").value=result.transcript;if([...$("language").options].some(x=>x.value===result.language_code))$("language").value=result.language_code;setStatus($("result-status"),"Review the transcript, then search.");}
  catch(e){setStatus($("result-status"),e.message,true);}finally{$("voice").disabled=false;}
});
loadConfig().then(loadSources).catch(e=>setStatus($("mode-note"),e.message,true));
