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
export function assertZ(ok,msg='Pedido inválido.'){if(!ok)throw new Error('Z:'+msg)}
export function clean(s,len=90){
  assertZ(typeof s==='string'&&s.trim().length&&s.trim().length<=len,'Verifica os campos preenchidos.');
  return s.trim();
}
export function normalizeEmail(v){
  const email=clean(v,254).toLowerCase();
  assertZ(/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email),'E-mail inválido.');
  return email;
}
export function priceZ(v){
  assertZ(v===null||(Number.isInteger(v)&&v>=0&&v<=100000000),'Preço inválido.');
  return v;
}
export function slotZ(devices){
  const slot=[1,2,3,4].find(n=>!devices.some(d=>d.slot===n));
  assertZ(slot,'Esta instalação já tem quatro sensores.');
  return slot;
}
export function settingsZ(mode,mount){
  const wall={wall:'1',left:'2',right:'3'};
  assertZ((mode==='5'&&mount==='ceiling')||(['1','3'].includes(mode)&&Object.hasOwn(wall,mount)),'Para quedas seleciona teto. Para presença ou zonas seleciona parede ou canto.');
  const resources=[{resourceId:'14.49.85',value:mode}];
  if(mount!=='ceiling')resources.push({resourceId:'14.57.85',value:wall[mount]});
  return resources;
}
export function summaryZ(c,sites){
  const list=sites.filter(s=>s.company_id===c.id);
  const active=list.filter(s=>s.active).length;
  return {id:c.id,name:c.name,email:c.email,enabled:c.enabled,invited:!!c.admin_id,price:c.price,active,total:list.length,amount:c.price===null?null:active*c.price};
}
export function grantZ(s,r){
  assertZ(r?.accessToken&&r.refreshToken&&Number(r.expiresIn)>0,'A autorização não foi concluída.');
  Object.assign(s,{token:r.accessToken,refresh:r.refreshToken,expires:Date.now()+Number(r.expiresIn)*1000});
}
