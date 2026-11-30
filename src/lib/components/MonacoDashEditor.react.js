import React, {useCallback, useEffect, useRef, useState} from 'react';
import PropTypes from 'prop-types';
import {subscribeRuntimeErrors} from '../runtime';
import {hoverAt, validateHoverData} from '../hover.mjs';

const EMPTY_OPTIONS = {};

/**
 * A locally bundled Monaco editor with snapshot-bound custom hover descriptions.
 */
const MonacoDashEditor = ({
    id,
    height = '300px',
    language = 'javascript',
    setProps,
    value = '',
    theme = 'vs-light',
    readOnly = false,
    options = EMPTY_OPTIONS,
    className = '',
    style = EMPTY_OPTIONS,
    hoverData,
}) => {
    const editorValue = value || '';
    const editorLanguage = language || 'javascript';
    const editorTheme = theme || 'vs-light';
    const container = useRef(null);
    const instance = useRef(null);
    const latest = useRef(null);
    latest.current = {
        setProps, value: editorValue, language: editorLanguage,
        theme: editorTheme, readOnly, options,
    };
    const published = useRef(null);
    const [state, setState] = useState({status: 'loading', error: null});
    const [ready, setReady] = useState(false);

    const publish = useCallback((status, error = null) => {
        if (published.current?.status === status &&
            published.current?.error?.message === error?.message) {
            return;
        }
        const update = {status, error};
        published.current = update;
        setState(update);
        latest.current.setProps?.(update);
    }, []);

    const fail = useCallback((error) => {
        // Keep the first runtime failure, rather than replacing it with a
        // secondary chunk/initialization error for the same missing asset.
        if (published.current?.status !== 'error' ||
            published.current.error?.code === 'invalid_hover_data') {
            console.error(`[monaco-dash-editor] ${error.message}`);
            publish('error', error);
        }
    }, [publish]);

    useEffect(() => {
        let disposed = false;
        let subscription;
        let editor;
        let model;
        const unsubscribe = subscribeRuntimeErrors(fail);
        publish('loading');

        import(/* webpackChunkName: "runtime" */ '../monaco').then(({default: monaco}) => {
            if (disposed) {
                return;
            }
            const props = latest.current;
            model = monaco.editor.createModel(props.value, props.language);
            editor = monaco.editor.create(container.current, {
                automaticLayout: true,
                readOnly: props.readOnly,
                ...props.options,
                model,
            });
            instance.current = {monaco, editor, model, applyingValue: false};
            monaco.editor.setTheme(props.theme);
            subscription = model.onDidChangeContent(() => {
                if (!instance.current.applyingValue) {
                    latest.current.setProps?.({value: model.getValue()});
                }
            });
            setReady(true);
            if (published.current?.status !== 'error') {
                publish('ready');
            }
        }).catch((error) => {
            if (!disposed) {
                // Creation can fail after allocating a model or editor.
                subscription?.dispose();
                editor?.dispose();
                model?.dispose();
                instance.current = null;
                fail({code: 'initialization_failed', message: error.message});
            }
        });

        return () => {
            disposed = true;
            unsubscribe();
            subscription?.dispose();
            editor?.dispose();
            model?.dispose();
            instance.current = null;
        };
    }, [fail, publish]);

    useEffect(() => {
        if (ready && instance.current) {
            instance.current.editor.updateOptions({readOnly, ...options});
        }
    }, [ready, readOnly, options]);

    useEffect(() => {
        const current = instance.current;
        if (!ready || !current || current.model.getValue() === editorValue) {
            return;
        }
        current.applyingValue = true;
        try {
            current.editor.executeEdits('dash', [{
                range: current.model.getFullModelRange(),
                text: editorValue,
                forceMoveMarkers: true,
            }]);
            current.editor.pushUndoStop();
        } finally {
            current.applyingValue = false;
        }
    }, [ready, editorValue]);

    useEffect(() => {
        if (ready && instance.current) {
            instance.current.monaco.editor.setModelLanguage(instance.current.model, editorLanguage);
        }
    }, [ready, editorLanguage]);

    useEffect(() => {
        if (ready && instance.current) {
            instance.current.monaco.editor.setTheme(editorTheme);
        }
    }, [ready, editorTheme]);

    useEffect(() => {
        if (!ready || !instance.current) {
            return undefined;
        }
        let data;
        try {
            data = validateHoverData(hoverData);
        } catch (error) {
            fail({code: 'invalid_hover_data', message: error.message});
            return undefined;
        }
        if (published.current?.error?.code === 'invalid_hover_data') {
            publish('ready');
        }
        if (!data) {
            return undefined;
        }
        const {monaco, model} = instance.current;
        const provider = monaco.languages.registerHoverProvider(editorLanguage, {
            provideHover: (candidate, position) => hoverAt(data, candidate, model, position),
        });
        return () => provider.dispose();
    }, [ready, editorLanguage, hoverData, fail, publish]);

    return (
        <div
            id={id && typeof id === 'object' ? JSON.stringify(id, Object.keys(id).sort()) : id}
            className={className}
            data-monaco-status={state.status}
            aria-busy={state.status === 'loading'}
            style={{
                height: height || '300px',
                width: '100%',
                position: 'relative',
                ...style
            }}
        >
            <div ref={container} style={{height: '100%', width: '100%'}} />
            {state.status !== 'ready' && (
                <div
                    role={state.error ? 'alert' : 'status'}
                    style={{
                        position: 'absolute', top: 0, left: 0, right: 0,
                        padding: '0.5em', zIndex: 10,
                        background: state.error ? '#fff0f0' : '#f5f5f5',
                        color: '#222',
                    }}
                >
                    {state.error ? `Monaco Editor: ${state.error.message}` : 'Loading editor...'}
                </div>
            )}
        </div>
    );
};

