export const ids=["RRA_IN","RRA_OUT","RRV_IN","RRV_OUT","LRA_IN","LRA_OUT","LRV_IN","LRV_OUT"];
export const labels={LRA:"左肾动脉",RRA:"右肾动脉",LRV:"左肾静脉",RRV:"右肾静脉"};
export const choices={shift_mm:[-2,-1,-.5,0,.5,1,2],tilt_u_deg:[-10,-5,0,5,10],tilt_v_deg:[-10,-5,0,5,10]};
const decisions=["pending","retain","revise","unknown"];
const reasons=["none","area","clearance","branch","orientation","resolution"];
export function fresh(){return Object.fromEntries(ids.map(id=>[id,{port_id:id,decision:"pending",reason:"none",mode:"shift_mm",value:0}]))}
export function encode(records,digest){
  return JSON.stringify({schema:"healthhub.port-review.v1",ports_sha256:digest,
    frame:"BP3D-mm",scale:.85,choices:ids.map(id=>records[id])},null,2)+"\n";
}
function fields(record,keys){
  if(!record||Array.isArray(record)||typeof record!=="object"||
    Object.keys(record).join("|")!==keys.join("|")||keys.some(k=>!Object.hasOwn(record,k)))throw Error("字段无效");
}
export function decode(raw,digest){
  if(raw.length>16384)throw Error("文件过长");
  let item;
  try{item=JSON.parse(raw)}catch{throw Error("无法解析复核单")}
  fields(item,["schema","ports_sha256","frame","scale","choices"]);
  if(item.schema!=="healthhub.port-review.v1"||item.frame!=="BP3D-mm"||item.scale!==.85||
     item.ports_sha256!==digest||!Array.isArray(item.choices)||item.choices.length!==8)throw Error("复核单批次、单位或数量不匹配");
  const records=fresh();
  item.choices.forEach((entry,index)=>{
    fields(entry,["port_id","decision","reason","mode","value"]);
    if(entry.port_id!==ids[index]||!decisions.includes(entry.decision)||!reasons.includes(entry.reason)||
      typeof entry.mode!=="string"||!Object.hasOwn(choices,entry.mode)||!choices[entry.mode].includes(entry.value))
      throw Error("存在缺失、重复或无效的端面记录");
    records[entry.port_id]=entry;
  });
  if(encode(records,digest)!==raw.replace(/\r\n/g,"\n"))throw Error("请选择本页导出的原始文件，不能有重复字段或额外内容");
  return records;
}
export function trial(p,record){
  if(record.value===0)return p.trials[0];
  const value=p.trials.find(v=>v.mode===record.mode&&v.value===record.value);
  if(!value)throw Error("未知试切");
  return value;
}
export function localPoint(p,xyz,origin,axis){
  // Project into the base frame after the shortest rotation from the trial axis.
  const v=xyz.map((a,i)=>a-origin[i]);
  const dot=(a,b)=>a.reduce((r,k,i)=>r+k*b[i],0);
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const fixed=p.trials[0].axis;
  const k=cross(axis,fixed),kv=cross(k,v),kkv=cross(k,kv),d=1+dot(axis,fixed);
  const w=v.map((a,i)=>a+kv[i]+kkv[i]/d);
  return p.basis.map(u=>dot(w,u));
}
