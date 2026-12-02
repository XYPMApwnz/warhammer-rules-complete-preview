/** Exact structure controls: equivalent prose is not a rendered weapon table. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {bindInlineSourceTables,inlineTableField,weaponProfileLayout,renderReferenceWeapon} from './source-table.mjs';
import {parseProducerJSON} from '../source-refs-v2/producer-io.mjs';
import {adaptGlobalGlossary} from './global-glossary.mjs';
class Element{
 constructor(tag,className='',text=''){this.tagName=tag.toUpperCase();this.className=className;this.children=[];this.dataset={};this.value=text;}
 append(...nodes){this.children.push(...nodes);}
 get textContent(){return this.value+this.children.map(child=>child.textContent||'').join('');}
}
const el=(...args)=>new Element(...args),nodes=(root,tag)=>[...(root.tagName===tag?[root]:[]),...root.children.flatMap(child=>nodes(child,tag))];
const field=(owner,path,value)=>({id:owner+'::/'+path,source:{entityId:owner,path:'/'+path},type:'text',value});
const weapon=(id,parentId,mode='melee')=>({id,parentId,kind:'WEAPON_PROFILE',title:'Source weapon',fields:Object.entries({name:'Source weapon',mode,range:mode==='melee'?'Melee':'18"',attacks:'6',skill:'2+',strength:'7',ap:'-3',damage:'3',abilities:[]}).filter(([key])=>key!=='abilities').map(([key,value])=>field(id,key,value))});
const fragment='RANGE A WS S AP D Source weapon Melee 6 2+ 7 -3 3';
const owner={id:'source-owner',kind:'ENHANCEMENT',fields:[field('source-owner','text','Restriction. '+fragment+' Final clause.')],children:['source-weapon']};
const cards=new Map([[owner.id,owner],['source-weapon',weapon('source-weapon',owner.id)]]);
const before=owner.fields[0].value,occurrences=[{field:['text'],text:fragment,weaponIds:['source-weapon']}];
bindInlineSourceTables(owner,occurrences,cards);
assert.equal(owner.fields[0].value,before);assert.equal(owner.fields[0].displayValue,'Restriction.  Final clause.');
assert.deepEqual(owner.inlineWeaponIds,['source-weapon']);assert.equal(inlineTableField(owner,owner.fields[0],cards).displayValue,owner.fields[0].displayValue);
const factValue=(tag,f)=>{const node=el(tag,'',String(f.displayValue??f.value));node.dataset.factId=f.id;node.dataset.factValue=JSON.stringify(f.value);return node;};
const checkTable=(root,expected)=>{assert.equal(nodes(root,'TABLE').length,1);assert.deepEqual(nodes(root,'TH').map(n=>n.textContent),expected.mode==='melee'?['Range','A','WS','S','AP','D']:['Range','A','BS','S','AP','D']);assert.deepEqual(nodes(root,'TD').map(n=>n.textContent),expected.values);assert.equal(nodes(root,'H3').filter(n=>n.textContent==='Source weapon').length,1);};
for(const mode of ['melee','ranged']){const card=weapon('weapon-'+mode,owner.id,mode),view=renderReferenceWeapon({el,card,factValue});const expected={mode,values:[mode==='melee'?'Melee':'18"','6','2+','7','-3','3']};checkTable(view,expected);assert.equal(weaponProfileLayout(card).columns.length,6);
 const prose=el('article','',view.textContent);assert.throws(()=>checkTable(prose,expected),assert.AssertionError,'Equivalent prose must fail the table guard');
 const bad=structuredClone(card);bad.fields=bad.fields.filter(f=>f.source.path!=='/damage');assert.throws(()=>renderReferenceWeapon({el,card:bad,factValue}),/Missing or ambiguous typed weapon field/);
}
for(const mutate of [
 map=>map.delete('source-weapon'),
 map=>{map.get('source-weapon').parentId='foreign-owner';},
 map=>{map.get('source-owner').fields[0].value+=' '+fragment;},
 map=>{map.get('source-owner').fields[0].value='No accepted table here';}
]){const map=new Map([...cards].map(([id,card])=>[id,structuredClone(card)]));mutate(map);assert.throws(()=>bindInlineSourceTables(map.get(owner.id),occurrences,map),/inline weapon|span|owner/);}
const altered=structuredClone(owner);altered.fields[0].value=before.replace('7 -3','8 -3');assert.throws(()=>inlineTableField(altered,altered.fields[0],cards),/Invalid bound table text span/);
const missingReplacement=structuredClone(owner);assert.throws(()=>bindInlineSourceTables(missingReplacement,[{field:['text'],text:fragment}],cards),/Missing structured table replacement/);
console.log('Weapon table contract unit controls: PASS (exact columns/values, one name, equivalent-prose/missing-cell/foreign-owner/stale-span controls).');
if(!process.argv.includes('--unit-only')){
 const books=['space-marines','blood-angels','dark-angels','adeptus-mechanicus','chaos-space-marines','death-guard','tau-empire','tyranids','emperors-children'];
 let profiles=0,bindings=0;
 for(const book of books){const payload=parseProducerJSON(fs.readFileSync(new URL(`../../${book}/v2/generated/app-presentation.json`,import.meta.url),'utf8'));const map=new Map(payload.cards.map(card=>[card.id,card]));
  for(const card of payload.cards){if(card.kind==='WEAPON_PROFILE'){weaponProfileLayout(card);profiles++;}
   for(const f of card.fields){if(card.inlineTables?.some(binding=>binding.fieldId===f.id)){inlineTableField(card,f,map);bindings++;}
    if(typeof f.value==='string'&&['ENHANCEMENT','EQUIPMENT_RULE','SOURCE_UPDATE_REFERENCE'].includes(card.kind)&&/RANGE\s+A\s+(?:WS|BS)\s+S\s+AP\s+D/i.test(f.value))assert.doesNotMatch(f.displayValue??f.value,/RANGE\s+A\s+(?:WS|BS)\s+S\s+AP\s+D/i,`Flattened weapon table in ${book}/${card.id}/${f.id}`);
   }
  }
 }
 const corpus=JSON.parse(fs.readFileSync(new URL('../../../glossary/v2/generated/index.en.json',import.meta.url),'utf8'));
 const projection=adaptGlobalGlossary(corpus);for(const card of projection.cards.filter(card=>card.kind==='WEAPON_PROFILE'))weaponProfileLayout(card);
 assert.ok(profiles>1000&&bindings>=10,'Incomplete nine-book/source-table denominator');
 console.log(JSON.stringify({status:'PASS',books:books.length,profiles,bindings,globalWeaponProfiles:projection.cards.filter(card=>card.kind==='WEAPON_PROFILE').length}));
}
