const bytes=s=>Uint8Array.from(atob(s),x=>x.charCodeAt(0));
const text=s=>new TextEncoder().encode(s);
function key(raw){
  if(bytes(raw).length!==32)throw Error("key");
  return crypto.subtle.importKey("raw",bytes(raw),"AES-GCM",false,["encrypt","decrypt"]);
}
export async function seal(state,raw,ctx){
  const iv=crypto.getRandomValues(new Uint8Array(12));
  const result=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:text(ctx)},
    await key(raw),text(JSON.stringify(state)));
  return btoa(String.fromCharCode(...iv,...new Uint8Array(result)));
}
export async function unseal(data,raw,ctx){
  const buf=bytes(data);
  const result=await crypto.subtle.decrypt({name:"AES-GCM",iv:buf.slice(0,12),additionalData:text(ctx)},
    await key(raw),buf.slice(12));
  return JSON.parse(new TextDecoder().decode(result));
}
function check(ok){if(!ok)throw Error("input")}
function grant(s,r){
  check(r?.accessToken&&r.refreshToken&&Number(r.expiresIn)>0);
  s.token=r.accessToken;
  s.refresh=r.refreshToken;
  s.expires=Date.now()+Number(r.expiresIn)*1000;
}
export async function run(input,s,api,save,ownerEmail=""){
  const {action,email,code,device,room}=input;
  const now=Date.now();
  if(action==="send"){
    check(typeof email==="string"&&email.length<=254&&/^\S+@\S+\.\S+$/.test(email)&&!(s.retry>now));
    s.retry=now+60000;
    delete s.pending;
    await save();
    await api("config.auth.getAuthCode",{account:email.trim().toLowerCase(),accountType:0,accessTokenValidity:"1h"});
    s.pending={email:email.trim().toLowerCase(),until:now+600000,attempts:0};
    await save();
    return {sent:true};
  }
  if(action==="verify"){
    if(input.fromConsole===true){
      check(ownerEmail&&typeof code==="string"&&code.trim().length>0&&code.length<=32);
      if(!s.consoleLimit||s.consoleLimit.until<=now)s.consoleLimit={until:now+600000,attempts:0};
      check(s.consoleLimit.attempts<5);
      s.consoleLimit.attempts++;
      await save();
      grant(s,await api("config.auth.getToken",{account:ownerEmail,accountType:0,authCode:code.trim()}));
      delete s.consoleLimit;
      delete s.pending;
      delete s.sensor;
      await save();
      return {linked:true};
    }
    check(s.pending?.until>now&&s.pending.attempts<5&&typeof code==="string"&&code.length>0&&code.length<=32);
    s.pending.attempts++;
    await save();
    grant(s,await api("config.auth.getToken",{account:s.pending.email,accountType:0,authCode:code}));
    delete s.pending;
    delete s.sensor;
    await save();
    return {linked:true};
  }
  check(s.token&&["find","bind","read"].includes(action));
  if(s.expires<=now+900000){
    grant(s,await api("config.auth.refreshToken",{refreshToken:s.refresh}));
    await save();
  }
  if(action==="find"||action==="bind"){
    const fp=[];
    for(let pageNum=1;pageNum<=10;pageNum++){
      const {data}=await api("query.device.info",{pageNum,pageSize:50},s.token);
      for(const d of data)if(d.model==="lumi.motion.agl001"&&d.did)fp.push({device:d.did,name:d.name||"FP2"});
      if(data.length<50)break;
    }
    if(action==="find")return {sensors:fp};
    check(fp.some(d=>d.device===device)&&typeof room==="string"&&room.trim()&&room.length<=60);
    s.sensor={device,room:room.trim()};
    await save();
    return {bound:true};
  }
  check(s.sensor);
  const ids=["3.51.85","4.31.85","14.49.85","14.57.85"];
  const rows=await api("query.resource.value",{resources:[{subjectId:s.sensor.device,resourceIds:ids}]},s.token);
  return {room:s.sensor.room,readings:rows.filter(r=>r.subjectId===s.sensor.device&&ids.includes(r.resourceId)
    &&r.value!=null&&Number(r.timeStamp)>0).map(r=>({id:r.resourceId,time:Number(r.timeStamp),value:String(r.value)}))};
}
