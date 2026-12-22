// Exercise the actual extension activation and target changes without a
// graphical VS Code installation. The two compiler probes use the real binary.
const assert = require('node:assert/strict');
const Module = require('node:module');
const path = require('node:path');
const extension = path.resolve(__dirname, '../../../../tezznative-vscode');
const schema = require(path.join(extension, 'package.json')).contributes.configuration.properties;
const config = Object.fromEntries(Object.entries(schema).map(([key, value]) =>
    [key.replace('tezznative.', ''), value.default]));
config.compilerPath = process.argv[2];
let changed;
const snapshots = [];
class Client {
    constructor(id, title, options) {
        this.options = options;
        assert.equal(options.command, config.compilerPath);
        assert.deepEqual(options.args, ['lsp']);
    }
    async start() { snapshots.push(this.options.options.env); }
    async restart() { await this.start(); }
    async stop() {}
}

const vscode = {
    workspace: {
        textDocuments: [{ languageId: 'tezznative' }],
        getConfiguration() { return { get(key) { return config[key]; } }; },
        createFileSystemWatcher() {},
        onDidOpenTextDocument() {},
        onDidChangeConfiguration(callback) { changed = callback; }
    },
    window: {
        createOutputChannel() { return {}; },
        showWarningMessage(text) { assert.fail(text); }
    }
};

const original = Module._load;
Module._load = function(specifier, ...args) {
    if (specifier === 'vscode') return vscode;
    if (specifier === 'vscode-languageclient/node') return { LanguageClient: Client, TransportKind: { stdio: 0 } };
    if (specifier === './tcss') return { register() {} };
    return original.call(this, specifier, ...args);
};
const app = require(path.join(extension, 'extension.js'));
Module._load = original;

async function main() {
    await app.activate({ subscriptions: [] });
    assert.equal(snapshots[0].TEZZ_EDITOR_TARGET, 'native');
    config.target = 'tezzos-x86_64';
    config.providers = ['threads', 'package'];
    config.rights = [];
    config.serviceVersion = '1.0';
    config.role = 'service';
    changed({ affectsConfiguration: name => name === 'tezznative.target' });
    await app.deactivate();
    assert.equal(snapshots.length, 2);
    const env = snapshots[1];
    assert.equal(env.TEZZ_EDITOR_TARGET, 'tezzos-x86_64');
    assert.equal(env.TEZZ_EDITOR_SERVICES, '1.0');
    assert.equal(env.TEZZ_EDITOR_PROVIDERS, 'threads,package');
    assert.equal(env.TEZZ_EDITOR_RIGHTS, 'none');
    assert.equal(env.TEZZ_EDITOR_ROLE, 'service');
    assert.equal(env.TEZZ_SDK_ROOT, process.env.TEZZ_SDK_ROOT);
    console.log('PASS extension activation and profile switch with simulated VS Code client');
}

main().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
