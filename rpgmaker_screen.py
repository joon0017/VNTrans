"""Temporary in-memory RPG Maker draw tracking. Never writes game files."""
import json
from text_cleanup import UNOFFICIAL_LABEL_PATTERN


# Runs in the game's existing JavaScript context. It observes completed bitmap
# draws, canvas clears and the live scene tree instead of message source strings.
GAME_SCRIPT = r"""(() => {
try {
    const hideUnofficial = false;
    const labelPattern = new RegExp(__VNTRANS_LABEL_PATTERN__, 'gi');
    const cleanLabel = text => String(text).replace(labelPattern, '');
    if (typeof Bitmap !== 'function' || typeof SceneManager === 'undefined') {
        return JSON.stringify({supported: false});
    }
    const key = '__VNTransVisibleTextV1';
    let state = globalThis[key];
    if (!state) {
        const bitmaps = new WeakMap();
        const patches = [];
        let active = true;
        state = {expires: Date.now() + 3000, hideUnofficial};
        const patch = (name, observe) => {
            const original = Bitmap.prototype[name];
            if (typeof original !== 'function') return;
            const wrapped = function(...args) {
                if (active && name === 'drawText' && state.hideUnofficial && typeof args[0] === 'string') {
                    args[0] = cleanLabel(args[0]);
                }
                const result = original.apply(this, args);
                if (active) {
                    // The opt-in label filter affects draw arguments only.
                    try {observe(this, args);} catch (_) {}
                }
                return result;
            };
            Bitmap.prototype[name] = wrapped;
            patches.push({owner: Bitmap.prototype, name, original, wrapped});
        };
        state.dispose = () => {
            if (!active) return;
            active = false;
            for (const p of patches) {
                if (p.owner[p.name] === p.wrapped) p.owner[p.name] = p.original;
            }
            clearInterval(state.timer);
            if (globalThis[key] === state) delete globalThis[key];
        };
        // Filter a complete, already-converted display string before the
        // message renderer breaks it into individual typed characters.
        if (typeof Window_Base === 'function') {
            const owner = Window_Base.prototype, name = 'convertEscapeCharacters';
            const original = owner[name];
            if (typeof original === 'function') {
                const wrapped = function(...args) {
                    const result = original.apply(this, args);
                    return active && state.hideUnofficial && typeof result === 'string' ? cleanLabel(result) : result;
                };
                owner[name] = wrapped;
                patches.push({owner, name, original, wrapped});
            }
        }
        patch('clearRect', (bitmap, a) => {
            const [x, y, width, height] = a;
            const runs = bitmaps.get(bitmap);
            if (runs) bitmaps.set(bitmap, runs.filter(r =>
                r.x + r.width <= x || r.x >= x + width || r.y + r.height <= y || r.y >= y + height));
        });
        patch('drawText', (bitmap, a) => {
            const text = String(a[0] == null ? '' : a[0]);
            if (!text || text.length > 12000) return;
            let x = Number(a[1]) || 0, y = Number(a[2]) || 0;
            const maxWidth = Number(a[3]) || bitmap.width;
            const height = Number(a[4]) || bitmap.fontSize || 36;
            const width = Math.min(bitmap.measureTextWidth(text), maxWidth);
            if (a[5] === 'center') x += (maxWidth - width) / 2;
            if (a[5] === 'right') x += maxWidth - width;
            if (x + width <= 0 || y + height <= 0 || x >= bitmap.width || y >= bitmap.height) return;
            let runs = bitmaps.get(bitmap) || [];
            // Redrawing at the same position does not create another visible line.
            runs = runs.filter(r => Math.abs(r.x - x) > 0.5 || Math.abs(r.y - y) > 0.5);
            if (runs.length >= 4096) runs.shift();
            runs.push({text, x, y, width, height});
            bitmaps.set(bitmap, runs);
        });
        state.poll = () => {
            state.expires = Date.now() + 3000;
            const output = [], dialogue = [];
            const visited = new Set();
            const walk = (node, ox, oy, inDialogue) => {
                if (!node || visited.has(node) || node.visible === false || node.renderable === false ||
                    node.alpha === 0 || (typeof node.openness === 'number' && node.openness <= 0)) return;
                visited.add(node);
                const x = ox + (Number(node.x) || 0), y = oy + (Number(node.y) || 0);
                const kind = node.constructor && node.constructor.name || '';
                inDialogue = inDialogue || /^(Window_Message|Window_NameBox|Window_ChoiceList|Window_ScrollText)$/.test(kind);
                const bitmap = node.bitmap;
                const runs = bitmap && bitmaps.get(bitmap);
                if (runs) {
                    const f = node._frame || {x: 0, y: 0, width: bitmap.width, height: bitmap.height};
                    for (const r of runs) {
                        if (r.x + r.width <= f.x || r.x >= f.x + f.width ||
                            r.y + r.height <= f.y || r.y >= f.y + f.height) continue;
                        const item = {...r, x: x + r.x - f.x, y: y + r.y - f.y};
                        output.push(item);
                        if (inDialogue) dialogue.push(item);
                    }
                }
                for (const child of node.children || []) walk(child, x, y, inDialogue);
            };
            walk(SceneManager._scene, 0, 0, false);
            const format = runs => {
                runs.sort((a, b) => a.y - b.y || a.x - b.x);
                const lines = [];
                for (const r of runs) {
                    let line = lines.find(l => Math.abs(l.y - r.y) < 3);
                    if (!line) {line = {y: r.y, runs: []}; lines.push(line);}
                    line.runs.push(r);
                }
                return lines.map(l => l.runs.sort((a,b) => a.x-b.x).map(r => r.text).join('')).join('\n').slice(0, 12000);
            };
            return {supported: true, texts: [
                {stream: 'rpgmaker:screen', name: 'RPG Maker 화면', text: format(output)},
                {stream: 'rpgmaker:dialogue', name: 'RPG Maker 대사·선택지', text: format(dialogue)}
            ]};
        };
        state.timer = setInterval(() => {if (Date.now() > state.expires) state.dispose();}, 1000);
        globalThis[key] = state;
    }
    state.hideUnofficial = hideUnofficial;
    return JSON.stringify(state.poll());
} catch(e) {return JSON.stringify({error: String(e)});}
})()""".replace("__VNTRANS_LABEL_PATTERN__", json.dumps(UNOFFICIAL_LABEL_PATTERN))


