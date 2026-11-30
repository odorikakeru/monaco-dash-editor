import assert from 'node:assert/strict';
import test from 'node:test';
import {hoverAt, validateHoverData} from '../src/lib/hover.mjs';

const source = '😀 RangeParameter\nnext';
const range = {startLineNumber: 1, startColumn: 4, endLineNumber: 1, endColumn: 18};
const data = {source, items: [{range, markdown: '**Description**'}]};

test('hovers are model-isolated, snapshot-bound and end-exclusive', () => {
    let value = source;
    const model = {getValue: () => value};
    assert.equal(validateHoverData(data), data);
    assert.equal(hoverAt(data, model, {}, {lineNumber: 1, column: 4}), null);
    assert.equal(hoverAt(data, model, model, {lineNumber: 1, column: 18}), null);
    const hover = hoverAt(data, model, model, {lineNumber: 1, column: 4});
    assert.deepEqual(hover, {
        range,
        contents: [{value: '**Description**', isTrusted: false, supportHtml: false}],
    });
    value += ' edit';
    assert.equal(hoverAt(data, model, model, {lineNumber: 1, column: 4}), null);
});

test('multiline ranges use inclusive starts and exclusive ends', () => {
    const multiline = {
        source,
        items: [{
            range: {...range, endLineNumber: 2, endColumn: 3},
            markdown: 'multi',
        }],
    };
    const model = {getValue: () => source};
    validateHoverData(multiline);
    assert.ok(hoverAt(multiline, model, model, {lineNumber: 2, column: 2}));
    assert.equal(hoverAt(multiline, model, model, {lineNumber: 2, column: 3}), null);
});

test('invalid ranges and malformed mappings fail explicitly', () => {
    for (const invalid of [
        {},
        {source, items: [null]},
        {source, items: [{range}]},
        ...[
            {startColumn: 0}, {endColumn: 99}, {endLineNumber: 3},
            {startLineNumber: 2}, {startColumn: 4.5}, {endColumn: 4},
        ].map((change) => ({
            source, items: [{range: {...range, ...change}, markdown: 'bad'}],
        })),
    ]) {
        assert.throws(() => validateHoverData(invalid), /hoverData/);
    }
    assert.equal(validateHoverData(null), null);
});
