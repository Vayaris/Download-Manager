const dmText = (fr,en) => getLang()==="fr" ? fr : en;

function dmConfirm(message, destructive=false) {
  return new Promise(resolve=>{
    const dlg=document.createElement("dialog");
    dlg.className="dm-dialog";
    dlg.setAttribute("aria-label",dmText("Confirmation","Confirmation"));
    dlg.innerHTML='<form method="dialog"><h3>Confirmation</h3><p></p><footer><button autofocus class="btn" value="cancel"></button><button class="btn btn-primary" value="ok"></button></footer></form>';
    dlg.querySelector("p").textContent=message;
    dlg.querySelector("[value=cancel]").textContent=dmText("Annuler","Cancel");
    const ok=dlg.querySelector("[value=ok]");
    ok.textContent=destructive?dmText("Supprimer","Delete"):dmText("Confirmer","Confirm");
    if(destructive) ok.classList.add("dm-danger");
    dlg.addEventListener("close",()=>{resolve(dlg.returnValue==="ok");dlg.remove();},{once:true});
    document.body.append(dlg);
    dlg.showModal();
  });
}

const incidents = (() => {
  const key="dm-events-v3";
  const bell=document.createElement("button");
  bell.type="button";
  bell.className="dm-bell";
  bell.setAttribute("aria-haspopup","dialog");
  bell.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M5 10a7 7 0 0 1 14 0v5l2 3H3l2-3zM10 21h4"/></svg><sup></sup>';
  function placeBell(){
    const mobile=document.querySelector(".mobile-nav");
    const parent=mobile && getComputedStyle(mobile).display!=="none"?mobile:document.querySelector(".header-right");
    if(parent && parent!==bell.parentElement)parent.append(bell);
  }
  window.addEventListener("resize",placeBell);
  placeBell();
  const dlg=document.createElement("dialog");
  dlg.className="dm-dialog dm-events";
  dlg.setAttribute("aria-label","Notifications");
  dlg.innerHTML='<form method="dialog"><h3>Notifications</h3><ol></ol><footer><button class="btn" type="button"></button><button class="btn btn-primary"></button></footer></form>';
  document.body.append(dlg);
  const messages={
    failed:["Échec du téléchargement","Download failed"],
    complete:["File terminée","Queue finished"],
    batch:["Lot terminé","Batch finished"],
    file:["Fichier terminé","File completed"],
    storage:["Stockage indisponible","Storage unavailable"],
    ready:["Stockage rétabli","Storage restored"],
    recovery:["Reprise du téléchargement","Download resumed"],
    offline:["Moteur à vérifier","Engine needs attention"],
    online:["Moteur opérationnel","Engine available"],
    update:["Mise à jour disponible","Update available"]
  };
  function read(){
    try {return JSON.parse(localStorage.getItem(key)||"[]").filter(e=>Object.hasOwn(messages,e.code)).slice(0,50);}
    catch {return [];}
  }
  function paint(events){
    const count=events.filter(e=>!e.seen).length;
    bell.querySelector("sup").textContent=count||"";
    bell.title="Notifications · "+count;
    bell.setAttribute("aria-label",bell.title);
    const list=dlg.querySelector("ol");
    list.replaceChildren();
    for(const entry of events){
      const li=document.createElement("li");
      const time=document.createElement("small");
      time.textContent=new Date(entry.at).toLocaleString(getLang());
      li.textContent=dmText(...messages[entry.code])+(entry.n>1?" × "+entry.n:"");
      li.append(time);
      list.append(li);
    }
    if(!events.length)list.textContent=dmText("Aucune notification","No notifications");
    dlg.querySelector("[type=button]").textContent=dmText("Tout effacer","Clear all");
    dlg.querySelector(".btn-primary").textContent=dmText("Fermer","Close");
  }
  function save(events){
    try{localStorage.setItem(key,JSON.stringify(events.slice(0,50)));}catch{}
    paint(events.slice(0,50));
  }
  bell.onclick=()=>{save(read().map(e=>({...e,seen:true})));dlg.showModal();};
  dlg.querySelector("[type=button]").onclick=()=>save([]);
  window.addEventListener("storage",e=>{if(e.key===key)paint(read());});
  paint(read());
  return code=>{
    if(!Object.hasOwn(messages,code))return;
    const events=read(),now=Date.now();
    const previous=events[0];
    const n=previous?.code===code && now-previous.at<60000 ? events.shift().n+1 : 1;
    events.unshift({code,at:now,n,seen:dlg.open});
    save(events);
  };
})();

function transferMessage(item) {
  const raw=String(item.error_msg||"");
  const code=raw.split(/: | - /).at(-1);
  const labels={
    access:["Accès refusé ou lien expiré","Access denied or expired link"],
    space:["Espace insuffisant","Not enough space"],
    permission:["Écriture refusée","Write access denied"],
    missing:["Source introuvable","Source unavailable"],
    authentication:["Authentification nécessaire","Authentication required"],
    cookies:["Actualiser les cookies YouTube","Refresh YouTube cookies"],
    integrity:["Fichier à vérifier","File verification required"],
    timeout:["Délai dépassé","Request timed out"],
    interrupted:["Transfert interrompu","Transfer interrupted"],
    "Storage offline":["Disque indisponible","Disk unavailable"],
    "Storage full":["Espace insuffisant","Not enough space"],
    "Storage changed":["Volume différent","Different volume"],
    "Storage not writable":["Écriture refusée","Write access denied"]
  };
  let text=Object.hasOwn(labels,code)?dmText(...labels[code]):dmText("Intervention nécessaire","Attention required");
  if(item.status==="error" && item.retry_after!=null){
    const at=new Date(Date.parse(item.updated_at)+item.retry_after*1000);
    text+=" · "+dmText("Nouvel essai à ","Retry at ")+at.toLocaleTimeString(getLang());
  }
  return text;
}
