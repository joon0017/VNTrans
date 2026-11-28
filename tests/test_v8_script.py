"""Exercise the actual injected JavaScript using mock native callback inputs."""
import json
import shutil
import subprocess
import unittest

from v8_hook import SCRIPT


@unittest.skipUnless(shutil.which("node"), "Node is needed to test the injected JavaScript")
class V8ScriptTests(unittest.TestCase):
    def test_reads_completed_buffer_and_suppresses_redraws(self):
        harness = r"""
const assert = require('assert');
const vm = require('vm');
let hook, flush;
const messages = [];
const sandbox = {
  Process: {enumerateModules: () => [{name: 'nw.dll', enumerateExports: () => [
    {type: 'function', name: '??$WriteToFlat@G@String@internal@v8@@SAXV012@PEAGHH@Z', address: 1}
  ]}]},
  Interceptor: {attach: (address, callbacks) => {hook = callbacks;}},
  setInterval: callback => {flush = callback;},
  send: value => messages.push(value), rpc: {exports: {}}
};
vm.runInNewContext(SOURCE, sandbox);
assert.strictEqual(sandbox.rpc.exports.count(), 1);
function draw(text) {
  let completed = false;
  const call = {returnAddress: '0x1234'};
  const args = [new Proxy({}, {get() {throw Error('V8 source object must never be read');}}),
    {readUtf16String(n) {assert(completed); assert.strictEqual(n, text.length); return text;}},
    {toInt32: () => 3}, {toInt32: () => 3 + text.length}];
  hook.onEnter.call(call, args);
  completed = true;
  hook.onLeave.call(call);
}
draw('\u3053\u3093\u306b\u3061\u306f\u3002');
flush();
assert.strictEqual(messages.length, 1);
assert.strictEqual(messages[0].texts[0].text, '\u3053\u3093\u306b\u3061\u306f\u3002');
for (let i = 0; i < 100; ++i) draw('\u3053\u3093\u306b\u3061\u306f\u3002');
flush();
assert.strictEqual(messages.length, 1, '100 redraws must not emit more text');
for (let i = 0; i < 10; ++i) {
  draw('\u5225\u306e\u6587\u5b57\u5217');
  draw('\u3053\u3093\u306b\u3061\u306f\u3002');
  flush();
}
assert.strictEqual(messages.length, 2, 'Repeated multiline redraws must emit one complete page');
assert.strictEqual(messages[1].texts[0].text, '\u5225\u306e\u6587\u5b57\u5217\n\u3053\u3093\u306b\u3061\u306f\u3002');
draw('\u306f\u3044\u306f\u3044');
flush();
assert.strictEqual(messages[2].texts[0].text, '\u306f\u3044\u306f\u3044');
const page = ['\u6700\u521d\u306e\u884c', '\u4e8c\u884c\u76ee', '\u6700\u5f8c\u306e\u884c'];
page.forEach(draw);
flush();
assert.strictEqual(messages[3].texts[0].text, page.join('\n'), 'All three dialogue lines must survive');
for (let i = 0; i < 100; ++i) {page.forEach(draw); flush();}
assert.strictEqual(messages.length, 4, 'Redrawing all dialogue lines must not repeat them');
draw('\u6b21\u306e\u30da\u30fc\u30b8');
flush();
assert.strictEqual(messages[4].texts[0].text, '\u6b21\u306e\u30da\u30fc\u30b8', 'New pages must not retain the preceding page');
draw('\u3053\u3093');
draw('\u3053\u3093\u306b\u3061\u306f\u3002');
flush();
assert.strictEqual(messages[5].texts[0].text, '\u3053\u3093\u306b\u3061\u306f\u3002', 'Partial prefixes must not become extra lines');
page.forEach(draw);
draw(page.join('\n'));
flush();
assert.strictEqual(messages[6].texts[0].text, page.join('\n'), 'A complete buffer must replace the separate lines without duplicating them');
"""
        code = "const SOURCE = " + json.dumps(SCRIPT) + ";\n" + harness
        result = subprocess.run([shutil.which("node"), "-"], input=code, text=True,
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
