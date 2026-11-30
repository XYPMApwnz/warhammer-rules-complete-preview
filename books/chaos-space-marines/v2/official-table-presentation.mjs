import assert from 'node:assert/strict';

/** Project reviewed PDF cell geometry onto the source-owned correction cells. */
export function projectOfficialTableLayout(card, entity, binding) {
  const tables = entity.data.tables || [], sourceTables = binding?.sourceTables || [];
  assert.equal(tables.length, sourceTables.length, 'Official correction table inventory drift');
  for (const [tableIndex, table] of tables.entries()) {
    const source = sourceTables[tableIndex];
    assert.equal(table.rows.length, source.rows.length, 'Official correction table row drift');
    const expectedCells = [];
    for (const [row, values] of table.rows.entries()) {
      assert.equal(values.length, source.rows[row].length, 'Official correction table cell drift');
      let column = 0;
      for (const [cellIndex, value] of values.entries()) {
        const cell = source.rows[row][cellIndex], path = `/tables/${tableIndex}/rows/${row}/${cellIndex}`;
        assert.equal(value, entity.data.instruction.slice(...cell.span), 'Official correction cell source drift');
        const field = card.fields.find(field => field.source.path === path);
        assert.ok(field?.table && field.presentation === 'table-cell', 'Missing official correction table cell');
        const geometry = {row, column, rowSpan: 1, columnSpan: cell.columnSpan || 1, header: cell.header || false};
        expectedCells.push(geometry);
        const canonicalCell = table.cells?.[expectedCells.length - 1];
        assert.deepEqual(canonicalCell, geometry, 'Official correction table geometry drift');
        Object.assign(field.table, canonicalCell);
        column += cell.columnSpan || 1;
      }
    }
    assert.deepEqual(table.cells, expectedCells, 'Official correction table geometry inventory drift');
  }
}
