const vscode = require('vscode');
const fs = require('node:fs');
const files = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const { execFile } = require('node:child_process');
const data = require('./tcss-data.json');

const LIMIT = 1024 * 1024;
const CSS = { language: 'tezzcss' };
const TEZZ = { language: 'tezznative', scheme: 'file' };

function mask(source) {
    return source.replace(/\/\*[\s\S]*?(?:\*\/|$)|"(?:\\[\s\S]|[^"\\])*"|\x27(?:\\[\s\S]|[^\x27\\])*\x27/g,
        match => match.replace(/[^\r\n]/g, ' '));
}

function blocks(source, end = source.length) {
    const masked = mask(source);
    const stack = [];
    const sections = [];
    let start = 0;
    for (let i = 0; i < end; i++) {
        if (masked[i] === '{') {
            const header = masked.slice(start, i);
            const label = header.trim();
            const block = { label, start: start + header.indexOf(label), body: i + 1, end: i + 1 };
            stack.push(block);
            sections.push(block);
            start = i + 1;
        } else if (masked[i] === '}') {
            const block = stack.pop();
            if (block) block.end = i;
            start = i + 1;
        } else if (masked[i] === ';') {
            start = i + 1;
        }
    }
    for (const block of stack) block.end = end;
    return { masked, sections, current: stack.at(-1), start };
}

function tokens(source) {
    const { masked, sections } = blocks(source);
    const definitions = [];
    for (const block of sections) {
        if (block.label !== '@tokens') continue;
        const body = masked.slice(block.body, block.end);
        for (const match of body.matchAll(/(--[a-zA-Z_][\w-]*)\s*:/g))
            definitions.push({ name: match[1], offset: block.body + match.index });
    }
    return definitions;
}

function offer(document, position, names, kind, suffix = '') {
    const range = document.getWordRangeAtPosition(position, /(?:--|@)?[a-zA-Z_][\w-]*/);
    return [...new Set(names)].map(name => {
        const item = new vscode.CompletionItem(name, kind);
        if (range) item.range = range;
        item.insertText = name + suffix;
        return item;
    });
}

