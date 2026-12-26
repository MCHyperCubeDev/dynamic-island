"""Run the production blur GLSL in Chromium and check the glass-region cull.

Each blur stage skips pixels far from the glass rect. This renders the three
stages twice, with the real rect and with a rect covering the whole screen
(no culling), and requires the half-res blurred scene to match exactly
everywhere the composite pass can read it (rect + COMPOSITE_MARGIN).
"""
import html
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SHADER = ROOT / "resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass_blur.fragment"
source = SHADER.read_text(encoding="utf-8")
source = re.sub(r"^#include.*$", "", source, flags=re.M)
source = re.sub(r"^#line.*$", "", source, flags=re.M)
source = re.sub(r"LAYOUT_BINDING\(\d+\)", "", source)
source = "varying highp vec2 uv;\n" + source
VARIANTS = {
    "down": ["LENS_BLUR_DOWNSAMPLE", "LENS_BLUR_SOURCE_FULL"],
    "h": ["LENS_BLUR_HORIZONTAL"],
    "v": ["LENS_BLUR_VERTICAL"],
}
shaders = {name: "".join("#define %s\n" % d for d in defines) + source
           for name, defines in VARIANTS.items()}

page = r"""<!doctype html><pre id="result">pending</pre><script>
try {
const SH = SHADERS, W = 1280, H = 720, HW = W / 2, HH = H / 2, MARGIN = 64;
const canvas = document.createElement('canvas');
const gl = canvas.getContext('webgl', {preserveDrawingBuffer: true});
if (!gl) throw Error('WebGL unavailable');
const compile = (type, src) => {
  const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
  return s;
};
const vs = 'attribute vec2 position; varying highp vec2 uv;' +
  'void main(){uv=position*.5+.5;gl_Position=vec4(position,0.,1.);}';
const programs = {};
for (const name in SH) {
  const p = gl.createProgram();
  gl.attachShader(p, compile(gl.VERTEX_SHADER, vs));
  gl.attachShader(p, compile(gl.FRAGMENT_SHADER, SH[name]));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(name + gl.getProgramInfoLog(p));
  programs[name] = p;
}
const buffer = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1,1,-1,-1,1,-1,1,1,-1,1,1]), gl.STATIC_DRAW);
const texture = (w, h, data) => {
  const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  return t;
};
const scene = new Uint8Array(W * H * 4);
for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
  const i = (y * W + x) * 4;
  scene[i] = (x * 7 + y * 3) & 255; scene[i+1] = ((x >> 2) ^ (y >> 2)) * 9 & 255;
  scene[i+2] = ((x >> 4) + (y >> 4)) % 2 ? 230 : 25; scene[i+3] = 255;
}
const sceneTex = texture(W, H, scene);
const targets = [0, 1, 2].map(() => {
  const t = texture(HW, HH, null), f = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, f);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
  return {t, f};
});
const draw = (name, input, target, rect, radius, blur, scale) => {
  const p = programs[name]; gl.useProgram(p);
  gl.bindFramebuffer(gl.FRAMEBUFFER, target.f); gl.viewport(0, 0, HW, HH);
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, input);
  gl.uniform1i(gl.getUniformLocation(p, 'TEXTURE_0'), 0);
  gl.uniform4fv(gl.getUniformLocation(p, 'EXTRA_VECTOR1'), rect);
  gl.uniform4fv(gl.getUniformLocation(p, 'EXTRA_VECTOR2'), [W, H, radius, 1.0]);
  gl.uniform4fv(gl.getUniformLocation(p, 'EXTRA_VECTOR3'), [blur, 2.0, 1.0, 0.0]);
  gl.uniform4fv(gl.getUniformLocation(p, 'EXTRA_VECTOR4'), [scale, 0, 0, 0]);
  const pos = gl.getAttribLocation(p, 'position'); gl.enableVertexAttribArray(pos);
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);
  gl.drawArrays(gl.TRIANGLES, 0, 6);
};
const run = (rect, radius, blur, scale) => {
  draw('down', sceneTex, targets[0], rect, radius, blur, scale);
  draw('h', targets[0].t, targets[1], rect, radius, blur, scale);
  draw('v', targets[1].t, targets[2], rect, radius, blur, scale);
  const out = new Uint8Array(HW * HH * 4);
  gl.bindFramebuffer(gl.FRAMEBUFFER, targets[2].f);
  gl.readPixels(0, 0, HW, HH, gl.RGBA, gl.UNSIGNED_BYTE, out);
  return out;
};
const cases = [];
const rects = {
  top_center: [520, 640, 240, 60], expanded: [340, 470, 600, 220],
  left_edge: [-40, 300, 200, 80], corner: [1180, 660, 140, 90]};
for (const [rname, r] of Object.entries(rects)) for (const blur of [4, 16, 40]) for (const scale of [1, 3]) {
  const rect = [r[0] / W, r[1] / H, r[2] / W, r[3] / H];
  const culled = run(rect, 12 * scale, blur, scale);
  const full = run([-1, -1, 3, 3], 12 * scale, blur, scale);
  let errors = 0, checked = 0, skipped = 0;
  for (let y = 0; y < HH; y++) for (let x = 0; x < HW; x++) {
    const px = (x + .5) * 2, py = (y + .5) * 2;
    const inside = px >= r[0] - MARGIN && px <= r[0] + r[2] + MARGIN
      && py >= r[1] - MARGIN && py <= r[1] + r[3] + MARGIN;
    const i = (y * HW + x) * 4;
    if (!inside) { if (culled[i] + culled[i+1] + culled[i+2] === 0) skipped++; continue; }
    checked++;
    for (let c = 0; c < 3; c++) if (culled[i + c] !== full[i + c]) { errors++; break; }
  }
  cases.push({rect: rname, blur, scale, checked, errors,
              culledShare: +(skipped / (HW * HH)).toFixed(3)});
  if (errors) throw Error(JSON.stringify(cases[cases.length - 1]));
}
document.getElementById('result').textContent = JSON.stringify({passed: true, cases});
} catch (error) { document.getElementById('result').textContent = JSON.stringify({error: String(error)}); }
</script>""".replace("SHADERS", json.dumps(shaders))
runtime = ROOT / ".runtime"
runtime.mkdir(exist_ok=True)
page_path = runtime / "liquid-glass-blur-region-check.html"
page_path.write_text(page, encoding="utf-8")
BROWSERS = ["C:/Program Files/Google/Chrome/Application/chrome.exe",
            "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"]
browser = next(path for path in BROWSERS if Path(path).exists())
process = subprocess.run([
    browser,
    "--headless=new", "--no-sandbox", "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader", "--disable-extensions", "--no-first-run",
    "--user-data-dir=" + str(runtime / "liquid-glass-webgl-profile"),
    "--dump-dom", "--virtual-time-budget=20000", page_path.as_uri(),
], capture_output=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
match = re.search(
    r'<pre id="result">(.*?)</pre>', process.stdout.decode("utf-8"), re.S)
assert match, process.stderr.decode("utf-8", errors="replace")[-1500:]
result = json.loads(html.unescape(match[1]))
assert result.get("passed"), result
print(json.dumps(result, indent=1))
