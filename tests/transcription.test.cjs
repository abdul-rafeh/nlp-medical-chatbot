const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const vm = require('node:vm');
function setup(size = 200) {
  let request;
  const bytes = new Uint8Array(size);
  class File { constructor() { this.size = size; this.type = 'audio/x-m4a'; } async bytes() { return bytes; } }
  const code = ts.transpileModule(fs.readFileSync('services/api.ts', 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, esModuleInterop: true } }).outputText;
  const sandbox = { exports: {}, setTimeout, clearTimeout, require: name => {
    if (name === 'axios') return { create: () => ({ defaults: {} }) };
    if (name === 'react-native-sse') return class {};
    if (name === 'expo-file-system') return { File };
    if (name === 'expo/fetch') return { fetch: async (url, options) => { request = options; return { ok: true, json: async () => ({ text: 'Test question' }) }; } };
    throw new Error(name);
  } };
  vm.runInNewContext(code, sandbox);
  return { transcribe: sandbox.exports.transcribeAudio, getRequest: () => request, bytes };
}
test('sends raw bytes so Expo cannot overwrite the audio MIME type', async () => {
  const state = setup(); const signal = new AbortController().signal;
  assert.equal(await state.transcribe('file:///recording.m4a', signal), 'Test question');
  const request = state.getRequest();
  assert.equal(request.body, state.bytes);
  assert.equal(request.headers['Content-Type'], 'audio/mp4');
  assert.equal(request.signal, signal);
});
test('rejects an empty recording before uploading', async () => {
  const state = setup(0);
  await assert.rejects(() => state.transcribe('file:///empty.m4a', new AbortController().signal), /empty or too short/);
  assert.equal(state.getRequest(), undefined);
});
