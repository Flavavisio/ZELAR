import { createClient } from "npm:@supabase/supabase-js@2";
import { createHash } from "node:crypto";
import {seal,unseal,assertZ,clean,normalizeEmail,priceZ,slotZ,settingsZ,summaryZ,grantZ} from "./core.mjs";

function env(name:string) {
  const value = Deno.env.get(name);
  if (!value) throw Error("missing configuration");
  return value;
}

async function aqara(intent:string, data:unknown, token?:string) {
  const headers:Record<string,string> = {
    appid:env("AQARA_APP_ID"), keyid:env("AQARA_KEY_ID"),
    time:String(Date.now()), nonce:crypto.randomUUID().replaceAll("-","")
  };
  if (token) headers.accesstoken=token;
  const fields=Object.keys(headers).sort().map(k=>k+"="+headers[k]).join("&");
  headers.sign=createHash("md5").update((fields+env("AQARA_APP_KEY")).toLowerCase()).digest("hex");
  headers["Content-Type"]="application/json";
  const res=await fetch("https://open-ger.aqara.com/v3.0/open/api",{
    method:"POST", headers, body:JSON.stringify({intent,data}),
    signal:AbortSignal.timeout(10000),redirect:"error"
  });
  const reply=await res.json();
  if(intent.startsWith("config.auth.")){
    console.info(JSON.stringify({intent,http:res.status,code:Number(reply.code),requestId:/^[a-zA-Z0-9-]{8,64}$/.test(reply.requestId||"")?reply.requestId:undefined}));
  }
  if (!res.ok || reply.code!==0) throw Error("provider");
  return reply.result;
}

