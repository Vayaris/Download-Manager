// One authenticated shell. Keep only the three known views in memory.
const DMNavigation = (() => {
  const routes = new Map([["/","downloads"],["/plex-page","plex"],["/settings-page","settings"]]);
  const loaded = new Map();
  const positions = new Map();
  const lastRefresh = new Map();
  const loader = document.getElementById("dm-loading");
  const links = [...document.querySelectorAll(".header .nav-tab[href],.mobile-nav a[href]")];
  const view = name => document.getElementById("dm-"+name);
  let current = "downloads", lastSettings = "", revision = 0, started=false;
  let lastUrl="";
  const title = document.title;

  function script(name) {
    return new Promise((resolve,reject)=>{
      const tag=document.createElement("script");
      tag.src="/static/js/"+name+".js?v=nav1";
      tag.onload=resolve;
      tag.onerror=()=>{tag.remove();reject(new Error("Script unavailable"));};
      document.head.append(tag);
    });
  }

  async function mount(name) {
    const response=await fetch("/static/views/"+name+".html?v=nav1");
    if(!response.ok) throw new Error("View unavailable");
    const panel=view(name);
    panel.innerHTML=await response.text();
    applyTranslations(panel);
    await script(name);
    if(name==="settings"){
      void bootSettings();
      await script("services-panel");
    } else {
      initPlexPageEvents();
    }
  }

  function refresh(name) {
    if(name==="settings") window.dispatchEvent(new Event("dm-category"));
    if(name==="downloads") window.dispatchEvent(new Event("dm-downloads-visible"));
    const now=Date.now();
    if(now-(lastRefresh.get(name)||0)<15000)return;
    const visited=lastRefresh.has(name);
    lastRefresh.set(name,now);
    if(name==="plex") loadPlexPage();
    if(name==="settings" && visited && location.hash==="#diagnostics") loadDiagnostics();
    if(name==="downloads" && (visited || revision>1)){
      loadStorageOverview();
      updateWorkspaceSpeedLimit();
      checkPendingDuplicateConflicts();
      if(!historyInteractionInProgress() && historyState.groups.length<=50)loadHistory();
    }
  }

  async function show(focus=false){
    if(lastUrl===location.href)return;
    lastUrl=location.href;
    const name=routes.get(location.pathname);
    if(!name)return;
    const ticket=++revision;
    const changed=current!==name;
    if(changed){
      positions.set(current,window.scrollY);
      if(current==="settings" && document.getElementById("health-panel")?.open) document.getElementById("health-panel").close();
      view(current).hidden=true;
      current=name;
    }
    if(name==="settings")lastSettings=location.hash;
    for(const a of links){
      const on=a.pathname===location.pathname;
      a.classList.toggle("active",on);
      if(on)a.setAttribute("aria-current","page");
      else a.removeAttribute("aria-current");
    }
    const selected=links.find(a=>a.pathname===location.pathname);
    document.title=name==="downloads"?title:selected.textContent.trim()+" · "+title;
    loader.hidden=true;
    if(name!=="downloads" && !loaded.has(name)){
      loader.hidden=false;
      loaded.set(name,mount(name));
    }
    if(loaded.has(name) && !view(name).dataset.mounted){
      try { await loaded.get(name); view(name).dataset.mounted="1"; }
      catch {
        if(ticket===revision){
          loader.hidden=false;
          loader.textContent=dmText("Chargement impossible. ","Loading failed. ");
          const retry=document.createElement("button");
          retry.className="btn";
          retry.textContent=dmText("Recharger","Reload");
          retry.onclick=()=>location.reload();
          loader.append(retry);
        }
        return;
      }
    }
    if(ticket!==revision || window.dmSessionEnded)return;
    loader.hidden=true;
    view(name).hidden=false;
    refresh(name);
    if(changed){
      if(focus)view(name).focus({preventScroll:true});
      window.scrollTo({top:positions.get(name)||0,behavior:"instant"});
    }
  }

  function navigate(event){
    if(event.defaultPrevented || event.button!==0 || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey)return;
    const a=event.target.closest("a[href]");
    if(!a || a.target || a.hasAttribute("download"))return;
    const url=new URL(a.href);
    if(url.origin!==location.origin || url.search || !routes.has(url.pathname))return;
    if(!a.matches(".nav-tab,.mobile-nav a,.settings-categories a") && !a.getAttribute("href").startsWith("/"))return;
    event.preventDefault();
    if(url.pathname==="/settings-page" && !url.hash)url.hash=lastSettings;
    if(location.href!==url.href)history.pushState(null,"",url);
    show(true);
  }

  function start(){
    if(started)return;
    started=true;
    history.scrollRestoration="manual";
    document.addEventListener("click",navigate);
    window.addEventListener("popstate",()=>show(true));
    window.addEventListener("hashchange",()=>{if(current==="settings")show();});
    document.addEventListener("visibilitychange",()=>{
      if(!document.hidden && !view(current).hidden)refresh(current);
    });
    window.addEventListener("pageshow",e=>{if(e.persisted)location.reload();});
    show();
  }
  return {start};
})();
