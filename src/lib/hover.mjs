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
