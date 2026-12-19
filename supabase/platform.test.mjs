import test from 'node:test'
import assert from 'node:assert/strict'
import {normalizeEmail,priceZ,slotZ,settingsZ,summaryZ,seal,unseal} from './functions/platform/core.mjs'
test('empresa só conta instalações ativas próprias, independentemente dos sensores',()=>{
 const sites=[{company_id:1,active:true},{company_id:2,active:true},{company_id:1,active:false}]
 const c={id:1,price:995}
 assert.equal(summaryZ(c,sites).amount,995)
 sites[2].active=true
 assert.equal(summaryZ(c,sites).amount,1990)
 sites[0].active=false
 assert.equal(summaryZ(c,sites).active,1)
 assert.equal(summaryZ({...c,price:null},sites).amount,null)
})
test('unidade monetária em cêntimos',()=>{
 for(const bad of [-1,0.5,'100',undefined])assert.throws(()=>priceZ(bad))
 assert.equal(priceZ(0),0)
})
test('quatro posições por instalação e reutilização',()=>{
 const devices=[]
 for(let i=1;i<=4;i++)devices.push({slot:slotZ(devices)})
 assert.throws(()=>slotZ(devices));devices.splice(1,1);assert.equal(slotZ(devices),2)
})
test('modos de montagem',()=>{
 assert.throws(()=>settingsZ('5','wall'))
 assert.throws(()=>settingsZ('1','ceiling'))
 assert.equal(settingsZ('5','ceiling').length,1)
 assert.equal(settingsZ('3','right')[1].value,'3')
})
test('segredos vinculados à empresa e cliente',async()=>{
 const k=btoa('a'.repeat(32)),raw=await seal({test:1},k,'org1:user1')
 assert.deepEqual(await unseal(raw,k,'org1:user1'),{test:1})
 for(const ctx of ['org1:user2','org2:user1'])await assert.rejects(unseal(raw,k,ctx))
})
test('identificador da conta',()=>{
 assert.equal(normalizeEmail(' Ab@Example.org '),'ab@example.org')
 assert.throws(()=>normalizeEmail('invalid'))
})
