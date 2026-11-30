"""Browser checks run against the installed package, with public networks blocked."""

import os
from pathlib import Path
import threading
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

import monaco_dash_editor
from .app import create_app


@pytest.fixture(scope="module")
def server():
    if os.environ.get("MDE_EXPECT_INSTALLED") == "1":
        checkout = Path(__file__).resolve().parents[1]
        assert not Path(monaco_dash_editor.__file__).resolve().is_relative_to(checkout)
    app = create_app()
    httpd = make_server("127.0.0.1", 0, app.server, threaded=True)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    thread.join()
    httpd.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def page(browser, server):
    context = browser.new_context(service_workers="block")
    external = []

    def local_only(route):
        if route.request.url.startswith(server + "/"):
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()

    context.route("**/*", local_only)
    tab = context.new_page()
    # Opt in to Monaco's own global API for test inspection only.
    tab.add_init_script("window.MonacoEnvironment = {globalAPI: true};")
    yield tab
    context.close()
    assert external == [], f"Unexpected external requests: {external}"


def open_editors(page, server):
    page.goto(server + "/editor/")
    expect(page.locator("#python-editor")).to_have_attribute("data-monaco-status", "ready")
    page.wait_for_function(
        "document.querySelector('#status-output').textContent.includes('\"status\": \"ready\"')"
    )


def trigger_hover(page):
    area = page.locator("#python-editor .view-lines")
    area.click(position={"x": 180, "y": 10})
    page.evaluate("""() => {
        const editor = monaco.editor.getEditors().find(
            editor => editor.getDomNode().closest('#python-editor'));
        editor.setPosition({lineNumber: 1, column: 20});
        editor.trigger('test', 'editor.action.showHover', {});
    }""")


def focus_editor(page, editor_id):
    page.evaluate("""id => {
        const editor = monaco.editor.getEditors().find(
            candidate => candidate.getDomNode().closest('[data-monaco-status]')?.id === id);
        if (!editor) throw new Error('Editor not found: ' + id);
        editor.focus();
    }""", editor_id)
    page.wait_for_function("""id => {
        const editor = monaco.editor.getEditors().find(
            candidate => candidate.getDomNode().closest('[data-monaco-status]')?.id === id);
        return editor && editor.hasTextFocus();
    }""", arg=editor_id)


def test_offline_prefixed_workers_and_value_callbacks(page, server):
    open_editors(page, server)
    assert page.evaluate("React.version") == os.environ.get("REACT_VERSION", "18.3.1")
    for editor_id in ("json-editor", "js-editor"):
        page.wait_for_function("""id => {
            const editor = monaco.editor.getEditors().find(
                editor => editor.getDomNode().closest('#' + id));
            return editor && monaco.editor.getModelMarkers({
                resource: editor.getModel().uri,
            }).length > 0;
        }""", arg=editor_id)
    assets = page.evaluate("""() => performance.getEntriesByType('resource')
        .map(entry => entry.name).filter(url => url.includes('monaco-'))""")
    assert assets and all("/editor/_dash-component-suites/monaco_dash_editor/" in url for url in assets)
    page.locator("#server-edit").click()
    expect(page.locator("#value-output")).to_have_text("RangeParameter(42)")
    page.wait_for_function(
        "() => monaco.editor.getModels().some(model => model.getValue() === 'RangeParameter(42)')"
    )
    focus_editor(page, "python-editor")
    page.keyboard.press("ControlOrMeta+End")
    page.keyboard.type(" # edit")
    expect(page.locator("#value-output")).to_have_text("RangeParameter(42) # edit")

    focus_editor(page, '{"index":1,"type":"script"}')
    page.keyboard.press("ControlOrMeta+End")
    page.keyboard.type(" dict")
    expect(page.locator("#dict-value-output")).to_contain_text(" dict")


