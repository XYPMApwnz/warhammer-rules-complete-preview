import assert from 'node:assert/strict';
import fs from 'node:fs';
import crypto from 'node:crypto';
import {parseProducerJSON} from '../../shared/source-refs-v2/producer-io.mjs';
import {projectOfficialTableLayout} from './official-table-presentation.mjs';

const read = name => parseProducerJSON(fs.readFileSync(new URL(name, import.meta.url), 'utf8'));
const payload = read('./generated/app-presentation.json'), effective = read('./generated/effective.json');
const bindings = read('./official-updates.json').evidence.sourceBindings.updates.filter(item => item.sourceTables);
let tableCount = 0;
for (const binding of bindings) {
  const entity = effective.entities.find(item => item.kind === 'OFFICIAL_UPDATE' && item.provenance.some(source => source.sourceEntityId === binding.sourceEntityId));
  assert.ok(entity?.data.tables?.length, 'Missing source correction tables');
  assert.equal(crypto.createHash('sha256').update(entity.data.instruction).digest('hex'), binding.textSha256, 'Complete instruction changed');
  const card = payload.cards.find(item => item.id === entity.id);
  const instruction = card.fields.find(field => field.source.path === '/instruction');
  assert.equal(instruction.value, entity.data.instruction);
  assert.equal(instruction.presentationPath, '/text');
  let expectedText = instruction.value;
  for (const occurrence of entity.data.inlineTableOccurrences) expectedText = expectedText.replace(occurrence.text, '');
  assert.equal(instruction.displayValue?.trim(), expectedText.trim(), 'Flattened source table echo remains');
  projectOfficialTableLayout(card, entity, binding);
  for (const [index, table] of entity.data.tables.entries()) {
    const cells = card.fields.filter(field => field.table?.id === `${entity.id}::/tables/${index}/rows`);
    assert.equal(cells.length, table.rows.flat().length);
    assert.equal(cells.filter(field => field.table.header).length, 6);
    assert.equal(cells.find(field => field.table.row === 0).table.columnSpan, 6);
    assert.equal(cells.find(field => field.table.row === 2 && field.table.column === 0).value, 'Melee');
    tableCount++;
  }
  const proseOnly = structuredClone(card);
  proseOnly.fields = proseOnly.fields.filter(field => field.presentation !== 'table-cell');
  assert.throws(() => projectOfficialTableLayout(proseOnly, entity, binding), /Missing official correction table cell/);
  const unspanned = structuredClone(entity);
  unspanned.data.tables[0].cells[0].columnSpan = 1;
  assert.throws(() => projectOfficialTableLayout(card, unspanned, binding), /Official correction table geometry drift/);
  assert.ok(!card.fields.some(field => /^\/tables\/\d+\/cells\//.test(field.source.path)), 'Table geometry leaked into player fields');
  assert.ok(!card.fields.some(field => /^\/(inlineTableOccurrences|sourceTables)\//.test(field.source.path)), 'Source grammar leaked into player fields');
}
assert.equal(tableCount, 3);
console.log(JSON.stringify({status: 'PASS', correctionOwners: bindings.length, tables: tableCount, proseOnlyMutations: bindings.length}));
