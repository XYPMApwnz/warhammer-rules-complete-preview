/** Native source-bound weapon contribution and exact physical bearer lifecycle.
 * Run after independently reviewed factual/source-review migrations and rebuild.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {prepareSourceProducer} from '../../shared/source-refs-v2/producer-io.mjs';
import {buildSpaceMarinesRuntimeContracts} from './rule-contract-build.mjs';
import {createSpaceMarinesRosterRuntime} from './roster-runtime.mjs';
import {buildGameplayPresentation} from './gameplay-presentation-build.mjs';
import {projectInstanceCards} from '../../shared/army-book-app-v2/personal.mjs';

const ENHANCEMENT='enhancement-sm-90b7ccf121e34215',WEAPON='weapon-sm-a6208152793e4b34';
const UNIT='unit-sm-99eb03d4f2d448e2',BODY='unit-sm-717dd0d07e764a70';
export function runInlineWeaponRosterQA({
  built=buildSpaceMarinesRuntimeContracts(),
  createRuntime=createSpaceMarinesRosterRuntime,
  runtimeBook=built.book,
  buildPresentation=buildGameplayPresentation,
  test=JSON.parse(fs.readFileSync(new URL('./static-gameplay-review.json',import.meta.url),'utf8')).inlineWeaponCases[0]
}={}){
  const index=new Map(built.book.entities.map(row=>[row.id,row]));
  const owner=index.get(ENHANCEMENT),weapon=index.get(WEAPON);
  assert.equal(test.ruleId,ENHANCEMENT);assert.equal(test.weaponProfileId,WEAPON);
  assert.equal(test.clauseId,'inline-weapon-contribution');assert.equal(test.ownerId,owner.parentId);
  assert.deepEqual(test.completeClauseIds,[ENHANCEMENT+'#text:48-168']);
  assert.equal(test.sourceProof.canonicalId,WEAPON);assert.equal(test.sourceProof.sourceEntityId,weapon.sourceEntityId);
  const source=prepareSourceProducer(built.book).entities.find(row=>row.id===WEAPON).provenance;
  assert.equal(test.sourceProof.document,source.document);assert.equal(test.sourceProof.pointer,source.pointer);
  for(const key of ['mode','name','range','attacks','skill','strength','ap','damage','abilities'])assert.deepEqual(weapon.data[key],test.expected[key]);
  assert.equal(weapon.kind,'WEAPON_PROFILE');assert.equal(weapon.parentId,owner.id);
  assert.deepEqual(owner.data.weaponIds,[WEAPON]);
  assert.deepEqual(['range','attacks','skill','strength','ap','damage'].map(key=>weapon.data[key]),['Melee','6','2+','7','-3','3']);
  const clause=owner.ruleContract.clauses.find(row=>row.id==='inline-weapon-contribution');
  const effect=clause.rosterEffects;
  assert.equal(effect.length,1);assert.equal(effect[0].operation,'CONTRIBUTE_WEAPON_PROFILE');
  assert.equal(effect[0].weaponProfileId,WEAPON);assert.equal(effect[0].lifetime,'WHILE_ASSIGNED');
  assert.deepEqual(clause.recipients,[{id:effect[0].recipientId,who:'MODEL',from:'SOURCE_MODEL',side:'FRIENDLY',how:'ROSTER'}]);
  assert.equal(owner.ruleContract.assignment.identity,'EXACT_PHYSICAL_INSTANCE_MODEL_PROFILE');
  const unit=(instanceId,id,assigned=false,second=false)=>{
    const source=index.get(id),rows=source.data.profileIds.map((canonicalProfileId,n)=>({rowId:`row-${n}`,canonicalProfileId,quantity:1,selections:[]}));
    if(second)rows.push({...structuredClone(rows[0]),rowId:'sibling'});
    return {instanceId,canonicalUnitId:id,startingStrength:rows.length,modelRows:rows,selections:[],
      enhancementIds:assigned?[ENHANCEMENT]:[],enhancementAssignments:assigned?[{enhancementId:ENHANCEMENT,modelScopeId:`${instanceId}/row-0/PROFILE/row-0`}]:[],warlord:null};
  };
  const state={schema:'roster-v2/roster',bookId:built.book.bookId,rosterId:'native-inline-weapon-proof',
    detachmentIds:[owner.parentId],detachments:[{instanceId:'det',canonicalDetachmentId:owner.parentId}],
    units:[unit('bearer',UNIT,true,true),unit('peer',UNIT),unit('body',BODY)],
    attachments:[{leaderInstanceId:'bearer',bodyguardInstanceId:'body',role:'LEADER'}],warlordInstanceId:null};
  const service=createRuntime({...built,book:runtimeBook}),cards=new Map(buildPresentation(built).cards.map(row=>[row.id,row]));
  const contributed=()=>service.projection.units.flatMap(unit=>[
    ...unit.weapons.map(w=>({unit:unit.instanceId,model:null,weapon:w})),
    ...unit.profiles.flatMap(model=>model.weapons.map(w=>({unit:unit.instanceId,model:model.scopeId,weapon:w})))
  ]).filter(row=>row.weapon.canonicalProfileId===WEAPON);
  const verify=()=>{
    const rows=contributed();assert.equal(rows.length,1,'Contribution must reach exactly one physical bearer');
    assert.equal(rows[0].unit,'bearer');assert.equal(rows[0].model,'bearer/row-0/PROFILE/row-0');
    assert.deepEqual(['range','attacks','skill','strength','ap','damage'].map(key=>rows[0].weapon.data[key]),['Melee','6','2+','7','-3','3']);
    const projected=projectInstanceCards(cards,service.state.units[0],service.effective('bearer')).get(WEAPON);
    assert.equal(projected.length,1,'Effective and Personal projection must retain the contributed profile');
    assert.equal(projected[0].scopeId,rows[0].model);
  };
  service.load(state);verify();
  const snapshot=service.snapshot(),before=service.projection;
  service.recompute();assert.deepEqual(service.projection,before);verify();
  service.load(JSON.parse(JSON.stringify(snapshot)));assert.deepEqual(service.projection,before);verify();
  service.detach('bearer');verify();service.reattach('bearer','body');verify();
  const removed=service.snapshot();removed.units[0].enhancementIds=[];removed.units[0].enhancementAssignments=[];
  service.load(removed);assert.equal(contributed().length,0);service.load(snapshot);verify();
  const wrong=structuredClone(snapshot);wrong.units[0].enhancementAssignments[0].modelScopeId='peer/row-0/PROFILE/row-0';
  assert.throws(()=>createRuntime({...built,book:runtimeBook}).load(wrong),'A peer instance cannot be selected as the bearer');
  const broken={...built,book:structuredClone(runtimeBook)};
  broken.book.entities.find(row=>row.id===ENHANCEMENT).ruleContract.clauses=owner.ruleContract.clauses.filter(row=>row.id!=='inline-weapon-contribution');
  const missing=createRuntime(broken);missing.load(snapshot);
  assert.ok(missing.projection.units.every(unit=>[...unit.weapons,...unit.profiles.flatMap(model=>model.weapons)].every(w=>w.canonicalProfileId!==WEAPON)));
  assert.ok(built.book.entities.filter(row=>row.kind==='DATASHEET').every(row=>!row.data.weaponIds.includes(WEAPON)),'Enhancement weapon must not become a default datasheet weapon');
  return {status:'PASS',book:built.book.bookId,canonicalWeaponId:WEAPON,physicalBearers:1,peerSiblingBodyguardIsolation:'PASS',
    assignmentRemoval:'PASS',attachmentLifecycle:'PASS',snapshotRecompute:'PASS',missingLoweringMutation:'PASS',constructedFixture:true};
}
if(process.argv[1]&&fileURLToPath(import.meta.url)===fs.realpathSync(process.argv[1])){
  console.log(JSON.stringify(runInlineWeaponRosterQA()));
  if(process.argv.includes('--all-chapters')){
    const {buildBloodAngelsContracts}=await import('../../blood-angels/v2/rule-contract-build.mjs');
    const {buildBloodAngelsRosterBook}=await import('../../blood-angels/v2/roster-build.mjs');
    const {createBloodAngelsRosterRuntime}=await import('../../blood-angels/v2/roster-runtime.mjs');
    const {buildGameplayPresentation:buildBloodAngelsPresentation}=await import('../../blood-angels/v2/gameplay-presentation-build.mjs');
    const bloodAngels=buildBloodAngelsContracts();
    console.log(JSON.stringify(runInlineWeaponRosterQA({built:bloodAngels,createRuntime:createBloodAngelsRosterRuntime,
      runtimeBook:buildBloodAngelsRosterBook({built:bloodAngels}),
      buildPresentation:buildBloodAngelsPresentation})));
    const {buildDarkAngelsContracts}=await import('../../dark-angels/v2/rule-contract-build.mjs');
    const {buildDarkAngelsImportBook}=await import('../../dark-angels/v2/roster-import-build.mjs');
    const {createDarkAngelsRosterRuntime}=await import('../../dark-angels/v2/roster-runtime.mjs');
    const {buildGameplayPresentation:buildDarkAngelsPresentation}=await import('../../dark-angels/v2/gameplay-presentation-build.mjs');
    const darkAngels=buildDarkAngelsContracts();
    console.log(JSON.stringify(runInlineWeaponRosterQA({built:darkAngels,createRuntime:createDarkAngelsRosterRuntime,
      runtimeBook:buildDarkAngelsImportBook({built:darkAngels}),
      buildPresentation:buildDarkAngelsPresentation})));
  }
}
