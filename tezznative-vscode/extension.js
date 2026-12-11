const vscode = require('vscode');
const fs = require('fs');
const path = require('path');
const { execFile } = require('node:child_process');
const { LanguageClient, TransportKind } = require('vscode-languageclient/node');
const tcss = require('./tcss');

let client;
let startup;

function resolveServerPath(configuredPath) {
    if (configuredPath && configuredPath !== 'tezz_lsp') {
        return configuredPath;
    }

    const sdkRoot = process.env.TEZZ_SDK_ROOT;
    if (sdkRoot) {
        const binaryName = process.platform === 'win32' ? 'tezz_lsp.exe' : 'tezz_lsp';
        const sdkServer = path.join(sdkRoot, 'bin', binaryName);
        if (fs.existsSync(sdkServer)) {
            return sdkServer;
        }
    }

    return configuredPath || 'tezz_lsp';
}

function compilerPath(config) {
    const configured = config.get('compilerPath');
    if (configured) return configured;
    const binary = process.platform === 'win32' ? 'tezzc.exe' : 'tezzc';
    if (process.env.TEZZ_SDK_ROOT) {
        const installed = path.join(process.env.TEZZ_SDK_ROOT, 'bin', binary);
        if (fs.existsSync(installed)) return installed;
    }
    return binary;
}

function supportsCompilerServer(compiler) {
    return new Promise(resolve => {
        execFile(compiler, ['lsp', '--capabilities'], { windowsHide: true, timeout: 4000 },
            (error, stdout) => resolve(!error && stdout.trim() === 'tezz-lsp-v1'));
    });
}

async function startCompilerClient(context) {
    const config = vscode.workspace.getConfiguration('tezznative');
    const configuredServerPath = config.get('serverPath', 'tezz_lsp');
    const compiler = compilerPath(config);
    const output = vscode.window.createOutputChannel('TezzNative Language Server');
    context.subscriptions.push(output);
    const useCompiler = configuredServerPath === 'tezz_lsp' && await supportsCompilerServer(compiler);
    const serverOptions = {
        command: useCompiler ? compiler : resolveServerPath(configuredServerPath),
        args: useCompiler ? ['lsp'] : [],
        transport: TransportKind.stdio
    };

    const watchers = ['**/*.tn', '**/*.tng', '**/tezz.mod', '**/tezz.lock']
        .map(pattern => vscode.workspace.createFileSystemWatcher(pattern));
    context.subscriptions.push(...watchers);
    const clientOptions = {
        documentSelector: [{ scheme: 'file', language: 'tezznative' }],
        outputChannel: output,
        synchronize: { fileEvents: watchers }
    };

    client = new LanguageClient(
        'tezznativeLSP',
        'TezzNative Language Server',
        serverOptions,
        clientOptions
    );

    return client.start();
}

async function activate(context) {
    tcss.register(context, compilerPath);
    const start = () => {
        if (!startup) startup = startCompilerClient(context);
        return startup;
    };
    context.subscriptions.push(vscode.workspace.onDidOpenTextDocument(document => {
        if (document.languageId === 'tezznative' && !startup) {
            start().catch(error => console.error('TezzNative language server failed to start', error));
        }
    }));
    if (vscode.workspace.textDocuments.some(document => document.languageId === 'tezznative')) await start();
}

async function deactivate() {
    await client?.stop();
}

module.exports = {
    activate,
    deactivate
};
