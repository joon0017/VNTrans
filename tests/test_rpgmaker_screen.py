import json
import shutil
import subprocess
import unittest

from rpgmaker_screen import GAME_SCRIPT


@unittest.skipUnless(shutil.which("node"), "Node is needed to test the in-memory RPG collector")
class RPGScreenTests(unittest.TestCase):
    def test_visible_draws_lifecycle_and_restoration(self):
        harness = r"""
const assert = require('assert'), vm = require('vm');
class Bitmap {
  constructor() {this.width=500;this.height=250;this.fontSize=24;}
  measureTextWidth(t) {return String(t).length*20;}
  drawText(text) {this.lastDrawn=text;return 'original result';}
  clearRect() {}
  clear() {this.clearRect(0,0,this.width,this.height);}
}
class Window_Base {convertEscapeCharacters(text) {return text;}}
class Window_Message {
  constructor(bitmap) {this.visible=true;this.openness=255;this.y=100;this.children=[{bitmap}];}
}
const bitmap = new Bitmap(), message = new Window_Message(bitmap);
const scene = {children:[message]};
const originalDraw = Bitmap.prototype.drawText, originalClear = Bitmap.prototype.clearRect;
let leaseCheck;
const box = {Bitmap,Window_Base,SceneManager:{_scene:scene},setInterval:cb=>{leaseCheck=cb;return 1;},clearInterval:()=>{}};
vm.createContext(box);
const poll = () => JSON.parse(vm.runInContext(SOURCE,box));
const screen = () => poll().texts[0].text;
const dialogue = () => poll().texts[1].text;
assert.strictEqual(screen(),'');
const unshown = new Bitmap();unshown.drawText('内部変数',0,0,400,36);
assert.strictEqual(screen(),'','Unattached bitmaps are not on screen');
assert.strictEqual(bitmap.drawText('一行目',0,0,400,36),'original result');
bitmap.drawText('二行目',0,40,400,36);bitmap.drawText('はいはい',0,80,400,36);
assert.strictEqual(screen(),'一行目\n二行目\nはいはい');
assert.strictEqual(dialogue(),'一行目\n二行目\nはいはい');
for(let i=0;i<50;i++)bitmap.drawText('はいはい',0,80,400,36);
assert.strictEqual(screen(),'一行目\n二行目\nはいはい');
message.visible=false;assert.strictEqual(screen(),'');
message.visible=true;message.openness=0;assert.strictEqual(screen(),'');
message.openness=255;assert.strictEqual(screen(),'一行目\n二行目\nはいはい');
bitmap.clearRect(0,40,500,36);assert.strictEqual(screen(),'一行目\nはいはい');
bitmap.clear();assert.strictEqual(screen(),'','Clearing a page removes all preceding dialogue');
bitmap.drawText('こ',0,0,20,36);bitmap.drawText('ん',20,0,20,36);bitmap.drawText('にちは。',40,0,200,36);
assert.strictEqual(screen(),'こんにちは。','Typed glyphs are joined by their screen coordinates');
bitmap.drawText('画面外',0,300,400,36);assert.strictEqual(screen(),'こんにちは。');
bitmap.drawText('次の行',0,40,400,36);
message.children[0]._frame={x:0,y:40,width:500,height:36};
assert.strictEqual(screen(),'次の行','Clipped bitmap rows are excluded');
const menu=new Bitmap();menu.drawText('選択肢',0,0,300,36);scene.children.push({y:300,children:[{bitmap:menu}]});
assert.strictEqual(screen(),'次の行\n選択肢');assert.strictEqual(dialogue(),'次の行');
box.__VNTransVisibleTextV1.dispose();
assert.strictEqual(Bitmap.prototype.drawText,originalDraw);
assert.strictEqual(Bitmap.prototype.clearRect,originalClear);
assert.strictEqual(box.__VNTransVisibleTextV1,undefined);
// The optional workaround changes display arguments, never the source data.
vm.runInContext(SOURCE.replace('const hideUnofficial = false;', 'const hideUnofficial = true;'),box);
const label='【非公式翻訳 / Unofficial Translation】';
const gameData={name:label+'409'};
const window=new Window_Base();
assert.strictEqual(window.convertEscapeCharacters(gameData.name),'409');
assert.strictEqual(gameData.name,label+'409');
bitmap.drawText(gameData.name,0,0,400,36);
assert.strictEqual(bitmap.lastDrawn,'409');
box.__VNTransVisibleTextV1.dispose();
bitmap.drawText(gameData.name,0,0,400,36);
assert.strictEqual(bitmap.lastDrawn,label+'409','Stopping must restore unfiltered rendering');
assert.strictEqual(window.convertEscapeCharacters(gameData.name),label+'409');
poll();box.__VNTransVisibleTextV1.expires=0;leaseCheck();
assert.strictEqual(Bitmap.prototype.drawText,originalDraw,'Lost connections must automatically restore the game function');
assert.strictEqual(box.__VNTransVisibleTextV1,undefined);
"""
        code = "const SOURCE=" + json.dumps(GAME_SCRIPT) + ";\n" + harness
        result = subprocess.run([shutil.which("node"), "-"], input=code, text=True,
                                capture_output=True, timeout=10, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
