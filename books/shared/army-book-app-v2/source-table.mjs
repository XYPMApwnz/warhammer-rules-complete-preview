/** Render explicitly bound source geometry; facts and source addresses stay intact. */
const pointer = parts => '/' + parts.map(part => String(part).replaceAll('~','~0').replaceAll('/','~1')).join('/');
const ownerId = card => card.identity?.canonicalId || card.id;

/** Exact captured table spans may be hidden only when their bound structured
 * replacement exists. No weapon name, numeric prose or faction is parsed here. */
export function bindInlineSourceTables(card, occurrences, cards, {fieldForPath,weaponForId=id=>id,tableForIndex=index=>`${card.id}::/tables/${index}/rows`}={}) {
  if(!Array.isArray(occurrences)||!occurrences.length)throw new TypeError(`Missing inline table occurrences: ${card.id}`);
  const bindings=[],weapons=new Set();
  for(const occurrence of occurrences){
    if(!Array.isArray(occurrence.field)||!occurrence.field.length||typeof occurrence.text!=='string'||!occurrence.text.trim())
      throw new TypeError(`Invalid source table occurrence: ${card.id}`);
    const sourcePath=pointer(occurrence.field);
    const field=fieldForPath?fieldForPath(sourcePath):card.fields.find(field=>field.source?.path===sourcePath);
    if(!field||typeof field.value!=='string')throw new TypeError(`Missing table source field: ${card.id}${sourcePath}`);
    const start=field.value.indexOf(occurrence.text);
    if(start<0||field.value.indexOf(occurrence.text,start+1)!==-1)throw new TypeError(`Table source span is missing or ambiguous: ${card.id}${sourcePath}`);
    const weaponIds=(occurrence.weaponIds||[]).map(weaponForId),tableIds=(occurrence.tableIndexes||[]).map(tableForIndex);
    if(!weaponIds.length&&!tableIds.length)throw new TypeError(`Missing structured table replacement: ${card.id}${sourcePath}`);
    if(new Set(weaponIds).size!==weaponIds.length||new Set(tableIds).size!==tableIds.length)
      throw new TypeError(`Duplicate structured table replacement: ${card.id}${sourcePath}`);
    for(const id of weaponIds){
      const weapon=cards.get(id);
      if(weapon?.kind!=='WEAPON_PROFILE'||(weapon.parentId??weapon.sourceParentId)!==ownerId(card))
        throw new TypeError(`Foreign or missing inline weapon profile: ${card.id}/${id}`);
      weapons.add(id);
    }
    for(const id of tableIds)if(!card.fields.some(field=>field.presentation==='table-cell'&&field.table?.id===id))
      throw new TypeError(`Missing inline source table cells: ${card.id}/${id}`);
    bindings.push({fieldId:field.id,sourcePath,start,end:start+occurrence.text.length,text:occurrence.text,weaponIds,tableIds});
  }
  card.inlineTables=bindings;
  if(weapons.size)card.inlineWeaponIds=[...weapons];
  for(const field of card.fields)if(bindings.some(binding=>binding.fieldId===field.id))field.displayValue=inlineTableField(card,field,cards).displayValue;
  return card;
}

export function inlineTableField(card,field,cards){
  const bindings=(card.inlineTables||[]).filter(binding=>binding.fieldId===field.id);
  if(!bindings.length)return field;
  let previous=-1;
  for(const binding of [...bindings].sort((a,b)=>a.start-b.start)){
    if(!Number.isInteger(binding.start)||binding.start<previous||binding.end!==binding.start+binding.text.length||
      typeof field.value!=='string'||field.value.slice(binding.start,binding.end)!==binding.text)
      throw new TypeError(`Invalid bound table text span: ${card.id}/${field.id}`);
    previous=binding.end;
    for(const id of binding.weaponIds){const weapon=cards.get(id);if(weapon?.kind!=='WEAPON_PROFILE'||
      (weapon.parentId??weapon.sourceParentId)!==ownerId(card))throw new TypeError(`Invalid bound weapon owner: ${card.id}/${id}`);}
    for(const id of binding.tableIds)if(!card.fields.some(field=>field.presentation==='table-cell'&&field.table?.id===id))
      throw new TypeError(`Missing bound table cells: ${card.id}/${id}`);
  }
  let displayValue=field.value;
  for(const binding of [...bindings].sort((a,b)=>b.start-a.start))displayValue=displayValue.slice(0,binding.start)+displayValue.slice(binding.end);
  return {...field,displayValue:displayValue.trim()};
}

