"""Read accepted official CSM PDF occurrences through reviewed source bindings.

Bindings identify locations and owners; factual payloads are read afresh from
the enrolled PDF. Nothing here reads publication output, legacy contracts or
an earlier audit. Source typography is preserved after whitespace normalization.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'books/shared/official-updates-v1'))
from bridge import apply_book_official_updates


def _official_document(root):
    root = Path(root)
    passport = json.loads((root/'books/chaos-space-marines/book.config.json').read_text(encoding='utf-8'))['passport']
    return json.loads((root/passport['official']['input']).read_text(encoding='utf-8'))


def _source_bindings(root):
    document = _official_document(root)
    source = document.get('evidence', {}).get('sourceBindings')
    if not isinstance(source, dict):
        raise ValueError('CSM official input needs its accepted PDF extraction grammar')
    return source


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _value_sha(value) -> str:
    return _sha(json.dumps(value, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":")))


def _normalized(text: str) -> str:
    return " ".join(text.split())


def _span(text: str, bound: dict, label: str) -> str:
    start, end = bound["span"]
    if not (isinstance(start, int) and isinstance(end, int)
            and 0 <= start < end <= len(text)):
        raise ValueError(f"Invalid official source span: {label}")
    fragment = text[start:end]
    if _sha(fragment) != bound["textSha256"]:
        raise ValueError(f"Official source span changed: {label}")
    return fragment


def _resolve(root, pointer: str):
    value = root
    ancestors = []
    if not pointer.startswith("/"):
        raise ValueError("Source pointer must be absolute")
    for token in pointer[1:].split("/"):
        if isinstance(value, dict) and value.get("sourceId"):
            ancestors.append(value["sourceId"])
        token = token.replace("~1", "/").replace("~0", "~")
        value = value[int(token)] if isinstance(value, list) else value[token]
    if isinstance(value, dict) and value.get("sourceId"):
        ancestors.append(value["sourceId"])
    return value, ancestors


def _validate_target(corpus: dict, target: dict):
    value, owners = _resolve(corpus, target["corpusPointer"])
    if target["sourceId"] not in owners:
        raise ValueError(f"Official target source owner changed: {target}")
    if _value_sha(value) != target["expectedInputSha256"]:
        raise ValueError(f"Official target input changed: {target['corpusPointer']}")
    return value


def read_source_tables(text: str, bindings: list) -> tuple[list, list]:
    """Recover explicitly bound PDF cells without interpreting weapon prose.

    Spans are relative to the already authenticated complete instruction. The
    cells must account for every non-whitespace character of their occurrence.
    Retained geometry lets independent reference projections preserve the same
    caption spans and headers without reinterpreting the instruction text.
    """
    tables, occurrences = [], []
    occupied = set()
    for binding in bindings:
        fragment = _span(text, binding, 'official table')
        start, end = binding['span']
        if occupied.intersection(range(start, end)):
            raise ValueError('Official source table occurrences overlap')
        occupied.update(range(start, end))
        rows, cells, previous, widths = [], [], start, []
        for row_index, row in enumerate(binding['rows']):
            values, width = [], 0
            for cell in row:
                a, b = cell['span']
                span = cell.get('columnSpan', 1)
                if (type(a) is not int or type(b) is not int or
                        not start <= a < b <= end or a < previous or
                        text[previous:a].strip() or type(span) is not int or span < 1 or
                        type(cell.get('header', False)) is not bool):
                    raise ValueError('Invalid bound official table cell')
                values.append(text[a:b])
                cells.append({'row': row_index, 'column': width, 'rowSpan': 1,
                              'columnSpan': span, 'header': cell.get('header', False)})
                width += span
                previous = b
            if not values:
                raise ValueError('Empty bound official table row')
            rows.append(values)
            widths.append(width)
        if not rows or len(set(widths)) != 1 or text[previous:end].strip():
            raise ValueError('Incomplete bound official source table')
        tables.append({'rows': rows, 'cells': cells})
        occurrences.append({'field': ['instruction'], 'text': fragment,
                            'tableIndexes': [len(tables) - 1]})
    return tables, occurrences


def read_official(root: Path) -> dict:
    """Read bound official edits, native rule fields and FAQ occurrences.

    ``root`` is the repository root. Returned edit dictionaries deliberately
    retain the collect_sources interface and also expose typed source targets
    and verified replacement payloads for canonical normalization.
    """
    root = Path(root)
    binding = _source_bindings(root)
    pdf_path = root / binding["sourceDocument"]
    if hashlib.sha256(pdf_path.read_bytes()).hexdigest() != binding["sourceSha256"]:
        raise ValueError("The enrolled official CSM PDF hash changed")
    corpus = json.loads((root / binding["corpusDocument"]).read_text(encoding="utf-8"))
    columns = {}
    with pdfplumber.open(pdf_path) as pdf:
        for column in binding["columns"]:
            text = pdf.pages[column["page"] - 1].crop(tuple(column["bbox"])).extract_text(
                x_tolerance=2, y_tolerance=3)
            text = _normalized(text or "")
            if _sha(text) != column["textSha256"]:
                raise ValueError(f"Official PDF column changed: {column['key']}")
            columns[column["key"]] = (text, column)

    updates = []
    native_rules = []
    seen_spans = set()
    for bound in [*binding["updates"], *binding.get("nativeRules", [])]:
        text, column = columns[bound["columnKey"]]
        identity = (bound["columnKey"], *bound["span"])
        if identity in seen_spans:
            raise ValueError("Official edit source span has multiple semantic owners")
        seen_spans.add(identity)
        raw = _span(text, bound, bound["sourceEntityId"])
        for target in bound["targets"]:
            _validate_target(corpus, target)
        replacements = []
        for patch in bound.get("patches", []):
            start, end = patch["replacementSpan"]
            if not (0 <= start < end <= len(raw)):
                raise ValueError("Invalid replacement source span")
            replacement = raw[start:end]
            if _sha(replacement) != patch["replacementSha256"]:
                raise ValueError("Replacement is no longer supported by official source")
            if patch.get("valueNormalization") == "ASCII_MINUS":
                if not re.fullmatch(r"\u2011[0-9]+", replacement):
                    raise ValueError("Official numeric minus normalization is not applicable")
                replacement = "-" + replacement[1:]
            elif patch.get("valueNormalization") is not None:
                raise ValueError("Unsupported official value normalization")
            target = bound["targets"][patch["targetIndex"]]
            current = _validate_target(corpus, target)
            if not isinstance(current, str):
                raise ValueError("Text correction is bound to a non-text fact")
            if patch["mode"] == "replace_fragment":
                if current.count(patch["expectedFragment"]) != 1:
                    raise ValueError("Official replacement fragment is absent or ambiguous")
            elif patch["mode"] != "replace_value":
                raise ValueError("Unsupported official text correction operation")
            replacements.append({**patch, "replacement": replacement})
        record = {
            "sourceEntityId": bound["sourceEntityId"],
            "sourceHeading": bound["sourceHeading"],
            "sourceOwnerSelector": bound["sourceOwnerSelector"],
            "sourcePage": column["page"], "sourceColumn": column["column"],
            "sourceLedgerPointer": bound.get("sourceLedgerPointer"),
            "sourceDocument": binding["sourceDocument"],
            "sourceText": raw, "sourceSpan": bound["span"],
            "sourceTextSha256": bound["textSha256"],
            "status": bound["status"], "targets": copy.deepcopy(bound["targets"]),
            "patches": replacements,
        }
        if bound.get('sourceTables'):
            tables, occurrences = read_source_tables(raw, bound['sourceTables'])
            record.update(tables=tables, inlineTableOccurrences=occurrences)
        for key in ("unappliedOccurrences", "adjudications", "profileInventory"):
            if key in bound:
                record[key] = copy.deepcopy(bound[key])
        (native_rules if bound.get("nativeRule") else updates).append(record)

    faqs = []
    for bound in binding["faqs"]:
        text, column = columns[bound["columnKey"]]
        raw = _span(text, bound, bound["sourceId"])
        if not re.match(r"^Q:\s*", raw) or raw.count("A:") != 1:
            raise ValueError("Official FAQ no longer has its enrolled question/answer structure")
        question, answer = raw.split("A:", 1)
        faqs.append({
            "sourceId": bound["sourceId"], "question": re.sub(r"^Q:\s*", "", question).strip(),
            "answer": answer.strip(), "page": column["page"], "column": column["column"],
            "officialOrder": bound["officialOrder"], "sourceSpan": bound["span"],
            "sourceDocument": binding["sourceDocument"], "sourceTextSha256": bound["textSha256"],
        })
    for family, key in ((updates, "sourceEntityId"), (native_rules, "sourceEntityId"), (faqs, "sourceId")):
        if len({item[key] for item in family}) != len(family):
            raise ValueError("Official source occurrence identity collision")
    secondary = copy.deepcopy(binding["secondaryErrata"])
    for occurrence in secondary:
        for target in occurrence["targets"]:
            _validate_target(corpus, target)
    return {"updates": updates, "nativeRules": native_rules, "faqs": faqs, "secondaryErrata": secondary,
            "sourceDocument": binding["sourceDocument"], "sourceSha256": binding["sourceSha256"]}


def _source_pointer(parts):
    return '/' + '/'.join(str(part).replace('~', '~0').replace('/', '~1') for part in parts)


def apply_official_overrides(corpus: dict, official: dict, root=ROOT) -> dict:
    """Authenticate source evidence, then call the one shared interpreter.

    Historical PDF extraction is retained as source grammar inside the shared
    document. It neither selects targets by title nor mutates corpus fields.
    """
    document = _official_document(root)
    updates = {update['sourceEntityId']: update for update in [*official['updates'], *official.get('nativeRules', [])]}
    for update in updates.values():
        for target in update['targets']:
            _validate_target(corpus, target)
    accepted = {item['path']: item for item in json.loads((Path(root)/'books/chaos-space-marines/v2/sources/enrollment.json').read_text(encoding='utf-8'))['artifacts']}
    verified_sources, seen = set(), set()
    for entry in document['entries']:
        source = entry['source']
        artifact = accepted.get(source['document'])
        if not artifact or artifact['authority'] != 'AUTHORITATIVE_CURRENT' or artifact['sha256'].lower() != source.get('sha256', '').lower():
            raise ValueError('Official source is not enrolled: '+entry['id'])
        if artifact.get('version') and source['version'].removeprefix('v') != artifact['version']:
            raise ValueError('Official source version changed: '+entry['id'])
        if artifact.get('effectiveDate') and source.get('effectiveFrom') != artifact['effectiveDate']:
            raise ValueError('Official source effective date changed: '+entry['id'])
        if source['document'] not in verified_sources:
            if hashlib.sha256((Path(root)/source['document']).read_bytes()).hexdigest() != source['sha256'].lower():
                raise ValueError('Official source integrity mismatch: '+source['document'])
            verified_sources.add(source['document'])
        evidence = entry.get('annotations', {})
        if 'sourceCorrectionId' not in evidence:
            continue  # A new explicit update is still checked by the interpreter.
        update = updates.get(evidence['sourceCorrectionId'])
        if update is None or not (isinstance(evidence['targetIndex'], int) and 0 <= evidence['targetIndex'] < len(update['targets'])):
            raise ValueError('Official source occurrence target missing: '+entry['id'])
        target = update['targets'][evidence['targetIndex']]
        key = (update['sourceEntityId'], evidence['targetIndex'])
        if key in seen:
            raise ValueError('Official source target has multiple application owners')
        seen.add(key)
        current = _validate_target(corpus, target)
        locator = entry['target']['sourceLocator']
        pointer = _source_pointer([*locator['pointer'], *entry['target']['field']])
        if locator['identity'] != target['sourceId'] or pointer != target['corpusPointer'] or evidence['corpusPointer'] != pointer:
            raise ValueError('Official target source owner changed: '+entry['id'])
        if evidence['expectedInputSha256'] != target['expectedInputSha256']:
            raise ValueError('Official target input changed: '+pointer)
        if entry['source']['document'] != official['sourceDocument'] or entry['source'].get('sha256') != official['sourceSha256'] or entry['source']['page'] != update['sourcePage']:
            raise ValueError('Official source identity changed: '+entry['id'])
        patches = [patch for patch in update['patches'] if patch['targetIndex'] == evidence['targetIndex']]
        if len(patches) > 1:
            raise ValueError('Multiple uncomposed official replacements target one factual field')
        if not patches:
            if entry['operation'] != 'VERIFY_CURRENT' or entry['after'] != current:
                raise ValueError('Already-current official fact must remain verification-only')
        elif patches[0]['mode'] == 'replace_fragment':
            patch = patches[0]
            if entry['operation'] != 'REPLACE_FRAGMENT' or entry['fragment'] != {'before': patch['expectedFragment'], 'after': patch['replacement']}:
                raise ValueError('Official replacement fragment differs from its verified source')
        elif entry['operation'] != 'SET' or entry['after'] != patches[0]['replacement']:
            raise ValueError('Official replacement value differs from its verified source')
    expected = {(update['sourceEntityId'], i) for update in updates.values() for i, _ in enumerate(update['targets'])}
    if seen != expected:
        raise ValueError('Official application target inventory changed')
    return apply_book_official_updates('chaos-space-marines', corpus, root, document=document)['model']
