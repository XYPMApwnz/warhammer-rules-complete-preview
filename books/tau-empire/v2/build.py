"""Offline, source-owned T'au V2 factual projection. No import/UI/effect execution.

Uses the existing accepted-HTML parser as a transcription helper, then explicit
reviewed raw bindings preserve complete sibling rules/lists and source scopes.
Legacy corpus/effect contracts are never read. Identity enrollment is not rebuilt.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path
from lxml import html
import pdfplumber

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'books/shared/tools'))
from source_refs_output import serialized_source_outputs
from current_mfm_release import read_current_mfm_release
sys.path.insert(0, str(ROOT/'books/shared/official-updates-v1'))
from bridge import apply_book_official_updates
BOOK = 'tau-empire'
SOURCE = 'books/tau-empire/sources/waha-11e-current-2026-09-28'
HUB = SOURCE+'/tau-empire.html'
read = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))
sha = lambda b: hashlib.sha256(b).hexdigest().upper()
norm = lambda s: ' '.join(str(s).split())
serialize = lambda v: (json.dumps(v, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
value_sha = lambda v: sha(json.dumps(v, ensure_ascii=False, separators=(',', ':')).encode())
MFM_FIELDS = {'points','pointSchedules','wahaPoints','paidOptions','paidWargear','wargearCosts',
              'enhancementCost','enhancementPoints','detachmentPoints','forceDisposition','forceDispositions'}

def unique(rows, key='id'):
    result = {}
    for row in rows:
        k = row[key]
        if not k or k in result:
            raise ValueError('Missing/duplicate identity: '+str(k))
        result[k] = row
    return result

def body(node):
    node = copy.deepcopy(node)
    for bad in list(node.iterdescendants()):
        if not isinstance(bad.tag, str):
            continue
        classes = (bad.get('class') or '').split()
        if bad.tag in ('script','style','h2','h3') or any(c in classes for c in ('ShowFluff','faqErrataSpoiler','EnhancementsPts')):
            if bad.getparent() is not None:
                bad.drop_tree()
    for e in node.iter():
        if e.tag in ('br','p','ul','ol','li','div','tr','td'):
            if e.text:
                e.text = ' '+e.text
            e.tail = ' '+(e.tail or '')
    return norm(''.join(node.itertext()))

def verify_sources(enrollment):
    for artifact in enrollment['artifacts']:
        raw = (ROOT/artifact['path']).read_bytes()
        if sha(raw) != artifact['sha256'] or len(raw) != artifact['bytes']:
            raise ValueError('Source integrity mismatch: '+artifact['path'])
        if 'capturedSha256' in artifact:
            captured = raw.replace(b'\n',b'\r\n')
            if b'\r' in raw or sha(captured) != artifact['capturedSha256'] or len(captured) != artifact['capturedBytes']:
                raise ValueError('Captured byte representation mismatch: '+artifact['path'])
    for dependency in enrollment.get('producerDependencies',[]):
        if sha((ROOT/dependency['path']).read_bytes()) != dependency['sha256']:
            raise ValueError('Reviewed transcription helper changed: '+dependency['path'])

def parser():
    spec = importlib.util.spec_from_file_location('tau_accepted_raw_parser', ROOT/'books/tau-empire/tools/import-waha-current-corpus.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def tree_node(binding):
    tree = html.parse(str(ROOT/binding['document']))
    nodes = tree.xpath(binding['xpath'])
    if len(nodes) != 1:
        raise ValueError('Unresolved source address: '+binding['sourceId'])
    return nodes[0]

def bound_text(binding):
    value = body(tree_node(binding))
    if sha(value.encode()) != binding['textSha256']:
        raise ValueError('Reviewed raw block changed: '+binding['sourceId'])
    return value

def collect(source_bindings=None, enrollment=None):
    source_bindings = source_bindings or read(HERE/'source-bindings.json')
    enrollment = enrollment or read(HERE/'sources/enrollment.json')
    p = parser()
    hub = p.parse_hub(ROOT/HUB)
    rows = []
    def add(sid, kind, parent, data):
        rows.append({'sourceId':sid,'kind':kind,'ownerSourceId':parent,'data':copy.deepcopy(data)})
    for rule in hub['armyRules']:
        add(rule['sourceId'],'ARMY_RULE',None,rule)
        for part in rule['components']:
            add(part['sourceId'],'ARMY_RULE_COMPONENT',rule['sourceId'],part)
    for det in hub['detachments']:
        add(det['sourceId'],'DETACHMENT',None,det)
        for binding in source_bindings['namedRules']:
            if binding['ownerSourceId'] == det['sourceId']:
                add(binding['sourceId'],'DETACHMENT_RULE',det['sourceId'],
                    {'title':binding['title'],'text':bound_text(binding),'tableIds':[],
                     'sourceOccurrences':copy.deepcopy(binding.get('sourceOccurrences',[]))})
        for field,kind in [('enhancements','ENHANCEMENT'),('stratagems','STRATAGEM')]:
            for item in det[field]:
                if kind == 'ENHANCEMENT':
                    binding = next(b for b in source_bindings['rawEnhancementText'] if b['sourceId']==item['sourceId'])
                    item = copy.deepcopy(item)
                    item['text'] = bound_text(binding)
                    item['scope'] = 'UNIT' if binding['unitUpgrade'] else 'MODEL'
                    item['itemKind'] = 'UNIT_UPGRADE' if binding['unitUpgrade'] else 'ENHANCEMENT'
                    item['eligibilityText'] = item['text'].split('.',1)[0]+'.'
                add(item['sourceId'],kind,det['sourceId'],item)
    for page in enrollment['rawPages']:
        if page['path'] == HUB:
            continue
        unit = p.parse_datasheet(ROOT/page['path'],page['url'])
        for binding in source_bindings['sectionSupplements']:
            if binding['ownerSourceId'] == unit['sourceId']:
                unit['sections'].append({'sourceId':binding['sourceId'],'title':binding['title'],
                    'blocks':[{'text':bound_text(binding),'wargearAbility':False}]})
        add(unit['sourceId'],'DATASHEET',None,unit)
        for field,kind in [('profiles','MODEL_PROFILE'),('weapons','WEAPON_PROFILE'),('wargearOptions','WARGEAR_OPTION'),
                           ('sections','DATASHEET_SECTION'),('ruleReferences','RULE_REFERENCE')]:
            for item in unit[field]:
                add(item['sourceId'],kind,unit['sourceId'],item)
        for member in source_bindings['modelUnits'][unit['sourceId']]:
            text = bound_text(member)
            add(member['sourceId'],'COMPOSITION_MEMBER',unit['sourceId'],
                {'name':member['name'],'quantity':member['quantity'],'modelProfileId':member['modelProfileSourceId'],'text':text})
    for item in hub['errata']:
        if item['sourceId'] in source_bindings['excludedSourceOccurrences']:
            continue
        add(item['sourceId'],item['class'],None,item)
    for binding in source_bindings['drones']:
        text = bound_text(binding)
        tables = {}
        for weapon in binding['weapons']:
            row = tree_node(weapon)
            owners = row.getroottree().xpath(binding['xpath'])
            table = row.xpath('ancestor::table[contains(concat(" ",normalize-space(@class)," ")," wTable ")][1]')
            if weapon['document'] != binding['document'] or len(owners) != 1 or len(table) != 1 or owners[0] not in table[0].iterancestors():
                raise ValueError('Weapon table is not inside its bound equipment owner: '+weapon['sourceId'])
            location = table[0].getroottree().getpath(table[0])
            occurrence = tables.setdefault(location, {'field':['text'], 'text':body(table[0]), 'weaponIds':[]})
            occurrence['weaponIds'].append(weapon['sourceId'])
        for occurrence in tables.values():
            if not occurrence['text'] or text.count(occurrence['text']) != 1:
                raise ValueError('Missing/ambiguous bound equipment table text: '+binding['sourceId'])
        data = {'title':binding['title'],'text':text,
            'scope':'MODEL_BEARER','tokensAreModels':False,'weaponIds':[w['sourceId'] for w in binding['weapons']]}
        if tables:
            data['inlineTableOccurrences'] = list(tables.values())
        add(binding['sourceId'],'EQUIPMENT_RULE',None,data)
        for w in binding['weapons']:
            node = tree_node(w)
            cells = [norm(e.text_content()) for e in node.xpath('./td')]
            values = cells[-6:]
            data = dict(zip(['range','attacks','skill','strength','ap','damage'],values))
            data.update(name=w['name'],mode='ranged',abilities=w['abilities'])
            add(w['sourceId'],'WEAPON_PROFILE',binding['sourceId'],data)
    unique(rows,'sourceId')
    return rows

def clean_data(data):
    if isinstance(data,list):
        return [clean_data(v) for v in data]
    if not isinstance(data,dict):
        return data
    return {k:clean_data(v) for k,v in data.items() if k not in MFM_FIELDS and k not in {'sourceId','class','normalizedContentFingerprint'}}

def build():
    enrollment = read(HERE/'sources/enrollment.json')
    verify_sources(enrollment)
    sb = read(HERE/'source-bindings.json')
    identities = read(HERE/'identity-bindings.json')
    ids = unique(identities['bindings'],'sourceEntityId')
    unique(identities['bindings'])
    rows = collect(sb,enrollment)
    if {r['sourceId'] for r in rows} != set(ids):
        raise ValueError('Persistent source inventory changed; explicit identity review required')
    addresses = unique(sb['recordAddresses'],'sourceId')
    if set(addresses) != set(ids):
        raise ValueError('Incomplete source addresses')
    cid = lambda sid: ids[sid]['id']
    records = []
    for row in rows:
        sid,kind,parent = row['sourceId'],row['kind'],row['ownerSourceId']
        identity,address = ids[sid],addresses[sid]
        if identity['kind'] != kind or identity['ownerSourceId'] != parent:
            raise ValueError('Wrong source kind/owner: '+sid)
        data = clean_data(row['data'])
        if kind == 'DATASHEET':
            data = {k:data[k] for k in ['title','url','keywords','factionKeywords','keywordGroups'] if k in data}
            for field,k in [('profileIds','MODEL_PROFILE'),('weaponIds','WEAPON_PROFILE'),('sectionIds','DATASHEET_SECTION'),
                            ('wargearOptionIds','WARGEAR_OPTION'),('ruleReferenceIds','RULE_REFERENCE'),('compositionMemberIds','COMPOSITION_MEMBER')]:
                data[field] = [cid(r['sourceId']) for r in rows if r['ownerSourceId']==sid and r['kind']==k]
        elif kind == 'DETACHMENT':
            data = {'title':data['title'],'ruleIds':[cid(r['sourceId']) for r in rows if r['ownerSourceId']==sid and r['kind']=='DETACHMENT_RULE'],
                    'enhancementIds':[cid(e['sourceId']) for e in row['data']['enhancements']],
                    'stratagemIds':[cid(e['sourceId']) for e in row['data']['stratagems']]}
        elif kind == 'ARMY_RULE':
            data = {'title':data['title'],'componentIds':[cid(c['sourceId']) for c in row['data']['components']]}
        elif kind == 'MODEL_PROFILE':
            data['compositionMemberIds'] = [cid(r['sourceId']) for r in rows if r['kind']=='COMPOSITION_MEMBER' and r['data']['modelProfileId']==sid]
            data['scope'] = 'SOURCE_PROFILE'
        elif kind == 'COMPOSITION_MEMBER':
            data['modelProfileId'] = cid(data['modelProfileId'])
        elif kind == 'RULE_REFERENCE':
            # Factual native recipients; semantic/executable classification belongs to Stage 3.
            data.update(scope='MODEL',recipient={'scope':'MODEL',
                'modelProfileIds':[cid(r['sourceId']) for r in rows if r['ownerSourceId']==parent and r['kind']=='MODEL_PROFILE'],
                'compositionMemberIds':[cid(r['sourceId']) for r in rows if r['ownerSourceId']==parent and r['kind']=='COMPOSITION_MEMBER']})
        elif kind == 'EQUIPMENT_RULE':
            data['weaponIds'] = [cid(s) for s in data['weaponIds']]
        proof = {'sourceId':'tau-empire-waha-11e-2026-09-28','document':address['document'],
                 'sha256':next(a['sha256'] for a in enrollment['artifacts'] if a['path']==address['document']),
                 'sourceEntityId':sid,'pointer':address['xpath'],'authority':'ACCEPTED_SECONDARY'}
        records.append({'id':cid(sid),'kind':kind,'sourceEntityId':sid,'bookId':BOOK,'data':data,
                        'provenance':proof,**({'parentId':cid(parent)} if parent else {})})
    base = {'schema':'tau-empire-v2-canonical/v1','bookId':BOOK,'edition':'11E','entities':records,
            'sourceAccounting':[{k:r[k] for k in ['sourceId','kind','ownerSourceId']}|{'document':addresses[r['sourceId']]['document'],'pointer':addresses[r['sourceId']]['xpath']} for r in rows],
            'sourceEnrollment':'books/tau-empire/v2/sources/enrollment.json',
            'mfmBoundary':{'owner':'CENTRALIZED_MFM','sourceVersion':read_current_mfm_release(ROOT)['version'],'bindingsDocument':'books/tau-empire/v2/mfm-bindings.json','valuesCopied':False},
            'coreReferences':copy.deepcopy(sb['coreReferences']),
            'rosterReferenceSemantics':{},'gameplayContractsImplemented':0,'rosterIntegrationImplemented':False,'presentationImplemented':False,'contentCertified':False}
    effective = apply_official(base)
    effective['unresolvedSources'] = read(HERE/'source-issues.json')['unresolved']
    validate(base);validate(effective)
    census = {'schema':'tau-empire-v2-factual-census/v1','counts':dict(sorted(Counter(e['kind'] for e in effective['entities']).items())),
              'sourceRows':len(rows),'sourceEnrollmentVerified':True,
              'officialInstructions':sum(u['group']=='RULES_UPDATE' for u in effective['officialUpdates']),
              'officialFaqOccurrences':sum(u['group']=='FAQ' for u in effective['officialUpdates']),
              'officialOccurrences':len(effective['officialUpdates']),
              'officialSupplementalChecks':len(effective['officialSupplementalChecks']),
              'universalAlreadyCurrentChecks':len(effective['universalChecks']['checks']),
              'gameplayContractsImplemented':0,'rosterIntegrationImplemented':False,'presentationImplemented':False,'contentCertified':False}
    return {'base':base,'effective':effective,'factual-census':census}

def verify_official_evidence(document):
    """Verify accepted PDF/transcription bytes. All record mutations live in JS."""
    from contextlib import ExitStack
    enrolled = {a['path']: a for a in read(HERE/'sources/enrollment.json')['artifacts']}
    pdfs, excerpts, verified_sources = {}, {}, set()
    with ExitStack() as stack:
        for entry in document['entries']:
            source, evidence = entry['source'], entry.get('annotations', {})
            filename = source['document']
            accepted = enrolled.get(filename)
            if not accepted or accepted['authority'] != 'ACCEPTED_OFFICIAL' or accepted['sha256'] != source.get('sha256'):
                raise ValueError('Official source is not enrolled: '+entry['id'])
            if filename not in verified_sources:
                if sha((ROOT/filename).read_bytes()) != source['sha256']:
                    raise ValueError('Official source integrity mismatch: '+filename)
                verified_sources.add(filename)
            if evidence.get('beforeSha256') and value_sha(entry['expectedBefore']) != evidence['beforeSha256']:
                raise ValueError('Official before-value transcription changed: '+entry['id'])
            if evidence.get('afterSha256') and value_sha(entry['after']) != evidence['afterSha256']:
                raise ValueError('Official value changed: '+entry['id'])
            if 'absentValue' in evidence and evidence['absentValue'] in entry['expectedBefore']:
                raise ValueError('Official supplemental target mismatch: '+entry['id'])
            if any(s not in entry['expectedBefore'] for s in evidence.get('requiredText', [])):
                raise ValueError('Universal current target mismatch: '+entry['id'])
            box = evidence.get('sourceBox')
            if not box:
                continue
            key = (filename, box['page'], tuple(box.get('bbox', [])))
            if key not in excerpts:
                if filename not in pdfs:
                    pdfs[filename] = stack.enter_context(pdfplumber.open(ROOT/filename))
                page = pdfs[filename].pages[box['page']-1]
                if 'bbox' in box:
                    page = page.crop(tuple(box['bbox']))
                excerpts[key] = page.extract_text(x_tolerance=3, y_tolerance=3) or ''
            excerpt = excerpts[key]
            if sha(excerpt.encode()) != box['textSha256'] or ('sourceText' in evidence and excerpt != evidence['sourceText']):
                raise ValueError('Official source occurrence mismatch: '+entry['id'])
            if evidence.get('instructionHeading') and evidence['instructionHeading'] not in norm(excerpt):
                raise ValueError('Universal instruction missing: '+entry['id'])
            proof = {'sourceId': source['id'], 'document': filename, 'sha256': source['sha256'], 'page': box['page'],
                     **({'bbox': box['bbox']} if 'bbox' in box else {}), 'textSha256': box['textSha256'],
                     **({'effectiveFrom': source['effectiveFrom']} if 'bbox' in box else {}), 'authority': 'AUTHORITATIVE_CURRENT'}
            if entry['provenance'] != proof:
                raise ValueError('Official source provenance changed: '+entry['id'])


def apply_official(base):
    # The historical official-bindings file is retained source evidence. It is
    # no longer an application input or an alternate field-mutation path.
    passport = read(ROOT/'books'/BOOK/'book.config.json')['passport']
    document = read(ROOT/passport['official']['input'])
    verify_official_evidence(document)
    model = copy.deepcopy(base)
    model['schema'] = 'tau-empire-v2-effective/v1'
    return apply_book_official_updates(BOOK, model, ROOT, document=document)['model']


def validate(document):
    records = unique(document['entities'])
    for e in records.values():
        if e.get('parentId') and e['parentId'] not in records:
            raise ValueError('Missing factual owner: '+e['id'])
        if e['bookId'] != BOOK or not e.get('provenance',{}).get('sourceId'):
            raise ValueError('Missing source provenance')
        if e.get('ruleContract'):
            raise ValueError('Gameplay contract outside factual scope')
        def check(v):
            if isinstance(v,dict):
                if set(v)&MFM_FIELDS:
                    raise ValueError('Army-owned MFM values: '+e['id'])
                for x in v.values():check(x)
            elif isinstance(v,list):
                for x in v:check(x)
        check(e['data'])
        if e['kind']=='DATASHEET':
            for k in ['profileIds','weaponIds','sectionIds','wargearOptionIds','ruleReferenceIds','compositionMemberIds']:
                if len(e['data'][k]) != len(set(e['data'][k])) or any(i not in records or records[i].get('parentId')!=e['id'] for i in e['data'][k]):
                    raise ValueError('Unresolved/foreign factual child')
    return True

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true')
    args = ap.parse_args()
    outputs = build()
    for name,value in serialized_source_outputs(outputs, ROOT).items():
        target = HERE/'generated'/(name+'.json')
        if args.check:
            if not target.exists() or target.read_bytes()!=value:
                raise ValueError('Stale factual output: '+name)
        else:
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(value)
    print(json.dumps(outputs['factual-census']))

if __name__=='__main__':
    main()
