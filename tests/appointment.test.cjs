const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const vm = require('node:vm');
const source = ts.transpileModule(fs.readFileSync('utils/appointment.ts', 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const sandbox = { exports: {} }; vm.runInNewContext(source, sandbox);
const { buildAppointmentNote } = sandbox.exports;
test('keeps user questions as questions, excluding generated clinical claims', () => {
  const note = buildAppointmentNote([{ role: 'user', content: 'Does metformin cause nausea?' }, { role: 'assistant', content: 'You have diabetes.', status: 'success' }]);
  assert.ok(note.includes('Does metformin cause nausea?'));
  assert.ok(!note.includes('You have diabetes.'));
  assert.ok(note.includes('not confirmed symptoms or diagnoses'));
});
test('deduplicates suggestions and excludes failed responses', () => {
  const note = buildAppointmentNote([{ role: 'assistant', content: 'Failed', status: 'error', metadata: { suggested_questions: ['Unsafe suggestion'] } }, { role: 'assistant', content: 'Answer', status: 'success', metadata: { suggested_questions: ['What should I ask?', 'What should I ask?'] } }]);
  assert.ok(!note.includes('Unsafe suggestion'));
  assert.equal(note.split('What should I ask?').length - 1, 1);
});
