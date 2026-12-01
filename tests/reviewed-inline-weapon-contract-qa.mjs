import assert from 'node:assert/strict';
import fs from 'node:fs';
import {reviewedInlineWeaponExpectation} from './helpers/reviewed-inline-weapon-contract.mjs';
const review=JSON.parse(fs.readFileSync(new URL('../v2/fixtures/reviewed-inline-weapon-contract.json',import.meta.url)));
const old=[{entityId:review.ruleId,contract:review.beforeContract}],now=[{entityId:review.ruleId,contract:review.afterContract}];
assert.deepEqual(reviewedInlineWeaponExpectation(now,old),now);
let mutations=0;
for(const mutate of [
 value=>value[0].contract.clauses.find(c=>c.id==='inline-weapon-contribution').rosterEffects.pop(),
 value=>value[0].contract.clauses.find(c=>c.id==='inline-weapon-contribution').recipients[0].from='SOURCE_UNIT',
 value=>value[0].contract.assignment.identity='EXACT_PHYSICAL_INSTANCE_UNIT',
 value=>value[0].contract.roles[0].selector.arguments.keyword='INFANTRY',
 value=>value[0].contract.sourceFields.pop(),
 value=>value.pop()
]){const bad=structuredClone(now);mutate(bad);assert.throws(()=>reviewedInlineWeaponExpectation(bad,old));mutations++;}
const bad=structuredClone(old);bad[0].contract.clauses.pop();assert.throws(()=>reviewedInlineWeaponExpectation(now,bad));mutations++;
const peer={entityId:'exact-unrelated-rule',contract:{effect:'unchanged'}};
assert.deepEqual(reviewedInlineWeaponExpectation([...now,peer],[...old,peer]),[...now,peer]);
console.log(JSON.stringify({status:'PASS',mutations,unrelatedRowUnchanged:true}));
