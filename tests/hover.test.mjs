import assert from 'node:assert/strict';
import test from 'node:test';
import {
    completionItemsAt,
    hoverAt,
    validateCompletionData,
    validateHoverData,
    validateRange,
} from '../src/lib/hover.mjs';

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

test('navigation ranges reject stale, empty and out-of-bounds locations', () => {
    assert.deepEqual(validateRange(source, range), range);
    for (const invalid of [
        null,
        {...range, startLineNumber: 0},
        {...range, startColumn: 0},
        {...range, endLineNumber: 3},
        {...range, endColumn: 99},
        {...range, endColumn: range.startColumn},
    ]) {
        assert.throws(() => validateRange(source, invalid), /range/i);
    }
});

test('completion catalogs are validated and isolated to their editor model', () => {
    const completions = {
        items: [
            {label: 'RangeParameter', kind: 'Class', documentation: 'Range docs'},
            {label: 'RangeEnum', insertText: 'RangeEnum.VALUE', kind: 'Enum'},
            {label: 'Other', kind: 'Keyword'},
        ],
    };
    assert.equal(validateCompletionData(completions), completions);
    assert.equal(validateCompletionData(null), null);
    assert.throws(
        () => validateCompletionData({items: [{label: 'Broken', kind: 'Invalid'}]}),
        /completionData/
    );
    for (const invalid of [
        {},
        {items: [null]},
        {items: [{label: 'A', kind: 'NotAMonacoKind'}]},
        {items: [{label: 'A', qualifier: 'invalid module'}]},
        {items: [{label: 'A', scopeRanges: [{startLineNumber: 3, endLineNumber: 2, available: false}]}]},
        {items: [{label: 'A', scopeRanges: [{startLineNumber: 1, endLineNumber: 2}]}]},
        {items: [{label: 'A'}, {label: 'A'}]},
        {items: [{label: 'A', insertText: 42}]},
    ]) {
        assert.throws(() => validateCompletionData(invalid), /completion/i);
    }
    const model = {
        getWordUntilPosition: () => ({word: 'RangeP', startColumn: 1, endColumn: 8}),
    };
    const monaco = {languages: {CompletionItemKind: {Class: 7, Enum: 12}}};
    assert.deepEqual(
        completionItemsAt(completions, model, {}, {lineNumber: 1, column: 8}, monaco),
        {suggestions: []}
    );
    const result = completionItemsAt(
        completions, model, model, {lineNumber: 1, column: 8}, monaco
    );
    assert.equal(result.suggestions.length, 1);
    assert.deepEqual(result.suggestions[0], {
        label: 'RangeParameter',
        insertText: 'RangeParameter',
        kind: 7,
        detail: undefined,
        documentation: {
            value: 'Range docs',
            isTrusted: false,
            supportHtml: false,
        },
        range: {
            startLineNumber: 1, endLineNumber: 1, startColumn: 1, endColumn: 8,
        },
    });

    const scoped = {
        items: [{
            label: 'RangeParameter',
            scopeRanges: [
                {startLineNumber: 2, endLineNumber: 20, available: false},
                {startLineNumber: 8, endLineNumber: 10, available: true},
            ],
        }],
    };
    const scopedModel = {
        getWordUntilPosition: () => ({word: '', startColumn: 1, endColumn: 1}),
    };
    assert.equal(completionItemsAt(
        scoped, scopedModel, scopedModel, {lineNumber: 4, column: 1}, monaco
    ).suggestions.length, 0);
    assert.equal(completionItemsAt(
        scoped, scopedModel, scopedModel, {lineNumber: 9, column: 1}, monaco
    ).suggestions.length, 1);
    assert.equal(completionItemsAt(
        scoped, scopedModel, scopedModel, {lineNumber: 21, column: 1}, monaco
    ).suggestions.length, 1);

    const qualified = {
        items: [{label: 'RangeParameter', qualifier: 'params'}],
    };
    const qualifiedModel = {
        getWordUntilPosition: () => ({word: 'RangeP', startColumn: 8, endColumn: 14}),
        getLineContent: () => 'params.RangeP',
    };
    assert.equal(completionItemsAt(
        qualified, qualifiedModel, qualifiedModel, {lineNumber: 1, column: 14}, monaco
    ).suggestions.length, 1);
    qualifiedModel.getLineContent = () => 'other.RangeP';
    assert.equal(completionItemsAt(
        qualified, qualifiedModel, qualifiedModel, {lineNumber: 1, column: 14}, monaco
    ).suggestions.length, 0);
});