MonacoDashEditor.propTypes = {
    /**
     * The ID used to identify this component in Dash callbacks.
     * Can be a string or a dictionary with additional data attributes.
     */
    id: PropTypes.oneOfType([
        PropTypes.string,
        PropTypes.object
    ]),

    /**
     * Height of the editor
     * Defaults to '300px'
     */
    height: PropTypes.string,

    /**
     * The programming language for syntax highlighting
     * Supports various languages like 'javascript', 'python', 'json', etc.
     * Defaults to 'javascript'
     */
    language: PropTypes.string,

    /**
     * Dash-assigned callback that should be called to report property changes
     * to Dash, to make them available for callbacks.
     */
    setProps: PropTypes.func,

    /**
     * Current content/value of the editor
     * Defaults to an empty string
     */
    value: PropTypes.string,

    /**
     * Editor theme
     * Supports 'vs-light', 'vs-dark', 'hc-black'
     * Defaults to 'vs-light'
     */
    theme: PropTypes.string,

    /**
     * Make editor read-only
     * Prevents user from modifying the content
     * Defaults to false
     */
    readOnly: PropTypes.bool,

    /**
     * Additional Monaco Editor configuration options
     * Allows fine-tuning of editor behavior and appearance
     * Defaults to an empty object
     */
    options: PropTypes.object,

    /**
     * Additional CSS class for the container
     * Allows custom styling of the editor container
     * Defaults to an empty string
     */
    className: PropTypes.string,

    /**
     * Inline styles for the container
     * Allows direct styling of the editor container
     * Defaults to an empty object
     */
    style: PropTypes.object,

    /**
     * Snapshot-bound custom hover descriptions. Positions are 1-based UTF-16
     * columns with exclusive ends. Hovers are suppressed unless source exactly
     * matches the current model. Markdown is untrusted; raw HTML is disabled.
     */
    hoverData: PropTypes.shape({
        source: PropTypes.string.isRequired,
        items: PropTypes.arrayOf(PropTypes.shape({
            range: PropTypes.shape({
                startLineNumber: PropTypes.number.isRequired,
                startColumn: PropTypes.number.isRequired,
                endLineNumber: PropTypes.number.isRequired,
                endColumn: PropTypes.number.isRequired,
            }).isRequired,
            markdown: PropTypes.string.isRequired,
        })).isRequired,
    }),

    /**
     * Output: editor initialization status. Worker or asset failures also set
     * this to error; ready means the editor exists, not that every lazy service
     * has already started. Do not set this property in callbacks.
     */
    status: PropTypes.oneOf(['loading', 'ready', 'error']),

    /**
     * Output: the latest failure, or null. Runtime failures remain until remount;
     * invalid_hover_data clears when a valid mapping is supplied.
     */
    error: PropTypes.shape({
        code: PropTypes.string.isRequired,
        message: PropTypes.string.isRequired,
    }),
};

export default MonacoDashEditor;