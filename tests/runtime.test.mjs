import assert from 'node:assert/strict';
import test from 'node:test';
import {getWorker, subscribeRuntimeErrors} from '../src/lib/runtime.js';

test('worker selection, shared failures and subscriber cleanup', (t) => {
    class TestWorker extends EventTarget {
        constructor(url) {
            super();
            this.url = String(url);
        }
    }
    t.mock.method(console, 'error', () => {});
    const previous = {
        window: globalThis.window, document: globalThis.document,
        Worker: globalThis.Worker,
    };
    Object.assign(globalThis, {
        window: new EventTarget(),
        document: {fonts: new EventTarget()},
        Worker: TestWorker,
    });
    const first = [];
    const second = [];
    const unsubscribeFirst = subscribeRuntimeErrors((error) => first.push(error));
    const unsubscribeSecond = subscribeRuntimeErrors((error) => second.push(error));
    t.after(() => {
        unsubscribeFirst();
        unsubscribeSecond();
        Object.assign(globalThis, previous);
    });

    for (const [label, expected] of [
        ['json', 'json/json.worker.js'], ['css', 'css/css.worker.js'],
        ['scss', 'css/css.worker.js'], ['less', 'css/css.worker.js'],
        ['html', 'html/html.worker.js'], ['razor', 'html/html.worker.js'],
        ['handlebars', 'html/html.worker.js'],
        ['javascript', 'typescript/ts.worker.js'],
        ['typescript', 'typescript/ts.worker.js'],
        ['editorWorkerService', 'editor/editor.worker.js'],
    ]) {
        const worker = getWorker('workerMain.js', label);
        assert.ok(worker.url.endsWith(expected), label);
    }
    const worker = getWorker('workerMain.js', 'json');
    worker.dispatchEvent(new Event('error'));
    assert.equal(first[0].code, 'worker_failed');
    assert.match(first[0].message, /json/);
    assert.deepEqual(first, second);
    unsubscribeFirst();
    worker.dispatchEvent(new Event('messageerror'));
    assert.equal(first.length, 1);
    assert.equal(second.length, 2);
    document.fonts.dispatchEvent(Object.assign(new Event('loadingerror'), {
        fontfaces: [{family: 'codicon'}],
    }));
    assert.equal(second[2].code, 'asset_load_failed');
    unsubscribeSecond();
    assert.doesNotThrow(() => worker.dispatchEvent(new Event('error')));
    assert.equal(second.length, 3);
});

test('worker construction failures are reported and rethrown', (t) => {
    const previous = {
        window: globalThis.window, document: globalThis.document,
        Worker: globalThis.Worker,
    };
    Object.assign(globalThis, {
        window: new EventTarget(),
        document: {fonts: new EventTarget()},
        Worker: class {
            constructor() {
                throw new Error('Blocked by worker-src');
            }
        },
    });
    t.mock.method(console, 'error', () => {});
    const errors = [];
    const unsubscribe = subscribeRuntimeErrors((error) => errors.push(error));
    t.after(() => {
        unsubscribe();
        Object.assign(globalThis, previous);
    });
    assert.throws(() => getWorker('', 'json'), /Blocked by worker-src/);
    assert.equal(errors[0].code, 'worker_failed');
    assert.match(errors[0].message, /Blocked by worker-src/);
});
