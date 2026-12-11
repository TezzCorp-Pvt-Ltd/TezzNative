const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const vscode = require('vscode');

async function waitFor(read, test) {
    const deadline = Date.now() + 12000;
    let result;
    while (Date.now() < deadline) {
        result = await read();
        if (test(result)) return result;
        await new Promise(resolve => setTimeout(resolve, 150));
    }
    throw new Error('Timed out waiting for TezzNative language service: ' + JSON.stringify(result));
}

function hoverText(hovers) {
    return hovers.flatMap(hover => hover.contents)
        .map(item => typeof item === 'string' ? item : item.value).join('\n');
}

async function run() {
    const extension = vscode.extensions.getExtension('TezzCorpPvtLtd.tezznative-vscode');
    assert.ok(extension, 'Install the VSIX into the VS Code test profile first');
    assert.equal(extension.packageJSON.version, '2.2.0');
    const root = vscode.workspace.workspaceFolders[0].uri.fsPath;
    assert.match(extension.extensionPath, /tezzcorp.*tezznative-vscode-2\.2\.0/i);
    await fs.mkdir(path.join(root, 'lib'), { recursive: true });
    const helper = vscode.Uri.file(path.join(root, 'lib', 'helper.tn'));
    const file = vscode.Uri.file(path.join(root, 'app.tn'));
    await fs.writeFile(helper.fsPath, 'fn twice(n:int) -> int:\n  ret n * 2\n');
    const source = [
        'import "./lib/helper.tn"', '',
        'fn main() -> int:', '  let count = 7', '  let spare = 0',
        '  ret helper.twice(count)', ''
    ].join('\n');
    await fs.writeFile(file.fsPath, source);
    const api = await vscode.workspace.openTextDocument(file);
    const dependency = await vscode.workspace.openTextDocument(helper);
    await vscode.window.showTextDocument(api);
    await extension.activate();
    const member = new vscode.Position(5, 15);
    const local = new vscode.Position(5, 21);
    const completion = await waitFor(
        () => vscode.commands.executeCommand('vscode.executeCompletionItemProvider', file, member),
        value => value?.items.some(item => item.label === 'twice'));
    assert.ok(completion.items.some(item => item.label === 'twice' && item.detail.includes('n: i64')));
    assert.ok(!completion.items.some(item => item.label === 'count'));
    const locals = await vscode.commands.executeCommand('vscode.executeCompletionItemProvider', file, local);
    assert.ok(locals.items.some(item => item.label === 'count' && item.detail === 'count: i64'));
    const hover = await vscode.commands.executeCommand('vscode.executeHoverProvider', file, member);
    assert.match(hoverText(hover), /fn twice\(n: i64\) -> i64/);
    const targets = await vscode.commands.executeCommand('vscode.executeDefinitionProvider', file, member);
    assert.equal(targets[0].uri.fsPath, helper.fsPath);
    assert.equal(targets[0].range.start.character, 3);
    const variable = await vscode.commands.executeCommand('vscode.executeDefinitionProvider', file, local);
    assert.equal(variable[0].uri.fsPath, file.fsPath);
    assert.deepEqual([variable[0].range.start.line, variable[0].range.start.character], [3, 6]);

    async function replace(document, text) {
        const edit = new vscode.WorkspaceEdit();
        edit.replace(document.uri, new vscode.Range(document.positionAt(0), document.positionAt(document.getText().length)), text);
        assert.ok(await vscode.workspace.applyEdit(edit));
    }
    await replace(dependency, dependency.getText().replace('twice', 'triple'));
    await waitFor(() => vscode.languages.getDiagnostics(file),
        diagnostics => diagnostics.some(item => item.source === 'tezzc' && item.message.includes("unknown function 'twice'")));
    await replace(api, source.replace('twice', 'triple'));
    await waitFor(() => vscode.languages.getDiagnostics(file),
        diagnostics => !diagnostics.some(item => item.source === 'tezzc'));
    const updated = await vscode.commands.executeCommand('vscode.executeHoverProvider', file, member);
    assert.match(hoverText(updated), /fn triple/);
    assert.equal((await fs.readFile(helper.fsPath, 'utf8')).includes('twice'), true);

    const objectSource = [
        'class Box:', '  value:int', '  fn get(self:*Box) -> int:', '    ret self.value', '',
        'fn main() -> int:', '  let box = Box{value: 3}', '  ret box.get() + box.value', ''
    ].join('\n');
    await replace(api, objectSource);
    const method = new vscode.Position(7, 11);
    const methods = await waitFor(
        () => vscode.commands.executeCommand('vscode.executeCompletionItemProvider', file, method),
        value => value?.items.some(item => item.label === 'get'));
    assert.ok(methods.items.some(item => item.label === 'get'));
    const methodDefinition = await vscode.commands.executeCommand('vscode.executeDefinitionProvider', file, method);
    assert.deepEqual([methodDefinition[0].range.start.line, methodDefinition[0].range.start.character], [2, 5]);
    const fields = await vscode.commands.executeCommand('vscode.executeDefinitionProvider', file, new vscode.Position(7, 23));
    assert.deepEqual([fields[0].range.start.line, fields[0].range.start.character], [1, 2]);

    const invalid = '  let broken = len("😀") + helper.unknown(1)';
    await replace(api, [source.split('\n')[0], '', 'fn main() -> int:', invalid, '  ret 0', ''].join('\n'));
    const errors = await waitFor(() => vscode.languages.getDiagnostics(file),
        values => values.some(item => item.message.includes("unknown function 'unknown'")));
    const error = errors.find(item => item.message.includes("unknown function 'unknown'"));
    assert.deepEqual([error.range.start.line, error.range.start.character], [3, invalid.indexOf('unknown')]);

    await replace(api, source.replace('helper.twice(count)', 'helper.') + 'fn unfinished(');
    const recovery = await waitFor(
        () => vscode.commands.executeCommand('vscode.executeCompletionItemProvider', file, new vscode.Position(5, 13)),
        value => value?.items.some(item => item.label === 'triple'));
    assert.ok(recovery.items.some(item => item.label === 'triple'));
    const theme = vscode.Uri.file(path.join(root, 'theme.tcss'));
    const valid = '@tokens { --accent: #00abcd; }\n.panel { display: grid; color: var(--accent); }\n';
    await fs.writeFile(theme.fsPath, valid);
    const stylesheet = await vscode.workspace.openTextDocument(theme);
    assert.equal(stylesheet.languageId, 'tezzcss');
    await vscode.window.showTextDocument(stylesheet);
    const values = await vscode.commands.executeCommand('vscode.executeCompletionItemProvider', theme,
        new vscode.Position(1, '.panel { display: gr'.length));
    assert.ok(values.items.some(item => item.label === 'grid'));
    assert.ok(values.items.some(item => item.label === 'flex'));
    const definitions = await vscode.commands.executeCommand('vscode.executeDefinitionProvider', theme,
        new vscode.Position(1, valid.split('\n')[1].indexOf('--accent') + 3));
    assert.equal(definitions[0].uri.fsPath, theme.fsPath);
    assert.equal(definitions[0].range.start.line, 0);
    const outline = await vscode.commands.executeCommand('vscode.executeDocumentSymbolProvider', theme);
    assert.ok(outline.some(rule => rule.name === '.panel'));
    await replace(api, 'fn main() -> int:\n  say "theme.tcss"\n  ret 0\n');
    const links = await vscode.commands.executeCommand('vscode.executeDefinitionProvider', file, new vscode.Position(1, 11));
    assert.ok(links.some(link => link.uri?.fsPath === theme.fsPath));
    const badRule = '/* 😀 */ .panel { invalid-property: grid; }';
    await replace(stylesheet, badRule);
    const cssErrors = await waitFor(() => vscode.languages.getDiagnostics(theme),
        values => values.some(item => item.source === 'tezz-tcss'));
    assert.equal(cssErrors[0].range.start.character, badRule.indexOf('grid'));
    await replace(stylesheet, valid);
    await waitFor(() => vscode.languages.getDiagnostics(theme), values => !values.length);
    await fs.writeFile(path.join(root, 'phase6-result.txt'), 'PASS installed VSIX semantic LSP and TCSS tooling\n');
}

module.exports = { run };
