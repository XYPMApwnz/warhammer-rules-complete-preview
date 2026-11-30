"""Focused, offline source proof for canonical Enhancement weapon tables.

Expected columns are read independently from the accepted DOM. No generated
output, gameplay review fingerprint or source bytes are refreshed by this QA.
"""
from __future__ import annotations
import copy
import importlib.util
import json
from pathlib import Path
import sys
from lxml import html

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('inline_weapon_producer',HERE/'build.py')
producer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(producer)

OWNER='enhancement-sm-90b7ccf121e34215'
WEAPON='weapon-sm-a6208152793e4b34'
SID='sm-source-a88dceba04ec4d1f'
identities=producer.read(HERE/'identity-bindings.json')['bindings']
bindings=producer.read(HERE/'source-bindings.json')['recordAddresses']
owner=next(row for row in identities if row['id']==OWNER)
address=next(row for row in bindings if row['sourceEntityId']==owner['sourceEntityId'])
tree=html.parse(str(producer.ROOT/address['document']))
source=tree.xpath(address['pointer'])[0]
table,=source.xpath('.//table[@class="wTable"]')
raw_rows=table.xpath('./tbody/tr')
assert [len(row.xpath('./td')) for row in raw_rows]==[7,1,7]
assert [cell.text_content().strip() for cell in raw_rows[0]]==['MELEE WEAPONS','RANGE','A','WS','S','AP','D']
name=raw_rows[2].xpath('./td[1]//b')[0].text_content()
assert name==raw_rows[1].xpath('./td//b')[0].text_content()=='Imperium’s Sword'
values=[cell.text_content().strip() for cell in raw_rows[2].xpath('./td[position()>1]')]
assert values==['Melee','6','2+','7','-3','3']
entities,_=producer.collect()
canonical={row['id']:row for row in entities}
enhancement=canonical[OWNER]
weapons=[row for row in entities if row.get('parentId')==OWNER and row['kind']=='WEAPON_PROFILE']
assert len(weapons)==1
weapon,=weapons
assert weapon['id']==WEAPON and weapon['sourceEntityId']==SID
assert weapon['provenance']['pointer']==raw_rows[2].getroottree().getpath(raw_rows[2])
assert weapon['provenance']['document']==address['document']
assert weapon['provenance']['sha256']==producer.sha((producer.ROOT/address['document']).read_bytes())
assert weapon['data']['name']==name and weapon['data']['abilities']==[]
assert [weapon['data'][key] for key in ['range','attacks','skill','strength','ap','damage']]==values
assert enhancement['data']['weaponIds']==[WEAPON]
# This separately authored literal guards every original line, including both
# responsive source labels; only presentation may suppress the captured echo.
original="- Imperium's Sword\nADEPTUS ASTARTES model only. This model has the following weapon:\nMELEE WEAPONS\nRANGE\nA\nWS\nS\nAP\nD\nImperium’s Sword\nImperium’s Sword\nMelee\n6\n2+\n7\n-3\n3"
for field in ['text','eligibilityText']:
    assert enhancement['data'][field]==original
occurrences=enhancement['data']['inlineTableOccurrences']
assert [row['field'] for row in occurrences]==[['text'],['eligibilityText']]
for row in occurrences:
    assert row['weaponIds']==[WEAPON]
    assert row['text']==original.split('weapon:\n',1)[1]
    assert enhancement['data'][row['field'][0]].count(row['text'])==1
    assert enhancement['data'][row['field'][0]].replace(row['text'],'')==original.split('MELEE WEAPONS',1)[0]

controls=[]
def rejects(label,mutate):
    damaged=copy.deepcopy(source)
    mutate(damaged)
    try:
        producer.inline_weapon_tables(damaged)
    except ValueError:
        controls.append(label)
    else:
        raise AssertionError('Uncaught source-shape mutation: '+label)

rejects('missing characteristic',lambda n:n.xpath('.//tr[@class="dsWeaponRow"]/td[last()]')[0].drop_tree())
rejects('changed responsive alias',lambda n:setattr(n.xpath('.//tr[@class="wTable2_long"]//b')[0],'text','Other weapon'))
rejects('incorrect skill header',lambda n:setattr(n.xpath('.//table[@class="wTable"]/tbody[1]/tr/td[4]/div')[0],'text','BS'))
rejects('unknown row shape',lambda n:n.xpath('.//tr[@class="dsWeaponRow"]')[0].set('class','unknown'))
# A synthetic label proves the extractor follows source shape, never a title.
renamed=copy.deepcopy(source)
for label in renamed.xpath('.//b[@class="dsWeaponName"]'):
    label.text='Independent source weapon'
parsed=producer.inline_weapon_tables(renamed)
assert parsed[0][1][0][1]['name']=='Independent source weapon'
assert parsed[0][1][0][1]['damage']=='3'
producer.verify_sources()
print(json.dumps({'status':'PASS','profiles':1,'sourceRows':[7,1,7],
    'sourceWeaponId':SID,'canonicalWeaponId':WEAPON,'originalTextFields':2,
    'mutationControls':controls,'generatedOutputsWritten':False}))
