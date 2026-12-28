// The API supplies the same scale metadata used to brief DeepSeek and JEV.
export function describeTrait(catalog,group,key,value){
  const scale=catalog.groups[group][key];
  const index=catalog.limits.filter(limit=>value>=limit).length;
  const level=scale.levels[index];
  const percent=Math.round(value*100)+" %";
  return {text:percent+" · "+level.label,direction:level.direction};
}
