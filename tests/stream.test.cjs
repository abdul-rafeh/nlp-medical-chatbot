const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const vm = require('node:vm');
function setup() {
  let connection;
  class EventSource {
    constructor(url, options) { this.options = options; this.listeners = {}; this.closed = false; connection = this; }
    addEventListener(name, fn) { this.listeners[name] = fn; }
    close() { this.closed = true; }
    emit(value) { this.listeners.message({ data: JSON.stringify(value) }); }
  }
  const code = ts.transpileModule(fs.readFileSync('services/api.ts', 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, esModuleInterop: true } }).outputText;
  const sandbox = { exports: {}, setTimeout, clearTimeout, require: name => {
    if (name === 'axios') return { create: () => ({ defaults: {} }) };
    if (name === 'react-native-sse') return EventSource;
    if (name === 'expo-file-system') return { File: class {} };
    if (name === 'expo/fetch') return { fetch: () => {} };
    throw new Error(name);
  } };
  vm.runInNewContext(code, sandbox);
  let done = 0, errors = 0, content = '';
  const cancel = sandbox.exports.predictStream({ text: 'Question', history: [] }, { onMetadata() {}, onContent: text => content += text, onDone: () => done++, onError: () => errors++ });
  return { get connection() { return connection; }, cancel, result: () => ({ done, errors, content }) };
}
test('completion closes stream and ignores duplicate or late messages', () => {
  const state = setup(); state.connection.emit({ type: 'content', content: 'Answer' }); state.connection.emit({ type: 'done' }); state.connection.emit({ type: 'content', content: 'Duplicate' });
  assert.equal(state.connection.closed, true); assert.deepEqual(state.result(), { done: 1, errors: 0, content: 'Answer' });
  assert.equal(state.connection.options.pollingInterval, 0);
});
test('cancellation ignores late results', () => {
  const state = setup(); state.cancel(); state.connection.emit({ type: 'done' }); assert.equal(state.result().done, 0);
});
test('backend generation errors fail once without committing success', () => {
  const state = setup(); state.connection.emit({ type: 'error', message: 'Failed' }); state.connection.emit({ type: 'done' }); state.connection.listeners.error(); assert.deepEqual(state.result(), { done: 0, errors: 1, content: '' });
});
