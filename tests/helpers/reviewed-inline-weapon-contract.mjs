/** Exact reviewed change from text to one physical enhancement weapon. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
const review=JSON.parse(fs.readFileSync(new URL('../../v2/fixtures/reviewed-inline-weapon-contract.json',import.meta.url),'utf8'));
export function reviewedInlineWeaponExpectation(actual,expected){
  const old=expected.filter(row=>row.entityId===review.ruleId);
  if(!old.length)return expected;
  assert.equal(old.length,1,'One historical enhancement contract');
  const current=actual.filter(row=>row.entityId===review.ruleId);
  assert.equal(current.length,1,'One current enhancement contract');
  assert.deepEqual(old[0].contract,review.beforeContract,'Historical Sword contract changed outside its reviewed transition');
  assert.deepEqual(current[0].contract,review.afterContract,'Current Sword contract differs from its reviewed source and physical scope');
  return expected.map(row=>row.entityId===review.ruleId?{...row,contract:structuredClone(review.afterContract)}:row);
}