function completions(document, position) {
    const offset = document.offsetAt(position);
    const source = document.getText();
    if (source.length > LIMIT) return [];
    const { masked, current, start } = blocks(source, offset);
    const fragment = masked.slice(start, offset);
    const reference = fragment.match(/var\(\s*(?:--)?[\w-]*$/);
    if (reference) {
        const builtin = /^\s*@design\s*;/.test(masked) ? data.designTokens : [];
        return offer(document, position, [...tokens(source).map(token => token.name), ...builtin], vscode.CompletionItemKind.Variable);
    }
    if (/^\s*@theme\s+\w*$/.test(fragment))
        return offer(document, position, ['light', 'dark', 'contrast'], vscode.CompletionItemKind.EnumMember);
    if (/^\s*@motion\s+\w*$/.test(fragment))
        return offer(document, position, ['normal', 'reduce'], vscode.CompletionItemKind.EnumMember);
    if (/^\s*@media\s*\(\s*[\w-]*$/.test(fragment))
        return offer(document, position, ['min-width', 'max-width'], vscode.CompletionItemKind.Property);
    if (!current || (current.label.startsWith('@') && current.label !== '@tokens'))
        return offer(document, position, data.directives, vscode.CompletionItemKind.Keyword);
    if (current.label === '@tokens') return [];
    const property = fragment.match(/^\s*([\w-]+)\s*:/)?.[1];
    if (property)
        return offer(document, position, data.values[property] || [], vscode.CompletionItemKind.EnumMember);
    const existingColon = /^\s*:/.test(masked.slice(document.offsetAt(document.getWordRangeAtPosition(position, /[\w-]+/)?.end || position)));
    return offer(document, position, data.properties, vscode.CompletionItemKind.Property, existingColon ? '' : ': ');
}

function definition(document, position) {
    const range = document.getWordRangeAtPosition(position, /--[a-zA-Z_][\w-]*/);
    if (!range || document.getText().length > LIMIT) return [];
    return tokens(document.getText()).filter(token => token.name === document.getText(range))
        .map(token => new vscode.Location(document.uri, document.positionAt(token.offset)));
}

function symbols(document) {
    const source = document.getText();
    if (source.length > LIMIT) return [];
    return blocks(source).sections.filter(block => block.label)
        .map(block => {
            const start = document.positionAt(block.start);
            const last = document.positionAt(block.start + block.label.length);
            return new vscode.DocumentSymbol(block.label, '',
                block.label.startsWith('@') ? vscode.SymbolKind.Namespace : vscode.SymbolKind.Class,
                new vscode.Range(start, document.positionAt(Math.min(block.end + 1, source.length))),
                new vscode.Range(start, last));
        });
}

function stylesheetFromTezz(document, position) {
    const line = document.lineAt(position).text;
    for (const match of line.matchAll(/"([^"\r\n]+\.tcss)"/g)) {
        if (position.character <= match.index || position.character >= match.index + match[0].length) continue;
        const source = document.uri.fsPath;
        const folder = vscode.workspace.getWorkspaceFolder(document.uri)?.uri.fsPath;
        return [...new Set([path.resolve(path.dirname(source), match[1]), ...(folder ? [path.resolve(folder, match[1])] : [])])]
            .filter(file => fs.statSync(file, { throwIfNoEntry: false })?.isFile())
            .map(file => new vscode.Location(vscode.Uri.file(file), new vscode.Position(0, 0)));
    }
    return [];
}

function installedChecker(compiler) {
    const candidates = new Set();
    if (process.env.TEZZ_SDK_ROOT) candidates.add(path.resolve(process.env.TEZZ_SDK_ROOT));
    const executable = path.isAbsolute(compiler) || compiler.includes(path.sep) ? path.resolve(compiler) :
        (process.env.PATH || '').split(path.delimiter).filter(Boolean).map(dir => path.resolve(dir, compiler))
            .find(file => fs.existsSync(file));
    if (executable) {
        let parent = path.dirname(executable);
        for (let i = 0; i < 4; i++) {
            candidates.add(parent);
            parent = path.dirname(parent);
        }
    }
    for (const root of candidates) {
        for (const layout of ['tools', path.join('TEZZ', 'tools')]) {
            const file = path.join(root, layout, 'lib', 'tezz_tcss.tn');
            if (fs.existsSync(file)) return { root, file };
        }
    }
}

function check(compiler, checker, snapshot, signal) {
    return files.mkdtemp(path.join(os.tmpdir(), 'tezz-tcss-')).then(async directory => {
        const input = path.join(directory, 'document.tcss');
        try {
            await files.writeFile(input, snapshot, 'utf8');
            if (signal.aborted) return undefined;
            return await new Promise(resolve => {
                execFile(compiler, ['run', checker.file, '--bc', '--', '--report', input], {
                    env: { ...process.env, TEZZ_SDK_ROOT: checker.root },
                    cwd: directory, windowsHide: true, timeout: 8000, maxBuffer: 256 * 1024, signal
                }, (_error, stdout) => {
                    const match = stdout.match(/^TCSS\s+(-?\d+)\s+(-?\d+)\s+\d+\s+\d+\s*$/m);
                    resolve(match ? { status: Number(match[1]), offset: Number(match[2]) } : undefined);
                });
            });
        } finally {
            await files.unlink(input).catch(error => { if (error.code !== 'ENOENT') throw error; });
            await files.rmdir(directory);
        }
    });
}

function register(context, compilerPath) {
    const diagnostics = vscode.languages.createDiagnosticCollection('TezzNative TCSS');
    const jobs = new Map();

    function cancel(key) {
        const job = jobs.get(key);
        if (job) {
            clearTimeout(job.timer);
            job.abort.abort();
            jobs.delete(key);
        }
    }

    function schedule(document) {
        if (document.languageId !== 'tezzcss') return;
        const key = document.uri.toString();
        cancel(key);
        const abort = new AbortController();
        const job = { abort, timer: setTimeout(async () => {
            try {
                const compiler = compilerPath(vscode.workspace.getConfiguration('tezznative', document.uri));
                const checker = installedChecker(compiler);
                if (!checker) {
                    diagnostics.delete(document.uri);
                    return;
                }
                const snapshot = document.getText();
                const bytes = Buffer.from(snapshot);
                const result = bytes.length > LIMIT ? { status: -3, offset: 0 } :
                    await check(compiler, checker, snapshot, abort.signal);
                if (jobs.get(key) !== job) return;
                if (!result || !result.status) {
                    diagnostics.delete(document.uri);
                    return;
                }
                let offset = Math.min(Math.max(result.offset, 0), bytes.length);
                while (offset > 0 && (bytes[offset] & 0xc0) === 0x80) offset--;
                const index = bytes.subarray(0, offset).toString('utf8').length;
                const from = document.positionAt(index);
                const to = document.positionAt(index + (snapshot.codePointAt(index) > 0xffff ? 2 : 1));
                const error = new vscode.Diagnostic(new vscode.Range(from, to),
                    result.status === -2 ? 'Invalid TCSS declaration or rule.' :
                        'The stylesheet could not be read or exceeds the 1 MiB parser limit.');
                error.source = 'tezz-tcss';
                diagnostics.set(document.uri, [error]);
            } catch {
                if (jobs.get(key) === job) diagnostics.delete(document.uri);
            } finally {
                if (jobs.get(key) === job) jobs.delete(key);
            }
        }, 250) };
        jobs.set(key, job);
    }

    context.subscriptions.push(diagnostics,
        vscode.workspace.onDidOpenTextDocument(schedule),
        vscode.workspace.onDidChangeTextDocument(event => schedule(event.document)),
        vscode.workspace.onDidCloseTextDocument(document => {
            cancel(document.uri.toString());
            diagnostics.delete(document.uri);
        }),
        vscode.workspace.onDidChangeConfiguration(event => {
            if (event.affectsConfiguration('tezznative.compilerPath')) vscode.workspace.textDocuments.forEach(schedule);
        }),
        vscode.languages.registerCompletionItemProvider(CSS, { provideCompletionItems: completions }, '@', ':', '-'),
        vscode.languages.registerDefinitionProvider(CSS, { provideDefinition: definition }),
        vscode.languages.registerDefinitionProvider(TEZZ, { provideDefinition: stylesheetFromTezz }),
        vscode.languages.registerDocumentSymbolProvider(CSS, { provideDocumentSymbols: symbols }),
        { dispose: () => { for (const key of jobs.keys()) cancel(key); } });
    vscode.workspace.textDocuments.forEach(schedule);
}

module.exports = { register };
