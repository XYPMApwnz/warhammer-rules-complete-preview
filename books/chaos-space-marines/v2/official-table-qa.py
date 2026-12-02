"""Focused PDF correction table structure, source coverage and mutation guards."""
import copy
from pathlib import Path

from official_sources import read_official, read_source_tables, _source_bindings

ROOT = Path(__file__).resolve().parents[3]
EXPECTED = [
    [["Impaler Chainglaive [LANCE]"], ["RANGE", "A", "WS", "S", "AP", "D"],
     ["Melee", "5", "2+", "8", "\u20113", "3"]],
    [["Vashtorr's Hammer - Strike [ANTI-VEHICLE 4+, DEVASTATING WOUNDS]"],
     ["RANGE", "A", "WS", "S", "AP", "D"], ["Melee", "6", "2+", "14", "\u20113", "3"]],
    [["Vashtorr's Hammer - Sweep [ANTI-VEHICLE 4+, DEVASTATING WOUNDS]"],
     ["RANGE", "A", "WS", "S", "AP", "D"], ["Melee", "12", "2+", "8", "\u20111", "2"]],
]


def rejected(text, bindings):
    try:
        read_source_tables(text, bindings)
    except ValueError:
        return
    raise AssertionError('Invalid table binding was accepted')


def main():
    updates = read_official(ROOT)['updates']
    bound = {item['sourceEntityId']: item for item in _source_bindings(ROOT)['updates']}
    owners = [item for item in updates if item.get('tables')]
    assert len(owners) == 2
    assert [table['rows'] for item in owners for table in item['tables']] == EXPECTED
    for item in owners:
        grammar = bound[item['sourceEntityId']]['sourceTables']
        assert len(item['inlineTableOccurrences']) == len(item['tables'])
        for index, occurrence in enumerate(item['inlineTableOccurrences']):
            expected_cells = [{'row': 0, 'column': 0, 'rowSpan': 1,
                               'columnSpan': 6, 'header': False}]
            expected_cells += [{'row': row, 'column': column, 'rowSpan': 1,
                                'columnSpan': 1, 'header': row == 1}
                               for row in (1, 2) for column in range(6)]
            assert item['tables'][index]['cells'] == expected_cells
            assert occurrence['field'] == ['instruction']
            assert occurrence['tableIndexes'] == [index]
            assert item['sourceText'].count(occurrence['text']) == 1
            assert ' '.join(cell for row in item['tables'][index]['rows'] for cell in row) == occurrence['text']
        # Equal prose with all values still present cannot replace the cell grid.
        missing = copy.deepcopy(grammar)
        del missing[0]['rows'][1][0]
        rejected(item['sourceText'], missing)
        moved = copy.deepcopy(grammar)
        moved[0]['rows'][2][0]['span'][0] += 1
        rejected(item['sourceText'], moved)
        rejected(item['sourceText'], grammar + grammar)
        rejected(item['sourceText'][:-1] + '?', grammar)
    print('PASS: 2 source correction owners, 3 exact PDF tables, 8 mutation guards')


if __name__ == '__main__':
    main()
