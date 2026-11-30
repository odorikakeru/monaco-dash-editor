const listeners = new Set();
let listening = false;

export function reportRuntimeError(code, message) {
    const error = {code, message};
    console.error(`[monaco-dash-editor] ${message}`);
    listeners.forEach((listener) => listener(error));
}

function isLocalAsset(url) {
    // Webpack derives this URL from the Dash-served entry script, including its prefix.
    return typeof url === 'string' && url.startsWith(__webpack_public_path__);
}

function handleResourceError(event) {
    const target = event.target;
    if (target instanceof HTMLScriptElement && isLocalAsset(target.src)) {
        reportRuntimeError('asset_load_failed', `Could not load Monaco asset: ${target.src}`);
    }
}

function handleRejection(event) {
    const error = event.reason;
    if (error && error.name === 'ChunkLoadError' && isLocalAsset(error.request)) {
        reportRuntimeError('asset_load_failed', error.message);
    }
}

function handleFontError(event) {
    if (event.fontfaces.some((font) => font.family.includes('codicon'))) {
        reportRuntimeError('asset_load_failed', 'Could not load the local Monaco icon font');
    }
}

export function subscribeRuntimeErrors(listener) {
    listeners.add(listener);
    if (!listening) {
        window.addEventListener('error', handleResourceError, true);
        window.addEventListener('unhandledrejection', handleRejection);
        document.fonts.addEventListener('loadingerror', handleFontError);
        listening = true;
    }
    return () => {
        listeners.delete(listener);
        if (!listeners.size) {
            window.removeEventListener('error', handleResourceError, true);
            window.removeEventListener('unhandledrejection', handleRejection);
            document.fonts.removeEventListener('loadingerror', handleFontError);
            listening = false;
        }
    };
}

export function getWorker(_moduleId, label) {
    let worker;
    try {
        switch (label) {
            case 'json':
                worker = new Worker(new URL(
                    /* webpackChunkName: "json-worker" */
                    'monaco-editor/language/json/json.worker.js', import.meta.url
                ));
                break;
            case 'css':
            case 'scss':
            case 'less':
                worker = new Worker(new URL(
                    /* webpackChunkName: "css-worker" */
                    'monaco-editor/language/css/css.worker.js', import.meta.url
                ));
                break;
            case 'html':
            case 'handlebars':
            case 'razor':
                worker = new Worker(new URL(
                    /* webpackChunkName: "html-worker" */
                    'monaco-editor/language/html/html.worker.js', import.meta.url
                ));
                break;
            case 'typescript':
            case 'javascript':
                worker = new Worker(new URL(
                    /* webpackChunkName: "typescript-worker" */
                    'monaco-editor/language/typescript/ts.worker.js', import.meta.url
                ));
                break;
            default:
                worker = new Worker(new URL(
                    /* webpackChunkName: "editor-worker" */
                    'monaco-editor/editor/editor.worker.js', import.meta.url
                ));
        }
    } catch (error) {
        reportRuntimeError('worker_failed', `Could not start ${label} worker: ${error.message}`);
        throw error;
    }
    worker.addEventListener('error', (event) => {
        reportRuntimeError('worker_failed', `Monaco ${label} worker failed: ${event.message || 'asset missing or blocked'}`);
    });
    worker.addEventListener('messageerror', () => {
        reportRuntimeError('worker_failed', `Monaco ${label} worker returned an unreadable message`);
    });
    return worker;
}