Deno.serve(async req=>{
  const headers={"Cache-Control":"no-store","Vary":"Origin",
    "Access-Control-Allow-Origin":Deno.env.get("ZELAR_ORIGIN")||"https://invalid.invalid",
    "Access-Control-Allow-Methods":"POST, OPTIONS",
    "Access-Control-Allow-Headers":"authorization, apikey, content-type, x-client-info"};
  const reply=(status:number,body:unknown)=>Response.json(body,{status,headers});
  if(req.method==="OPTIONS")return new Response(null,{status:204,headers});
  if(req.method!=="POST")return reply(405,{});
  try {
    const auth=req.headers.get("Authorization");
    if(!auth?.startsWith("Bearer "))return reply(401,{});
    const client=createClient(env("SUPABASE_URL"),env("SUPABASE_SERVICE_ROLE_KEY"),
      {auth:{persistSession:false,autoRefreshToken:false}});
    const {data:{user},error}=await client.auth.getUser(auth.slice(7));
    if(error||!user)return reply(401,{});
    if(!user.email_confirmed_at)return reply(403,{});
    const input=await req.json(),a=input.action,root=user.id===env("ZELAR_OWNER_ID");
    const table=(n:string)=>client.from("z_"+n);
    async function data(q:any){
      const r=await q;
      if(r.error?.code==='23505')throw Error('Z:Registo já associado ou posição ocupada. Atualiza a lista.');
      if(r.error)throw Error('db');
      return r.data;
    }
    const ok=(v:any={ok:true})=>reply(200,v);
    if(root){
      if(a==='home'){
        const companies=await data(table('companies').select('*').order('name'));
        const sites:any[]=[],periods:any[]=[];
        for(const [name,cols,arr] of [['sites','id,company_id,name,active',sites],['periods','id,company_id,site_id,started_at,ended_at',periods]] as const){
          for(let offset=0;;offset+=500){
            const page=await data(table(name).select(cols).order('id').range(offset,offset+499));
            arr.push(...page);
            if(page.length<500)break;
          }
        }
        return ok({role:'super',companies:companies.map((c:any)=>summaryZ(c,sites)),sites,periods});
      }
      if(a==='price'){
        await data(table('companies').update({price:priceZ(input.price)}).eq('id',input.company).select('id').single());
        return ok();
      }
      if(a==='invite'){
        const email=normalizeEmail(input.email);
        assertZ(email!==user.email?.toLowerCase(),'Utiliza um e-mail diferente do superadministrador.');
        let c=await data(table('companies').select('*').eq('email',email).maybeSingle());
        if(!c)c=await data(table('companies').insert({email,name:clean(input.name),price:priceZ(input.price)}).select().single());
        assertZ(!c.admin_id&&c.name===clean(input.name),'Este e-mail já pertence a uma empresa.');
        const invitation=await client.auth.admin.inviteUserByEmail(email);
        assertZ(!invitation.error&&invitation.data?.user?.id,'Convite não enviado. Confirma o endereço e o limite de envio do Supabase.');
        await data(table('companies').update({admin_id:invitation.data.user!.id}).eq('id',c.id).is('admin_id',null).select('id').single());
        return ok();
      }
      return reply(403,{});
    }
    const company=await data(table('companies').select('id,name').eq('admin_id',user.id).eq('enabled',true).maybeSingle());
    const family=!company;
    let cid=company?.id;
    if(family){
      if(!['home','read'].includes(a)||!user.email)return reply(403,{});
      const links=await data(table('family').select('site_id').eq('email',normalizeEmail(user.email)));
      if(!links.length)return reply(403,{});
      const sites=await data(table('sites').select('id,client_id,company_id,name,active,floorplan').in('id',links.map((x:any)=>x.site_id)).eq('active',true));
      const enabled=await data(table('companies').select('id').eq('enabled',true));
      const allowed=sites.filter((x:any)=>enabled.some((y:any)=>y.id===x.company_id));
      if(!allowed.length)return reply(403,{});
      if(a==='home'){
        const devices=await data(table('devices').select('id,site_id,room,name,slot').in('site_id',allowed.map((x:any)=>x.id)));
        return ok({role:'family',sites:allowed.map(({company_id,...s}:any)=>s),devices});
      }
      const target=allowed.find((x:any)=>x.id===input.site&&x.client_id===input.client);
      if(!target)return reply(403,{});
      cid=target.company_id;
    }
    const scoped=(n:string,cols='*')=>table(n).select(cols).eq('company_id',cid);
    if(a==='home'&&!family){
      const clients=await data(scoped('clients','id,name,account').order('name'));
      const sites=await data(scoped('sites').order('name'));
      const devices=await data(scoped('devices','id,site_id,room,name,slot').order('slot'));
      return ok({role:'admin',name:company.name,clients,sites,devices});
    }
    if(a==='alerts'&&!family)return ok({alerts:await data(scoped('alerts').order('occurred_at',{ascending:false}).limit(100))});
    if(a==='client'){
      const row=await data(table('clients').insert({company_id:cid,name:clean(input.name),account:normalizeEmail(input.email)}).select('id').single());
      return ok(row);
    }
    const c=await data(scoped('clients').eq('id',input.client).maybeSingle());
    if(!c)return reply(403,{});
    if(a==='site')return ok(await data(table('sites').insert({company_id:cid,client_id:c.id,name:clean(input.name)}).select('id').single()));
    const context=cid+':'+c.id+':'+env('AQARA_APP_ID'),key=env('ZELAR_KEY_B64');
    const s=c.sealed?await unseal(c.sealed,key,context):{};
    const save=async()=>{
      const revision=crypto.randomUUID(),sealed=await seal(s,key,context);
      const changed=await data(table('clients').update({sealed,revision}).eq('company_id',cid).eq('id',c.id).eq('revision',c.revision).select('id').maybeSingle());
      assertZ(changed,'Alteração simultânea. Atualiza a página.');
      c.revision=revision;
    };
    const now=Date.now();
    if(a==='status')return ok({linked:!!s.token,pending:s.until>now});
    if(a==='send'){
      assertZ(!(s.retry>now),'Aguarda um minuto antes de voltar a pedir o código.');
      s.retry=now+60000;
      await save();
      await aqara('config.auth.getAuthCode',{account:c.account,accountType:0,accessTokenValidity:input.shortSession===true?'1h':'7d'});
      s.until=now+600000;
      await save();return ok({sent:true});
    }
    if(a==='verify'){
      const code=clean(input.code,32);
      if(!(s.attemptWindow>now)){s.attemptWindow=now+600000;s.attempts=0;}
      assertZ(s.attempts<5,'Limite de tentativas atingido. Aguarda dez minutos.');
      s.attempts++;await save();
      grantZ(s,await aqara('config.auth.getToken',{account:c.account,accountType:0,authCode:code}));
      delete s.until;await save();return ok();
    }
    const site=await data(scoped('sites').eq('client_id',c.id).eq('id',input.site).maybeSingle());
    if(!site)return reply(403,{});
    if(a==='contacts'&&!family){
      assertZ(Array.isArray(input.contacts)&&input.contacts.length<=8);
      const contacts=input.contacts.map((v:any)=>{
        assertZ(typeof v?.phone==='string'&&/^\+?[\d ()-]{3,30}$/.test(v.phone)&&v.phone.replace(/\D/g,'').length>=3);
        return {name:clean(v.name,90),phone:v.phone.trim()};
      });
      await data(table('sites').update({emergency_contacts:contacts}).eq('id',site.id).eq('company_id',cid));
      return ok({contacts});
    }
    if(a==='members')return ok({members:await data(table('family').select('email').eq('site_id',site.id))});
    if(['grant','inviteFamily','revoke'].includes(a)){
      const email=normalizeEmail(input.email);
      if(a!=='revoke'){
        assertZ(email!==user.email?.toLowerCase(),'Utiliza o e-mail do familiar.');
        if(a==='inviteFamily'){
          const inv=await client.auth.admin.inviteUserByEmail(email);
          assertZ(!inv.error&&inv.data?.user?.id,'Convite não enviado. Se já tem conta, usa o acesso existente.');
        }
        await data(table('family').insert({site_id:site.id,email}));
      }else await data(table('family').delete().eq('site_id',site.id).eq('email',email));
      return ok();
    }
    if(a==='activate'){
      assertZ(typeof input.active==='boolean');
      await data(table('sites').update({active:input.active}).eq('company_id',cid).eq('id',site.id).select('id').single());
      return ok();
    }
    const devices=await data(scoped('devices').eq('client_id',c.id).eq('site_id',site.id));
    const sensor=devices.find((d:any)=>d.id===input.sensor);
    if(a==='layout'){
      const plan=input.plan;
      assertZ(Array.isArray(plan)&&plan.length<=24);
      const coord=(n:any)=>Number.isInteger(n)&&n>=0&&n<=100;
      const floorplan=plan.map((r:any)=>{
        assertZ([r.x,r.y,r.w,r.h].every(coord)&&r.w>=5&&r.h>=5&&r.x+r.w<=100&&r.y+r.h<=100);
        assertZ(Array.isArray(r.pins)&&r.pins.length<=4);
        return {name:clean(r.name,50),x:r.x,y:r.y,w:r.w,h:r.h,pins:r.pins.map((p:any)=>{
          assertZ(coord(p.x)&&coord(p.y)&&devices.some((d:any)=>d.id===p.id));
          if(p.axes!==undefined){
            assertZ(Array.isArray(p.axes)&&p.axes.length===6&&p.axes.every((n:unknown)=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n)<=1e7));
            const [a,b,c,d,e,f]=p.axes;
            assertZ(Math.abs((c-a)*(f-b)-(d-b)*(e-a))>=1e-8);
          }
          return {id:p.id,x:p.x,y:p.y,axes:p.axes};
        })};
      });
      const ids=floorplan.flatMap((r:any)=>r.pins.map((p:any)=>p.id));
      assertZ(new Set(ids).size===ids.length);
      await data(table('sites').update({floorplan}).eq('id',site.id).eq('company_id',cid));
      return ok();
    }
    if(a==='remove'&&sensor){
      await data(table('devices').delete().eq('company_id',cid).eq('id',sensor.id));
      return ok();
    }
    assertZ(s.token,'Autoriza primeiro a conta Aqara do cliente.');
    if(s.expires<=now+900000){
      grantZ(s,await aqara('config.auth.refreshToken',{refreshToken:s.refresh}));await save();
    }
    if(a==='find'||a==='bind'){
      const slot=slotZ(devices),fp=[],models=new Set<string>();
      let seen=0,total=0;
      for(let pageNum=1;pageNum<=10;pageNum++){
        const result=await aqara('query.device.info',{pageNum,pageSize:50},s.token);
        assertZ(Array.isArray(result?.data),'A Aqara não devolveu uma lista válida.');
        seen+=result.data.length;
        total=Number(result.totalCount)||0;
        for(const d of result.data){
          const model=String(d.model||'').trim().toLowerCase();
          models.add(/^[a-z0-9._-]{1,70}$/.test(model)?model:'desconhecido');
          if(model==='lumi.motion.agl001'&&d.did)fp.push({device:d.did,name:d.deviceName||d.name||'FP2'});
        }
        if(!result.data.length||(total?seen>=total:result.data.length<50))break;
      }
      const used=await data(scoped('devices','did').eq('client_id',c.id));
      const available=fp.filter(d=>!used.some((x:any)=>x.did===d.device));
      if(a==='find'){
        const report={seen,total,models:[...models].slice(0,12),matched:fp.length,available:available.length};
        console.info(JSON.stringify({intent:'query.device.info',...report}));
        return ok({sensors:available,...report});
      }
      const d=available.find(x=>x.device===input.device);
      assertZ(d,'Este FP2 não está disponível nesta conta.');
      await data(table('devices').insert({company_id:cid,client_id:c.id,site_id:site.id,slot,did:d!.device,name:d!.name,room:clean(input.room)}));
      return ok();
    }
    if(!sensor)return reply(403,{});
    if(a==='catalog'){
      const rows=await aqara('query.resource.info',{model:'lumi.motion.agl001'},s.token);
      assertZ(Array.isArray(rows));
      return ok({resources:rows.map((r:any)=>({id:r.resourceId,name:r.name,unit:r.unit,access:r.access,description:r.description}))});
    }
    if(a==='program'){
      const resources=settingsZ(input.mode,input.mount);
      await aqara('write.resource.device',[{subjectId:sensor.did,resources}],s.token);
      return ok({accepted:true});
    }
    assertZ(a==='read');
    const ids=['3.51.85','4.31.85','14.49.85','14.57.85'];
    const readIds=(resourceIds:string[])=>aqara('query.resource.value',{resources:[{subjectId:sensor.did,resourceIds}]},s.token);
    const rows=await readIds(ids);
    if(input.detail===true){
      const extra=['0.4.85','4.22.85','4.22.700'];
      if(rows.some((r:any)=>r.subjectId===sensor.did&&r.resourceId==='14.49.85'&&String(r.value)==='3'))
        extra.push(...Array.from({length:30},(_,i)=>'3.'+(i+1)+'.85'));
      try{
        const more=await readIds(extra);
        rows.push(...more.filter((r:any)=>extra.includes(r.resourceId)));
        ids.push(...extra);
      }catch{ /* Keep the basic presence and fall readings available. */ }
    }
    if(site.active){
      const alerts=rows.filter((r:any)=>r.subjectId===sensor.did&&r.resourceId==='4.31.85'&&['1','2'].includes(String(r.value))).flatMap((r:any)=>{
        const raw=Number(r.timeStamp),time=raw<1e12?raw*1000:raw;
        if(!Number.isFinite(time)||time<=0||time>Date.now()+60000)return [];
        return [{company_id:cid,client_id:c.id,site_id:site.id,device_id:sensor.id,room:sensor.room,kind:String(r.value)==='1'?'fall':'suspected',occurred_at:new Date(time).toISOString()}];
      });
      if(alerts.length)await data(table('alerts').upsert(alerts,{onConflict:'device_id,kind,occurred_at',ignoreDuplicates:true}));
    }
    return ok({room:sensor.room,readings:rows.filter((r:any)=>r.subjectId===sensor.did&&ids.includes(r.resourceId)&&r.value!=null&&Number(r.timeStamp)>0).map((r:any)=>({id:r.resourceId,time:Number(r.timeStamp),value:String(r.value)}))});
  }catch(e){
    const reason=e instanceof Error?e.message:'';
    if(reason.startsWith('Z:'))return reply(400,{error:reason.slice(2)});
    if(reason==='provider')return reply(502,{error:'A Aqara recusou o pedido. Confirma a conta europeia e a validade da autorização.'});
    return reply(503,{error:'Serviço indisponível. Tenta novamente.'});
  }
});
