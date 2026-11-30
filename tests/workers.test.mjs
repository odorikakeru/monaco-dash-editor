import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const packageDirectory = new URL('../monaco_dash_editor/', import.meta.url);
const assets = JSON.parse(readFileSync(new URL('runtime-assets.json', packageDirectory)));

for (const label of ['editor', 'json', 'css', 'html', 'typescript']) {
    test(`bundled ${label} worker initializes without a window or document`, () => {
        const name = assets.find(
            (asset) => asset.startsWith(`monaco-${label}-worker.`) && asset.endsWith('.js')
        );
        assert.ok(name, `Missing ${label} worker`);
        const context = vm.createContext({
            console, setTimeout, clearTimeout, setInterval, clearInterval,
            URL, TextEncoder, TextDecoder, performance, crypto, queueMicrotask,
            navigator: {userAgent: 'Worker test', platform: 'Linux', language: 'en-US'},
        });
        context.self = context;
        const script = readFileSync(new URL(name, packageDirectory), 'utf8');
        vm.runInContext(script, context, {filename: name, timeout: 10000});
        assert.equal(typeof context.onmessage, 'function');
        assert.equal(context.monaco_dash_editor, undefined);
    });
}