/** The same six source-backed columns are used by datasheets and references. */
export const weaponFieldLabels=mode=>({range:'Range',attacks:'A',skill:mode==='melee'?'WS':'BS',strength:'S',ap:'AP',damage:'D'});

export function weaponProfileLayout(card){
  const pathOf=field=>field.presentationPath??field.source?.path;
  const at=key=>{const fields=card.fields.filter(field=>pathOf(field)==='/'+key);if(fields.length!==1)
    throw new TypeError(`Missing or ambiguous typed weapon field: ${card.id}/${key}`);return fields[0];};
  const modes=card.fields.filter(field=>pathOf(field)==='/mode');
  if(modes.length>1)throw new TypeError(`Ambiguous typed weapon mode: ${card.id}`);
  const mode=modes[0]?.value??card.weaponMode;
  if(!['ranged','melee'].includes(mode))throw new TypeError(`Invalid typed weapon mode: ${card.id}`);
  return {mode,name:at('name'),columns:Object.entries(weaponFieldLabels(mode)).map(([key,label])=>({key,label,field:at(key)}))};
}

export function renderWeaponProfileTable({el,card,layout=weaponProfileLayout(card),factValue,decorateCell}){
  const {columns}=layout,table=el('table','popup-weapon-table'),head=el('tr'),row=el('tr');
  table.dataset.weaponProfileId=card.id;
  for(const {key,label,field} of columns){const th=el('th','',label);th.scope='col';head.append(th);
    const td=el('td');td.dataset.label=label;td.append(factValue('span',field));decorateCell?.(td,field,key);row.append(td);}
  const thead=el('thead'),tbody=el('tbody');thead.append(head);tbody.append(row);table.append(thead,tbody);return table;
}

export function renderReferenceWeapon({el,card,factValue,headingId}){
  const layout=weaponProfileLayout(card),{mode,name}=layout,article=el('article','popup-weapon-profile');article.dataset.cardId=card.id;
  article.append(el('p','reference-context',mode==='melee'?'Melee weapon':'Ranged weapon'));
  const heading=el('h3');if(headingId)heading.id=headingId;heading.append(factValue('span',name));article.append(heading);
  const abilities=card.fields.filter(field=>/^\/abilities\/\d+$/.test(field.presentationPath??field.source?.path??''));
  if(abilities.length){const tags=el('div','weapon-tags');for(const field of abilities){const tag=el('span','tag weapon-tag');tag.append(factValue('span',field));tags.append(tag);}article.append(tags);}
  article.append(renderWeaponProfileTable({el,card,layout,factValue}));return article;
}

export const hasSourceTableLayout = fields => fields.some(field =>
  field.table?.rowSpan !== undefined || field.table?.columnSpan !== undefined || field.table?.header !== undefined);

export function renderSourceTable({el, fields, factValue, metadata, className = ''}) {
  const wrap = el('div', `${className} source-table-scroll`.trim());
  const table = el('table', 'source-fact-table');
  table.dataset.tableId = fields[0].table.id;
  if (metadata?.columns?.length) {
    const head = el('thead'), row = el('tr');
    for (const label of metadata.columns) {
      const cell = el('th', '', label);cell.scope = 'col';row.append(cell);
    }
    head.append(row);table.append(head);
  }
  const rows = new Map();
  for (const field of fields) {
    const row = field.table.row;
    if (!rows.has(row)) rows.set(row, []);
    rows.get(row).push(field);
  }
  const body = el('tbody');
  for (const [rowId, rowFields] of [...rows].sort(([a], [b]) => a - b)) {
    const row = el('tr');row.dataset.rowId = String(rowId);
    for (const field of [...rowFields].sort((a, b) => a.table.column - b.table.column)) {
      const cell = el(field.table.header ? 'th' : 'td');
      for (const [key, property] of [['rowSpan', 'rowSpan'], ['columnSpan', 'colSpan']]) {
        const span = field.table[key];
        if (span === undefined) continue;
        if (!Number.isInteger(span) || span < 1) throw new TypeError('Invalid bound source table span');
        cell[property] = span;
      }
      if (field.table.header) cell.scope = (field.table.columnSpan || 1) > 1 ? 'colgroup' : 'col';
      cell.append(factValue('span', field));
      if (field.visual) {
        const image = el('img');Object.assign(image, field.visual);image.src = field.visual.url;cell.append(image);
      }
      row.append(cell);
    }
    body.append(row);
  }
  table.append(body);wrap.append(table);return wrap;
}
