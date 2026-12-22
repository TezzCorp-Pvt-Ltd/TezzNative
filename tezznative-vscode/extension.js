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

function responds(compiler, args, expected) {
    return new Promise(resolve => {
        execFile(compiler, args, { windowsHide: true, timeout: 4000 },
            (error, stdout) => resolve(!error && stdout.trim() === expected));
    });
}

async function profileEnvironment(server) {
    const config = vscode.workspace.getConfiguration('tezznative');
    const target = config.get('target', 'native');
    const env = { ...process.env, TEZZ_EDITOR_TARGET: target };
    if (target === 'native') return env;
    const supported = await responds(server.command, [...server.args, '--profile-capabilities'],
        'tezzos-x86_64 services=1.0,1.1');
    if (!supported) {
        vscode.window.showWarningMessage('TEZX checks are unavailable. Choose a T10 compiler in TezzNative settings.');
    }
    env.TEZZ_EDITOR_SERVICES = config.get('serviceVersion', '1.1');
    env.TEZZ_EDITOR_PROVIDERS = config.get('providers', ['threads', 'async']).join(',') || 'none';
    env.TEZZ_EDITOR_RIGHTS = config.get('rights', ['console']).join(',') || 'none';
    env.TEZZ_EDITOR_ROLE = config.get('role', 'app');
    return env;
}

async function startCompilerClient(context) {
    const config = vscode.workspace.getConfiguration('tezznative');
    const configuredServerPath = config.get('serverPath', 'tezz_lsp');
    const compiler = compilerPath(config);
    const output = vscode.window.createOutputChannel('TezzNative Language Server');
    context.subscriptions.push(output);
    const useCompiler = configuredServerPath === 'tezz_lsp' &&
        await responds(compiler, ['lsp', '--capabilities'], 'tezz-lsp-v1');
    const serverOptions = {
        command: useCompiler ? compiler : resolveServerPath(configuredServerPath),
        args: useCompiler ? ['lsp'] : [],
        transport: TransportKind.stdio
    };
    serverOptions.options = { env: await profileEnvironment(serverOptions) };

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

    const profileKeys = ['target', 'serviceVersion', 'providers', 'rights', 'role'];
    context.subscriptions.push(vscode.workspace.onDidChangeConfiguration(event => {
        if (!profileKeys.some(key => event.affectsConfiguration('tezznative.' + key))) return;
        startup = startup.then(async () => {
            serverOptions.options.env = await profileEnvironment(serverOptions);
            await client.restart();
        }).catch(error => console.error('TezzNative target update failed', error));
    }));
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
    await startup?.catch(() => {});
    await client?.stop();
}

module.exports = {
    activate,
    deactivate
};
