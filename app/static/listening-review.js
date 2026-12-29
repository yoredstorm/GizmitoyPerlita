// Human listening notes, local to this browser. Never an inferred score.
export const listeningAxes = [
  ["story", "Entiendo la historia sin mirar la pantalla"],
  ["identity", "Distingo las dos personalidades"],
  ["reaction", "La réplica cambia lo que dice el otro"],
  ["acting", "Pausas, humor y emoción oportunos"],
  ["flow", "Vuelven al tema sin sonar a lectura"]
];
export function normalizeRatings(value) {
  const clean={};
  for(const [key] of listeningAxes){
    const score=value?.[key];
    if(Number.isInteger(score)&&score>=1&&score<=5)clean[key]=score;
  }
  return clean;
}
export function compareRatings(a,b){
  const old=normalizeRatings(a),current=normalizeRatings(b),delta={};
  for(const [key] of listeningAxes)if(old[key]!=null&&current[key]!=null)delta[key]=current[key]-old[key];
  return delta;
}
export function readReviews(storage){
  try{
    const all=JSON.parse(storage.getItem("gyp.listening-reviews.v1")||"[]");
    return Array.isArray(all)?all.filter(x=>x&&typeof x.id==="string"&&typeof x.label==="string").slice(0,30).map(x=>({id:x.id,label:x.label.slice(0,160),ratings:normalizeRatings(x.ratings)})):[];
  }catch{return [];}
}
export function saveReview(storage,entry){
  try{
    const ratings=normalizeRatings(entry.ratings),clean={id:entry.id,label:String(entry.label).slice(0,160),ratings};
    const rest=readReviews(storage).filter(x=>x.id!==entry.id);
    const result=(Object.keys(ratings).length?[clean,...rest]:rest).slice(0,30);
    storage.setItem("gyp.listening-reviews.v1",JSON.stringify(result));
    return true;
  }catch{return false;}
}