def make_script(hide_unofficial=False):
    # Win64 MSVC Local/MaybeLocal return values use an explicit return buffer.
    game_code = GAME_SCRIPT.replace("const hideUnofficial = false;", "const hideUnofficial = true;") if hide_unofficial else GAME_SCRIPT
    return "const gameCode = " + json.dumps(game_code) + ";\n" + r"""
let installed = 0, busy = false, stopped = false, next = 0;
const previous = new Map();
let cleanup = false;
const module = Process.findModuleByName('nw.dll') || Process.findModuleByName('node.dll');
if (module && Process.arch === 'x64') {
    const symbols = module.enumerateExports();
    const find = prefix => symbols.find(e => e.type === 'function' && e.name.startsWith(prefix));
    const specs = [
        ['?GetCurrent@Isolate@v8@@', 'pointer', []],
        ['??0HandleScope@v8@@', 'void', ['pointer','pointer']],
        ['??1HandleScope@v8@@', 'void', ['pointer']],
        ['?NewFromUtf8@String@v8@@', 'pointer', ['pointer','pointer','pointer','int','int']],
        ['?EvaluateGlobal@debug@v8@@', 'pointer', ['pointer','pointer','pointer','int','int']],
        ['??0Utf8Value@String@v8@@QEAA@PEAV', 'void', ['pointer','pointer','pointer']],
        ['??1Utf8Value@String@v8@@', 'void', ['pointer']]
    ];
    const call = find('?Call@Function@v8@@');
    if (call && specs.every(s => find(s[0]))) {
        const [current, begin, end, string, evaluate, utfBegin, utfEnd] = specs.map(s =>
            new NativeFunction(find(s[0]).address, s[1], s[2]));
        const code = Memory.allocUtf8String(gameCode);
        const remove = Memory.allocUtf8String("(() => {const s=globalThis.__VNTransVisibleTextV1;if(s)s.dispose();return '{}';})()");
        Interceptor.attach(call.address, {onLeave() {
            if (busy || stopped || (!cleanup && Date.now() < next)) return;
            busy = true; next = Date.now() + 120;
            const scope = Memory.alloc(64); let scoped = false;
            try {
                const isolate = current();
                if (isolate.isNull()) return;
                begin(scope, isolate); scoped = true;
                const source = Memory.alloc(8), result = Memory.alloc(8);
                string(source, isolate, cleanup ? remove : code, 0, -1);
                if (source.readPointer().isNull()) return;
                evaluate(result, isolate, source.readPointer(), 0, 0);
                if (result.readPointer().isNull()) return;
                if (cleanup) {stopped = true; send({cleaned: true}); return;}
                const utf = Memory.alloc(32);
                utfBegin(utf, isolate, result.readPointer());
                let packet;
                try {
                    const p = utf.readPointer(), size = utf.add(8).readS32();
                    if (p.isNull() || size < 0 || size > 200000) return;
                    packet = JSON.parse(p.readUtf8String(size));
                } finally {utfEnd(utf);}
                if (packet.supported === false) {send({engine: false}); return;}
                if (packet.error) {send({error: packet.error}); return;}
                const texts = [];
                for (const item of packet.texts || []) {
                    if (previous.get(item.stream) === item.text) continue;
                    previous.set(item.stream, item.text); texts.push(item);
                }
                send({engine: true, texts: texts});
            } catch(e) {send({error: String(e)});}
            finally {if (scoped) end(scope); busy = false;}
        }});
        installed = 1;
    }
}
rpc.exports = {count() {return installed;}, stop() {cleanup = true;}};
"""
