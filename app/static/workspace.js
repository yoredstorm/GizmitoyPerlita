// Workspace navigation is independent of playback and emission.
// The DOM stays mounted, so switching tabs never recreates audio controls.
export const workspaceIds=["prepare","live","review"];
export const workspacePanels=["prepare","live","audio","review"];
export function initialWorkspace(episode){
  if(!episode||episode.plan&&!episode.plan.approved)return "prepare";
  return episode.status==="finished"?"review":"live";
}
export class StudioWorkspace{
  constructor(root,onChange=()=>{}){
    this.root=root;this.onChange=onChange;this.active="prepare";this.step="prepare";
    this.tabs=[...root.querySelectorAll("[data-studio-tab]")];
    this.panels=[...root.querySelectorAll("[data-studio-panel]")];
    for(const tab of this.tabs){
      tab.addEventListener("click",()=>this.open(tab.dataset.studioTab,{user:true}));
      tab.addEventListener("keydown",e=>{
        const i=this.tabs.indexOf(tab);let next=null;
        if(e.key==="ArrowRight")next=(i+1)%this.tabs.length;
        if(e.key==="ArrowLeft")next=(i-1+this.tabs.length)%this.tabs.length;
        if(e.key==="Home")next=0;if(e.key==="End")next=this.tabs.length-1;
        if(next!==null){e.preventDefault();this.open(this.tabs[next].dataset.studioTab,{user:true,focus:true});}
      });
    }
    root.querySelectorAll("[data-workspace-jump]").forEach(b=>b.addEventListener("click",()=>this.open(b.dataset.workspaceJump,{user:true,focus:true})));
    this.open("prepare");
  }
  setDrawer(open){
    const audio=this.panels.find(panel=>panel.dataset.studioPanel==="audio");
    const mix=this.root.querySelector("#tab-audio");
    if(audio)audio.hidden=!open;
    this.root.dataset.audioDrawer=open?"open":"closed";
    if(mix){
      mix.classList.toggle("active",open);
      mix.setAttribute("aria-pressed",String(open));
      mix.setAttribute("aria-expanded",String(open));
    }
  }
  open(id,{user=false,focus=false}={}){
    if(!workspacePanels.includes(id))return false;
    if(id==="audio"){
      if(this.step!=="live")this.open("live",{user,focus:false});
      this.setDrawer(true);
      this.active="audio";
      this.onChange(id);
      return true;
    }
    this.step=id;this.active=id;this.root.dataset.workspace=id;
    this.setDrawer(false);
    for(const panel of this.panels){
      if(panel.dataset.studioPanel==="audio")continue;
      panel.hidden=panel.dataset.studioPanel!==id;
    }
    for(const tab of this.tabs){
      const selected=tab.dataset.studioTab===id;
      tab.classList.toggle("active",selected);tab.setAttribute("aria-selected",String(selected));tab.tabIndex=selected?0:-1;
      if(selected&&focus)tab.focus({preventScroll:true});
    }
    if(user&&typeof window!=="undefined")window.scrollTo({top:0,behavior:"instant"});
    this.onChange(id);return true;
  }
}
// Native form validation must reveal controls in collapsed sections.
export function revealInvalid(target){
  let parent=target?.parentElement;
  while(parent){if(parent.tagName==="DETAILS")parent.open=true;parent=parent.parentElement;}
}
