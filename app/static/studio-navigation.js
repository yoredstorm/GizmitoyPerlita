// UI navigation only. Episode state, playback and network requests stay with app.js.
const $=id=>document.getElementById(id);
export function closeMoreMenu(){
  const nav=document.querySelector(".nav"),more=$("nav-more");
  nav?.classList.remove("more-open");
  more?.setAttribute("aria-expanded","false");
}
function toggleMoreMenu(){
  const nav=document.querySelector(".nav"),more=$("nav-more"),sheet=$("nav-more-sheet");
  if(!nav||!more||!sheet)return;
  const open=!nav.classList.contains("more-open");
  nav.classList.toggle("more-open",open);
  more.setAttribute("aria-expanded",String(open));
  if(open)sheet.querySelector(".nav-btn")?.focus({preventScroll:true});
}
function openLiveTab(name){
  const tabs=[...document.querySelectorAll("[data-live-tab]")];
  const panels=[...document.querySelectorAll("[data-live-panel]")];
  if(!tabs.length)return;
  for(const tab of tabs){
    const selected=tab.dataset.liveTab===name;
    tab.classList.toggle("active",selected);
    tab.setAttribute("aria-selected",String(selected));
    tab.tabIndex=selected?0:-1;
  }
  for(const panel of panels)panel.hidden=panel.dataset.livePanel!==name;
}
function setModFilter(name){
  document.querySelectorAll("[data-mod-filter]").forEach(btn=>{
    const selected=btn.dataset.modFilter===name;
    btn.classList.toggle("active",selected);
    btn.setAttribute("aria-pressed",String(selected));
  });
  const comments=$("comments");
  if(comments)comments.hidden=name!=="approved";
  document.querySelectorAll("[data-mod-panel]").forEach(panel=>{panel.hidden=panel.dataset.modPanel!==name;});
}
function openArchiveTab(id){
  const library=id!=="memory";
  $("archive-library").hidden=!library;
  $("archive-memory").hidden=library;
  document.querySelectorAll("[data-archive-tab]").forEach(tab=>{
    const on=tab.dataset.archiveTab===(library?"library":"memory");
    tab.classList.toggle("active",on);
    tab.setAttribute("aria-selected",String(on));
    tab.tabIndex=on?0:-1;
  });
}

export function renderModerationAlerts(count){
  const value=Math.max(0,Number(count)||0);
  const label=value===1?"1 comentario por revisar":value+" comentarios por revisar";
  for(const id of ["nav-review-count","chat-review-count","review-filter-count"]){
    const node=$(id);if(!node)continue;
    node.hidden=!value;node.textContent=value>99?"99+":String(value);
    node.title=label;
  }
  const studio=document.querySelector('[data-view="studio"]');
  studio?.setAttribute("aria-label",value?"Estudio · "+label:"Estudio");
  $("live-tab-chat")?.setAttribute("aria-label",value?"Chat · "+label:"Chat");
  const status=$("moderation-alert-status");
  if(status&&status.textContent!==(value?label:""))status.textContent=value?label:"";
}
function bindTabs(selector,key,activate){
  const tabs=[...document.querySelectorAll(selector)];
  for(const [i,tab] of tabs.entries()){
    tab.addEventListener("click",()=>activate(tab.dataset[key]));
    tab.addEventListener("keydown",e=>{
      const next={ArrowRight:(i+1)%tabs.length,ArrowLeft:(i-1+tabs.length)%tabs.length,Home:0,End:tabs.length-1}[e.key];
      if(next===undefined)return;
      e.preventDefault();activate(tabs[next].dataset[key]);tabs[next].focus();
    });
  }
}
export function installStudioNavigation({switchView,closeAudioDrawer}){
  bindTabs("[data-archive-tab]","archiveTab",openArchiveTab);
  bindTabs("[data-live-tab]","liveTab",openLiveTab);
  openArchiveTab("library");
  document.querySelectorAll(".nav-btn").forEach(b=>b.addEventListener("click",()=>{if(b.dataset.view)switchView(b.dataset.view);}));
  document.querySelector(".brand").addEventListener("click",e=>{e.preventDefault();switchView("studio");});
  $("nav-more")?.addEventListener("click",e=>{e.stopPropagation();toggleMoreMenu();});
  document.addEventListener("click",e=>{if(!e.target.closest?.(".nav"))closeMoreMenu();});
  $("jump-live-chat").addEventListener("click",()=>{openLiveTab("chat");$("live-chat").scrollIntoView({behavior:"smooth",block:"start"});$("comment-name").focus({preventScroll:true});});
  $("publish-engine")?.addEventListener("click",()=>switchView("engine"));
  document.querySelectorAll("[data-mod-filter]").forEach(btn=>btn.addEventListener("click",()=>setModFilter(btn.dataset.modFilter)));
  $("producer-batch-open")?.addEventListener("click",()=>{const dialog=$("producer-batch");if(dialog&&!dialog.open)dialog.showModal();});
  $("audio-drawer-close")?.addEventListener("click",closeAudioDrawer);
  document.addEventListener("keydown",e=>{
    if(e.key!=="Escape"||e.defaultPrevented||$("producer-batch")?.open)return;
    if(document.querySelector(".nav")?.classList.contains("more-open")){
      e.preventDefault();closeMoreMenu();$("nav-more")?.focus({preventScroll:true});return;
    }
    if(!$("workspace-audio")?.hidden){e.preventDefault();closeAudioDrawer();}
  });
  openLiveTab("chat");setModFilter("approved");
}
