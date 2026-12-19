import {run,seal,unseal} from "./functions/zelar-aqara/pilot.mjs";
import assert from "node:assert/strict";
import test from "node:test";
const save=async()=>{};
test("isolamento do segredo por conta",async()=>{
 const key=btoa("a".repeat(32)),raw=await seal({token:"dummy"},key,"a");
 assert.deepEqual(await unseal(raw,key,"a"),{token:"dummy"});
 await assert.rejects(unseal(raw,key,"b"));
});
test("autorização, filtro, renovação e leitura",async()=>{
 const s={},api=async intent=>({
  "config.auth.getToken":{accessToken:"one",refreshToken:"r",expiresIn:3600},
  "config.auth.refreshToken":{accessToken:"two",refreshToken:"s",expiresIn:3600},
  "query.device.info":{data:[{model:"lumi.motion.agl001",did:"fp"},{model:"other",did:"x"}]},
  "query.resource.value":[{subjectId:"fp",resourceId:"4.31.85",value:2,timeStamp:100}]
 })[intent];
 const call=input=>run(input,s,api,save);
 await call({action:"send",email:"test@example.org"});
 await assert.rejects(call({action:"send",email:"test@example.org"}));
 assert.deepEqual(await call({action:"verify",code:"example"}),{linked:true});
 assert.equal((await call({action:"find"})).sensors.length,1);
 await assert.rejects(call({action:"bind",device:"x",room:"Sala"}));
 await call({action:"bind",device:"fp",room:"Sala"});
 s.expires=0;
 assert.equal((await call({action:"read"})).readings[0].value,"2");
 assert.equal(s.token,"two");
});
test("recusa código expirado e leitura anónima",async()=>{
 for(const action of ["read","verify"])await assert.rejects(run({action},{},null,save),/input/);
});
