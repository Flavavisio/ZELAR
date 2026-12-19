import { createClient } from "npm:@supabase/supabase-js@2";
import { createHash } from "node:crypto";
import { run, seal, unseal } from "./pilot.mjs";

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
    if(user.id!==env("ZELAR_OWNER_ID"))return reply(403,{});
    const input=await req.json();
    const table=()=>client.from("zelar_fp2_link");
    const {data:row,error:readError}=await table().select("sealed,revision")
      .eq("owner_id",user.id).maybeSingle();
    if(readError)throw Error("storage");
    const key=env("ZELAR_KEY_B64");
    const context=user.id+":"+env("AQARA_APP_ID");
    const state=row?await unseal(row.sealed,key,context):{};
    let revision=row?.revision;
    const save=async ()=>{
      const sealed=await seal(state,key,context);
      const next=crypto.randomUUID();
      const query=revision?table().update({sealed,revision:next}).eq("owner_id",user.id)
        .eq("revision",revision):table().insert({owner_id:user.id,sealed,revision:next});
      const saved=await query.select("revision").single();
      if(saved.error)throw Error("storage");
      revision=next;
    };
    return reply(200,await run(input,state,aqara,save,user.email_confirmed_at?user.email:undefined));
  } catch(e) {
    const kind=e instanceof Error?e.message:"";
    if(kind==="input")return reply(400,{error:"Verifique a conta, o código ou o sensor."});
    if(kind==="provider")return reply(502,{error:"Pedido recusado pela Aqara."});
    return reply(503,{error:"Serviço indisponível. Verifique a configuração."});
  }
});