def test_hover_updates_staleness_language_and_model_isolation(page, server):
    open_editors(page, server)
    visible_hover = page.locator("#python-editor .monaco-hover:visible")
    trigger_hover(page)
    expect(visible_hover).to_contain_text("Handles ranged parameters")
    expect(visible_hover).not_to_contain_text("SECOND EDITOR ONLY")
    page.keyboard.press("Escape")
    focus_editor(page, "python-editor")
    page.keyboard.press("ControlOrMeta+End")
    page.keyboard.type(" edit")
    expect(page.locator("#value-output")).to_contain_text(" edit")
    trigger_hover(page)
    expect(visible_hover).to_have_count(0)
    with page.expect_response(lambda response: (
        urlsplit(response.url).path.endswith("/_dash-update-component")
        and response.request.method == "POST"
        and response.request.post_data_json.get("output") == "python-editor.hoverData"
    )) as refreshed:
        page.locator("#refresh-hover").click()
    assert refreshed.value.status == 200
    refreshed.value.finished()
    # Let Dash commit the returned mapping before triggering a new hover.
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    trigger_hover(page)
    expect(visible_hover).to_contain_text("Handles ranged parameters")
    page.locator("#switch-language").click()
    page.wait_for_function("""() => monaco.editor.getModels().some(
        model => model.getLanguageId() === 'plaintext')""")
    trigger_hover(page)
    expect(visible_hover).to_contain_text("Handles ranged parameters")


def test_catalog_completions_are_local_and_insert_the_selected_symbol(page, server):
    open_editors(page, server)
    expect(page.locator("#completion-editor")).to_have_attribute("data-monaco-status", "ready")
    focus_editor(page, "completion-editor")
    page.evaluate("""() => {
        const editor = monaco.editor.getEditors().find(
            candidate => candidate.getDomNode().closest('#completion-editor'));
        editor.setPosition({lineNumber: 1, column: 8});
        editor.trigger('test', 'editor.action.triggerSuggest', {});
    }""")
    suggestion = page.locator(".suggest-widget .monaco-list-row").filter(
        has_text="RangeParameter"
    )
    expect(suggestion).to_be_visible()
    page.keyboard.press("Enter")
    page.wait_for_function("""() => {
        const editor = monaco.editor.getEditors().find(
            candidate => candidate.getDomNode().closest('#completion-editor'));
        return editor.getValue() === 'RangeParameter';
    }""")


def test_navigation_reveals_selects_highlights_and_rejects_stale_sources(page, server):
    open_editors(page, server)
    expect(page.locator("#navigation-editor")).to_have_attribute("data-monaco-status", "ready")
    with page.expect_response(lambda response: (
        urlsplit(response.url).path.endswith("/_dash-update-component")
        and response.request.method == "POST"
    )) as command:
        page.locator("#navigate-to-symbol").click()
    assert command.value.status == 200
    page.wait_for_function("""() => {
        const editor = monaco.editor.getEditors().find(
            candidate => candidate.getDomNode().closest('#navigation-editor'));
        return editor.getModel().getValueInRange(editor.getSelection()) === 'RangeParameter';
    }""")
    expect(page.locator("#navigation-editor .mde-navigation-highlight")).to_be_visible()

    page.locator("#stale-navigation").click()
    expect(page.locator("#navigation-editor")).to_have_attribute("data-monaco-status", "error")
    expect(page.locator("#navigation-editor [role=alert]")).to_contain_text(
        "does not match the current editor value"
    )
    page.locator("#navigate-to-symbol").click()
    expect(page.locator("#navigation-editor")).to_have_attribute("data-monaco-status", "ready")


