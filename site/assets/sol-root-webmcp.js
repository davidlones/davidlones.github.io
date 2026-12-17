// Installed articles create their voice selector when a post is opened.
// Prerecorded screenplay editions keep their actual fixed soundtracks.
(function bindArticleVoices() {
  if (!document.getElementById("desktop")) return;
  const selector='select[aria-label="Article voice"]';
  async function refresh(select) {
    try {
      const r=await fetch("/v1/audio/voices",{credentials:"omit",cache:"no-store"});
      if(!r.ok)return;
      const {voices}=await r.json();
      if(!voices?.length || !select.isConnected)return;
      const previous=select.value;
      select.replaceChildren(...voices.map(v=>new Option(v.description+" · "+v.id,v.id)));
      if(voices.some(v=>v.id===previous))select.value=previous;
    }catch{}
  }
  new MutationObserver(records=>{
    for(const record of records)for(const node of record.addedNodes){
      if(node.nodeType!==1 || node.tagName==="OPTION")continue;
      if(node.matches(selector))void refresh(node);
      for(const el of node.querySelectorAll(selector))void refresh(el);
    }
  }).observe(document.body,{childList:true,subtree:true});
  window.addEventListener("focus",()=>document.querySelectorAll(selector).forEach(refresh));
})();
// Desktop extensions load independently of WebMCP support. Use a top-level
// document because the speech gateway forbids embedded Owner sessions.
(function mountSpeechLaunchers(){
  const desktop = document.getElementById("desktop");
  const grid = document.querySelector("#start-menu .start-grid");
  if (!desktop || !grid || desktop.querySelector('[href="/speech/"]')) return;
  for (const parent of [desktop,grid]) {
    const tile = document.createElement("a");
    tile.href="/speech/";
    tile.target="_blank";
    tile.rel="noopener";
    tile.setAttribute("aria-label","Open Text to Speech");
    const icon = new Image(36,36);
    icon.src="/assets/sol-speech.svg";
    icon.alt="";
    const name=document.createElement(parent===desktop?"span":"strong");
    name.textContent="Text to Speech";
    if(parent===desktop){
      tile.className="icon";
      tile.dataset.desktopGroup="system";
      tile.dataset.desktopOrder="1.66";
      tile.append(icon,name);
      desktop.append(tile);
    } else {
      tile.className="start-card";
      icon.style.cssText="width:24px;height:24px;vertical-align:middle;margin-right:7px";
      name.prepend(icon);
      const text=document.createElement("span");
      text.textContent="Record a reading or a multi-voice scene. Download MP3 or WAV.";
      tile.append(name,text);
      tile.addEventListener("click",()=>document.getElementById("start-menu-close")?.click());
      grid.prepend(tile);
    }
  }
  window.dispatchEvent(new Event("resize"));
})();
(async function registerRootTools() {
  if (window.SOL_STATIC_ARCHIVE) return;
  const context = document.modelContext ?? navigator.modelContext;
  if (!context?.registerTool) return;
  const manifest = await fetch("/assets/sol-root-api.json?v=20261215.1",{credentials:"omit"}).then(r=>r.json());
  const result = text => ({content:[{type:"text",text}]});
  const registered = [];
  const catalogDetails = [];
  async function register(name,description,inputSchema,readOnlyHint,execute) {
    await context.registerTool({name,description,inputSchema,
      annotations:{readOnlyHint,consequentialHint:!readOnlyHint},execute});
    registered.push(name);
    document.dispatchEvent(new CustomEvent("sol:registered-tool",{detail:{name}}));
  }
  async function readResponse(response) {
    if (!response.ok) throw Error("SOL returned HTTP "+response.status);
    const reader=response.body?.getReader();
    if (!reader) return "";
    const decoder=new TextDecoder(); let text="",size=0;
    try {
      while(true) {
        const part=await reader.read();
        if(part.done) return text+decoder.decode();
        size+=part.value.byteLength;
        if(size>512000) throw Error("Response exceeds 500 KiB. Narrow the request or open the service directly.");
        text+=decoder.decode(part.value,{stream:true});
      }
    } finally {await reader.cancel();}
  }
  function confirmSubmission(name,input) {
    const preview=JSON.stringify(input,null,2);
    if (preview.length>1600) throw Error("Use the service page to review a large submission.");
    if (!confirm("Submit to SOL using "+name+"? Review the destination and content.\n\n"+preview))
      throw Error("Cancelled before submission");
  }
  const empty={type:"object",properties:{},additionalProperties:false};
  await register("listSolSiteApis","Discover site API contracts, native service entry points and callable root tools.",empty,true,
    ()=>result(JSON.stringify({tools:registered,operations:manifest.catalog,services:manifest.references,remoteMcp:catalogDetails})));
  for(const op of manifest.operations) {
    const schema={...op.schema,additionalProperties:false};
    await register(op.name,op.description,schema,op.read,async input=>{
      const url=new URL(op.path,location.origin);
      if(url.origin!==location.origin) throw Error("Invalid service origin");
      if(!op.read || !["GET","HEAD"].includes(op.method)) confirmSubmission(op.name,input);
      if(op.query) for(const [key,value] of Object.entries(input)) {
        if(!Object.hasOwn(schema.properties||{},key)) throw Error("Unknown argument");
        if(value!=null) url.searchParams.set(key,String(value));
      }
      const response=await fetch(url,{method:op.method,credentials:"omit",redirect:"error",cache:"no-store",
        signal:AbortSignal.timeout(90000),headers:op.query?{}:{"Content-Type":"application/json"},
        body:op.query?undefined:JSON.stringify(input)});
      return result(op.method==="HEAD" && response.ok ? JSON.stringify({status:response.status}):await readResponse(response));
    });
  }

  // Discover the server's published schemas. Invoke only reviewed public tool names.
  async function attachMcp(path,allowed) {
    const endpoint=new URL(path,location.origin);
    async function rpc(method,params,id,session) {
      const response=await fetch(endpoint,{method:"POST",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(90000),
        headers:{"Content-Type":"application/json",Accept:"application/json, text/event-stream",...(session?{"mcp-session-id":session}:{})},
        body:JSON.stringify({jsonrpc:"2.0",method,params,id})});
      const raw=await readResponse(response);
      const event=response.headers.get("Content-Type")?.includes("text/event-stream")
        ? raw.split(/\r?\n/).find(line=>line.startsWith("data:"))?.slice(5):raw;
      const message=JSON.parse(event);
      if(message.error) throw Error(message.error.message);
      return {value:message.result,session:response.headers.get("mcp-session-id")};
    }
    async function invoke(method,params) {
      const {session}=await rpc("initialize",{protocolVersion:"2025-03-26",capabilities:{},clientInfo:{name:"sol-root-webmcp",version:"1"}},1);
      try {return (await rpc(method,params,2,session)).value;}
      finally {if(session) await fetch(endpoint,{method:"DELETE",credentials:"omit",redirect:"error",headers:{"mcp-session-id":session}}).catch(()=>{});}
    }
    for (const t of (await invoke("tools/list",{})).tools) {
      catalogDetails.push({name:t.name,endpoint:path,access:allowed.includes(t.name)?"root tool":"use existing connector authorization"});
      if(!allowed.includes(t.name)||registered.includes(t.name)) continue;
      if (["list_voices","synthesize_speech","generate_audio_drama","get_speech_job","get_speech_audio"].includes(t.name)) {
        const read=["list_voices","get_speech_job","get_speech_audio"].includes(t.name);
        await register(t.name,t.description,t.inputSchema,read,async args=>{
          if(!read) confirmSubmission(t.name,args);
          if(read && t.name!=="list_voices" && !/^[a-f0-9]{48}$/.test(args.id))throw Error("Invalid job ID");
          const target=t.name==="list_voices"?"voices":read?"jobs/"+args.id:"jobs";
          const r=await fetch("/v1/audio/"+target,{credentials:"omit",cache:"no-store",redirect:"error",
            ...read?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(args)}});
          const raw=await readResponse(r);
          const response=result(raw);
          try {
            const job=JSON.parse(raw);
            if(job.playback_link)response.content.push({type:"text",text:job.playback_link});
          } catch {}
          return response;
        });
        continue;
      }
      const read=t.annotations?.readOnlyHint===true && !t.name.startsWith("requestInstallation");
      await register(t.name,t.description,t.inputSchema,read,args=>{
        if(!read) confirmSubmission(t.name,args);
        return invoke("tools/call",{name:t.name,arguments:args});
      });
    }
  }
  await Promise.allSettled(Object.entries(manifest.mcp).map(([endpoint,names])=>attachMcp(endpoint,names)));
})().catch(error=>console.error("SOL root tool registration:",error.message));
