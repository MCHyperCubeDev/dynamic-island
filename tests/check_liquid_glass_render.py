"""Run the production composite GLSL in Chromium and check multi-surface output."""
import html
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SHADER = ROOT / "resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment"
source = SHADER.read_text(encoding="utf-8")
source = re.sub(r"^#include.*$", "", source, flags=re.M)
source = re.sub(r"LAYOUT_BINDING\(\d+\)", "", source)
source = "varying highp vec2 uv;\n" + source
page = r"""<!doctype html><pre id="result">pending</pre><script>
try {
const code = SHADER_SOURCE, width=360, height=216;
const canvas=document.createElement('canvas'); canvas.width=width; canvas.height=height;
const gl=canvas.getContext('webgl',{preserveDrawingBuffer:true});
if(!gl) throw Error('WebGL unavailable');
const compile=(type,src)=>{
  const shader=gl.createShader(type); gl.shaderSource(shader,src); gl.compileShader(shader);
  if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
  return shader;
};
const program=gl.createProgram();
gl.attachShader(program,compile(gl.VERTEX_SHADER,
 'attribute vec2 position; varying highp vec2 uv; void main(){uv=position*.5+.5;gl_Position=vec4(position,0.,1.);}'));
gl.attachShader(program,compile(gl.FRAGMENT_SHADER,code)); gl.linkProgram(program);
if(!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
gl.useProgram(program); gl.disable(gl.DITHER); gl.viewport(0,0,width,height);
const buffer=gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,-1,1,1,-1,1,1]),gl.STATIC_DRAW);
const position=gl.getAttribLocation(program,'position'); gl.enableVertexAttribArray(position);
gl.vertexAttribPointer(position,2,gl.FLOAT,false,0,0);
const pixels=new Uint8Array(width*height*4);
for(let row=0;row<height;row++) for(let column=0;column<width;column++){
 const index=(row*width+column)*4; pixels[index]=20+Math.floor(column*180/width);
 pixels[index+1]=35+Math.floor(row*150/height);
 pixels[index+2]=((column>>3)+(row>>3))%2?60:140; pixels[index+3]=255;
}
const texture=(data)=>{
 const handle=gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D,handle);
 gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
 gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
 gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
 gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
 gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,width,height,0,gl.RGBA,gl.UNSIGNED_BYTE,data);
 return handle;
};
const original=texture(pixels);
gl.uniform1i(gl.getUniformLocation(program,'TEXTURE_0'),0);
gl.uniform1i(gl.getUniformLocation(program,'TEXTURE_1'),0);
gl.uniform1i(gl.getUniformLocation(program,'TEXTURE_3'),3);
const render=(rect,previous=null,opacity=1,radius=24)=>{
 gl.activeTexture(gl.TEXTURE0); const output=texture(null);
 const fbo=gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);
 gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,output,0);
 if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE) throw Error('FBO incomplete');
 gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D,original);
 gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D,previous?.texture||original);
 gl.uniform4fv(gl.getUniformLocation(program,'EXTRA_VECTOR1'),rect);
 gl.uniform4f(gl.getUniformLocation(program,'EXTRA_VECTOR2'),width,height,radius,1);
 gl.uniform4f(gl.getUniformLocation(program,'EXTRA_VECTOR3'),4,2,opacity,previous?1:0);
 gl.uniform4f(gl.getUniformLocation(program,'EXTRA_VECTOR4'),2,0,0,0);
 gl.drawArrays(gl.TRIANGLES,0,6);
 const result=new Uint8Array(width*height*4);
 gl.readPixels(0,0,width,height,gl.RGBA,gl.UNSIGNED_BYTE,result);
 if(gl.getError()!==gl.NO_ERROR) throw Error('GL error');
 return {texture:output,pixels:result};
};
const firstRect=[.1,.12,.3,.35], bRect=[.6,.2,.3,.4], overlap=[.25,.2,.4,.4];
const first=render(firstRect), both=render(bRect,first), overlapping=render(overlap,first);
const hidden=render(bRect,first,0), square=render(bRect,null,1,0);
const cases=[];
const outside=(column,row,rect)=> column<rect[0]*width-2 || column>(rect[0]+rect[2])*width+2 ||
 row<rect[1]*height-2 || row>(rect[1]+rect[3])*height+2;
for(const [name,output,rect,base] of [
 ['two separate surfaces',both,bRect,first.pixels],
 ['overlapping surfaces',overlapping,overlap,first.pixels],
 ['zero opacity preserves predecessor',hidden,bRect,first.pixels],
 ['square corners render safely',square,bRect,pixels]]) {
 let outsideErrors=0,changedPixels=0,alphaErrors=0,allErrors=0;
 for(let row=0;row<height;row++) for(let column=0;column<width;column++){
  const index=(row*width+column)*4;
  const differs=[0,1,2,3].some(channel=>output.pixels[index+channel]!==base[index+channel]);
  if(differs) {allErrors++; if(outside(column,row,rect)) outsideErrors++; else changedPixels++;}
  if(output.pixels[index+3]!==255) alphaErrors++;
 }
 if(outsideErrors||alphaErrors) throw Error(name+': outside or alpha changed');
 if(name.startsWith('zero')?allErrors>0:changedPixels<100) throw Error(name+': invalid effect footprint');
 cases.push({name,outsideErrors,changedPixels,alphaErrors});
}
document.getElementById('result').textContent=JSON.stringify({passed:true,cases});
} catch(error) {document.getElementById('result').textContent=JSON.stringify({error:String(error)});}
</script>""".replace("SHADER_SOURCE", json.dumps(source))
runtime = ROOT / ".runtime"
runtime.mkdir(exist_ok=True)
page_path = runtime / "liquid-glass-chain-check.html"
page_path.write_text(page, encoding="utf-8")
process = subprocess.run([
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "--headless=new", "--no-sandbox", "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader", "--disable-extensions", "--no-first-run",
    "--user-data-dir=" + str(runtime / "liquid-glass-webgl-profile"),
    "--dump-dom", "--virtual-time-budget=3000", page_path.as_uri(),
], capture_output=True, timeout=40, creationflags=subprocess.CREATE_NO_WINDOW)
match = re.search(
    r'<pre id="result">(.*?)</pre>', process.stdout.decode("utf-8"), re.S)
assert match, process.stderr.decode("utf-8", errors="replace")[-1500:]
result = json.loads(html.unescape(match[1]))
assert result.get("passed"), result
print(json.dumps(result, indent=2))
