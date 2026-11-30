const vscode = require('vscode');
const fs = require('fs');
const path = require('path');
const { LanguageClient, TransportKind } = require('vscode-languageclient/node');

let client;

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

function activate(context) {
    console.log('TezzNative language support extension is now active!');

    const configuredServerPath = vscode.workspace.getConfiguration('tezznative').get('serverPath', 'tezz_lsp');
    const serverPath = resolveServerPath(configuredServerPath);
    const serverOptions = {
        run: { command: serverPath, args: [], transport: TransportKind.stdio },
        debug: { command: serverPath, args: [], transport: TransportKind.stdio }
    };

    const clientOptions = {
        documentSelector: [{ scheme: 'file', language: 'tezznative' }],
        synchronize: {
            fileEvents: [
                vscode.workspace.createFileSystemWatcher('**/*.tn'),
                vscode.workspace.createFileSystemWatcher('**/*.tnx')
            ]
        }
    };

    client = new LanguageClient(
        'tezznativeLSP',
        'TezzNative Language Server',
        serverOptions,
        clientOptions
    );

    client.start();
}

function deactivate() {
    if (!client) {
        return undefined;
    }
    return client.stop();
}

module.exports = {
    activate,
    deactivate
};