def test_hidden_panel_and_repeated_unmount_release_models_and_providers(page, server):
    open_editors(page, server)
    expect(page.locator("#dynamic-editor")).to_have_attribute("data-monaco-status", "ready")
    baseline = page.evaluate("monaco.editor.getModels().length")
    page.evaluate("""() => {
        window.activeTestProviders = 0;
        const original = monaco.languages.registerHoverProvider;
        monaco.languages.registerHoverProvider = (...args) => {
            const registration = original(...args);
            if (args[0] !== 'python') return registration;
            activeTestProviders++;
            return {dispose() {activeTestProviders--; registration.dispose();}};
        };
    }""")
    for _ in range(3):
        page.locator("#toggle-mount").click()
        expect(page.locator("#dynamic-editor")).to_have_count(0)
        page.wait_for_function("count => monaco.editor.getModels().length === count", arg=baseline - 1)
        assert page.evaluate("activeTestProviders") == 0
        page.locator("#toggle-mount").click()
        expect(page.locator("#dynamic-editor")).to_have_attribute("data-monaco-status", "ready")
        page.wait_for_function("count => monaco.editor.getModels().length === count", arg=baseline)
        page.wait_for_function("activeTestProviders === 1")
    page.locator("#toggle-panel").click()
    page.wait_for_function("""() => {
        const editor = monaco.editor.getEditors().find(
            editor => editor.getDomNode().closest('#dynamic-editor'));
        return editor.getLayoutInfo().width > 100 && editor.getLayoutInfo().height > 100;
    }""")
    page.set_viewport_size({"width": 700, "height": 900})
    page.wait_for_function("""() => {
        const editor = monaco.editor.getEditors().find(
            editor => editor.getDomNode().closest('#dynamic-editor'));
        return editor.getLayoutInfo().width <= 700;
    }""")


def test_invalid_hover_mapping_reports_and_recovers(page, server):
    open_editors(page, server)
    page.locator("#bad-mapping").click()
    expect(page.locator("#python-editor")).to_have_attribute("data-monaco-status", "error")
    expect(page.locator("#python-editor [role=alert]")).to_contain_text("hoverData")
    page.wait_for_function(
        """() => JSON.parse(document.querySelector('#status-output').textContent)
            .python.error?.code === 'invalid_hover_data'"""
    )
    page.locator("#refresh-hover").click()
    expect(page.locator("#python-editor")).to_have_attribute("data-monaco-status", "ready")
    page.wait_for_function(
        "JSON.parse(document.querySelector('#status-output').textContent).python.error === null"
    )


def test_invalid_completion_data_reports_and_recovers(page, server):
    open_editors(page, server)
    page.locator("#bad-completion").click()
    expect(page.locator("#completion-editor")).to_have_attribute("data-monaco-status", "error")
    expect(page.locator("#completion-editor [role=alert]")).to_contain_text("completionData")
    page.locator("#restore-completion").click()
    expect(page.locator("#completion-editor")).to_have_attribute("data-monaco-status", "ready")
    expect(page.locator("#completion-editor [role=alert]")).to_have_count(0)


@pytest.mark.parametrize("asset,editor", [("runtime", "python-editor"), ("json-worker", "json-editor")])
def test_missing_assets_are_visible_and_reach_dash(page, server, asset, editor):
    page.context.route(
        f"**/monaco-{asset}.*.js",
        lambda route: route.abort(),
    )
    page.goto(server + "/editor/")
    expect(page.locator("#" + editor)).to_have_attribute("data-monaco-status", "error")
    expect(page.locator("#" + editor + " [role=alert]")).to_be_visible()
    language = "python" if editor == "python-editor" else "json"
    page.wait_for_function(
        """language => {
            const text = document.querySelector('#status-output').textContent;
            return text && JSON.parse(text)[language].status === 'error';
        }""", arg=language,
    )


def test_dmc_accordion_reopens_without_remount(page, server):
    if os.environ.get("MDE_DMC") != "1":
        pytest.skip("DMC 3 requires the React 19 matrix job")
    open_editors(page, server)
    control = page.get_by_role("button", name="Accordion editor")
    for _ in range(2):
        control.click()
        expect(page.locator("#accordion-editor")).to_have_attribute("data-monaco-status", "ready")
        page.wait_for_function("""() => {
            const editor = monaco.editor.getEditors().find(
                editor => editor.getDomNode().closest('#accordion-editor'));
            return editor.getLayoutInfo().width > 100 && editor.getLayoutInfo().height > 100;
        }""")
        control.click()
