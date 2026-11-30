export function validateHoverData(data) {
    if (data == null) {
        return null;
    }
    if (typeof data.source !== 'string' || !Array.isArray(data.items)) {
        throw new Error('hoverData requires a source string and an items array');
    }
    const lines = data.source.split(/\r\n|\r|\n/);
    for (const item of data.items) {
        const range = item && item.range;
        if (!range || typeof item.markdown !== 'string') {
            throw new Error('Each hoverData item requires a range and a markdown string');
        }
        const {startLineNumber, startColumn, endLineNumber, endColumn} = range;
        if (![startLineNumber, startColumn, endLineNumber, endColumn].every(
            (number) => Number.isInteger(number) && number > 0
        ) || startLineNumber > endLineNumber ||
            (startLineNumber === endLineNumber && startColumn >= endColumn) ||
            endLineNumber > lines.length ||
            startColumn > lines[startLineNumber - 1].length + 1 ||
            endColumn > lines[endLineNumber - 1].length + 1) {
            throw new Error('hoverData ranges must be nonempty, 1-based UTF-16 positions within source');
        }
    }
    return data;
}

export function validateRange(source, range) {
    if (typeof source !== 'string' || !range) {
        throw new Error('A source string and range are required');
    }
    const lines = source.split(/\r\n|\r|\n/);
    const {startLineNumber, startColumn, endLineNumber, endColumn} = range;
    if (![startLineNumber, startColumn, endLineNumber, endColumn].every(
        (number) => Number.isInteger(number) && number > 0
    ) || startLineNumber > endLineNumber ||
        (startLineNumber === endLineNumber && startColumn >= endColumn) ||
        endLineNumber > lines.length ||
        startColumn > lines[startLineNumber - 1].length + 1 ||
        endColumn > lines[endLineNumber - 1].length + 1) {
        throw new Error('Ranges must be nonempty, 1-based UTF-16 positions within source');
    }
    return range;
}

export function validateCompletionData(data) {
    if (data == null) {
        return null;
    }
    if (!Array.isArray(data.items)) {
        throw new Error('completionData requires an items array');
    }
    const names = new Set();
    const kinds = new Set([
        'Text', 'Method', 'Function', 'Constructor', 'Field', 'Variable', 'Class',
        'Struct', 'Interface', 'Module', 'Property', 'Event', 'Operator', 'Unit',
        'Value', 'Constant', 'Enum', 'EnumMember', 'Keyword', 'Snippet', 'Color',
        'File', 'Reference', 'Folder', 'TypeParameter', 'User', 'Issue',
    ]);
    for (const item of data.items) {
        if (!item || typeof item.label !== 'string' || !item.label.trim() ||
            typeof (item.insertText ?? item.label) !== 'string' ||
            (item.detail != null && typeof item.detail !== 'string') ||
            (item.documentation != null && typeof item.documentation !== 'string') ||
            (item.kind != null && !kinds.has(item.kind)) ||
            (item.qualifier != null && (
                typeof item.qualifier !== 'string' ||
                !/^[\p{ID_Start}_][\p{ID_Continue}_]*(?:\.[\p{ID_Start}_][\p{ID_Continue}_]*)*$/u
                    .test(item.qualifier)
            )) ||
            (item.scopeRanges != null && (
                !Array.isArray(item.scopeRanges) ||
                item.scopeRanges.some((scope) => (
                    !scope ||
                    !Number.isInteger(scope.startLineNumber) || scope.startLineNumber < 1 ||
                    !Number.isInteger(scope.endLineNumber) ||
                    scope.endLineNumber < scope.startLineNumber ||
                    typeof scope.available !== 'boolean'
                ))
            ))) {
            throw new Error(
                'completionData items require a label and valid optional text fields'
            );
        }
        const identity = `${item.qualifier || ''}\u0000${item.label}`;
        if (names.has(identity)) {
            throw new Error(`Duplicate completion label: ${item.label}`);
        }
        names.add(identity);
    }
    return data;
}

export function completionItemsAt(data, model, expectedModel, position, monaco) {
    if (!data || model !== expectedModel) {
        return {suggestions: []};
    }
    const word = model.getWordUntilPosition(position);
    const range = {
        startLineNumber: position.lineNumber,
        endLineNumber: position.lineNumber,
        startColumn: word.startColumn,
        endColumn: word.endColumn,
    };
    const prefix = word.word.toLocaleLowerCase();
    return {
        suggestions: data.items
            .filter(({label, qualifier, scopeRanges = []}) => {
                if (!label.toLocaleLowerCase().startsWith(prefix)) {
                    return false;
                }
                if (qualifier) {
                    const linePrefix = model.getLineContent(position.lineNumber)
                        .slice(0, word.startColumn - 1);
                    if (!linePrefix.endsWith(`${qualifier}.`)) {
                        return false;
                    }
                }
                const scopes = scopeRanges
                    .filter(({startLineNumber, endLineNumber}) => (
                        position.lineNumber >= startLineNumber &&
                        position.lineNumber <= endLineNumber
                    ))
                    .sort((left, right) => (
                        (left.endLineNumber - left.startLineNumber) -
                        (right.endLineNumber - right.startLineNumber)
                    ));
                return scopes.length === 0 || scopes[0].available;
            })
            .map((item) => ({
                label: item.label,
                insertText: item.insertText ?? item.label,
                kind: monaco.languages.CompletionItemKind[item.kind || 'Class'],
                detail: item.detail,
                documentation: item.documentation ? {
                    value: item.documentation,
                    isTrusted: false,
                    supportHtml: false,
                } : undefined,
                range,
            })),
    };
}

export function hoverAt(data, model, expectedModel, position) {
    if (!data || model !== expectedModel || model.getValue() !== data.source) {
        return null;
    }
    const {lineNumber, column} = position;
    const matches = data.items.filter(({range}) => (
        (lineNumber > range.startLineNumber ||
            (lineNumber === range.startLineNumber && column >= range.startColumn)) &&
        (lineNumber < range.endLineNumber ||
            (lineNumber === range.endLineNumber && column < range.endColumn))
    ));
    if (!matches.length) {
        return null;
    }
    return {
        range: matches[0].range,
        contents: matches.map(({markdown}) => ({
            value: markdown,
            isTrusted: false,
            supportHtml: false,
        })),
    };
}
