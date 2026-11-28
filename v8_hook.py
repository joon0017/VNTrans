"""Read completed V8 UTF-16 buffers, without assuming a tagged-string layout.

Interceptor and readUtf16String: https://frida.re/docs/javascript-api/
WriteToFlat(String source, uint16_t* sink, int start, int end) is static.
Only the output buffer is read, after the original function has returned.
"""

SCRIPT = r"""
const pending = new Map();
const published = new Map();
const streams = new Set();
let installed = 0;
for (const module of Process.enumerateModules()) {
    if (!['nw.dll', 'node.dll'].includes(module.name.toLowerCase())) continue;
    for (const symbol of module.enumerateExports()) {
        if (symbol.type !== 'function' ||
            !symbol.name.startsWith('??$WriteToFlat@G@String@internal@v8@@SAXV')) continue;
        Interceptor.attach(symbol.address, {
            onEnter(args) {
                this.output = args[1];
                this.length = args[3].toInt32() - args[2].toInt32();
                this.stream = module.name + ':utf16:' + this.returnAddress;
            },
            onLeave() {
                if (this.length < 1 || this.length > 6000) return;
                try {
                    const text = this.output.readUtf16String(this.length);
                    if (!/[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]/.test(text)) return;
                    if (!streams.has(this.stream) && streams.size >= 128) return;
                    streams.add(this.stream);
                    // A dialogue page can be drawn one line at a time through
                    // the same call site. Retain ordered unique lines per batch,
                    // rather than overwriting each line with the last one.
                    let lines = pending.get(this.stream);
                    if (lines === undefined) {
                        lines = [];
                        pending.set(this.stream, lines);
                    }
                    if (lines.includes(text)) return;
                    // Replace character-by-character prefixes with the complete
                    // buffer, and prefer a complete multiline buffer when seen.
                    const parts = text.split('\n');
                    const replaced = [];
                    for (let i = 0; i < lines.length; i++) {
                        if (lines[i].startsWith(text) || lines[i].split('\n').includes(text)) return;
                        if (text.startsWith(lines[i]) || parts.includes(lines[i])) {
                            replaced.push(i);
                        }
                    }
                    if (replaced.length > 0) {
                        lines[replaced[0]] = text;
                        for (let i = replaced.length - 1; i > 0; i--) lines.splice(replaced[i], 1);
                        return;
                    }
                    if (lines.length < 64 && lines.reduce((n, s) => n + s.length, 0) + text.length <= 12000) {
                        lines.push(text);
                    }
                } catch (_) { /* A completed buffer may no longer be readable. */ }
            }
        });
        installed++;
    }
}
setInterval(() => {
    if (pending.size === 0) return;
    const texts = [];
    for (const [stream, lines] of pending) {
        const text = lines.join('\n');
        if (published.get(stream) === text) continue;
        published.set(stream, text);
        texts.push({stream: stream, text: text});
    }
    pending.clear();
    if (texts.length > 0) send({texts: texts});
}, 120);
rpc.exports = { count() { return installed; } };
"""
