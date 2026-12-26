# 灵动岛 Liquid Glass v3 重设计任务书

编写日期：2026-11-19。

v2 已证明网易后处理、实时背景、UI 几何同步和岛外保持原样都能工作，但用户仍判定视觉失败。失败点不是“背景没动”，而是成品仍像深色磨砂胶囊加一圈均匀白边。v3 的任务是重做玻璃的光学层次，不再继续微调旧参数。

## 给实现模型的一句话

先把玻璃看成一块有厚度的透明材料，再画高光。背景必须清楚透入，只有靠近边缘的带形区域发生可见透镜压缩；边缘之外还要有柔和镜像带、暗厚度线和受光侧高光。整圈同亮度的白描边属于失败结果。

## 当前基线与失败证据

关键文件：

| 文件 | 职责 |
| --- | --- |
| `resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment` | 唯一应修改的 v3 shader |
| `resource_pack_0g2CrQ48/materials/postprocess.material` | 现有单 pass 全屏材质 |
| `behavior_pack_eheMQ28N/DislandScript/client/hp_dynamicislandC.py` | 逐帧几何与实时背景合成 |

v2 实机截图：

- `.runtime/liquid-glass-v3-ready.png`
- `.runtime/liquid-glass-v3-moved-after.png`
- `.runtime/liquid-glass-v3-expanded.png`
- `.runtime/liquid-glass-v3-ab-contact-sheet.png`

它们证明背景实时更新，也暴露出视觉问题：

1. 中心背景被 9 点模糊和灰色 tint 吃掉，像磨砂塑料而不是透明玻璃。
2. 折射只发生在很窄的边带，缺少向内延伸的厚玻璃体积。
3. 没有 Shayann 参考中的 mirrored edge echo，因此看不到背景在玻璃内部的回卷。
4. 四周亮线接近等强，看起来像描边；受光侧和背光侧没有形成立体层次。
5. 暗背景下玻璃整体仍然暗，亮背景下也没有明显的内侧暗边来稳定文字。
6. 展开态的 198×108 区域更像半透明黑框，短边比例带来的变化还不够明显。
7. v2 沿外法线向外取样，结果更接近边缘压缩。按 macOS 26 控制中心实测重建的参考项目认为凸面玻璃应向内取样、产生边缘放大；这个方向必须通过实机 A/B 定案。

不要用“GPU 后处理限制”解释这些问题。单 pass 仍能做出清楚可辨的折射、镜像带和方向性高光。

## 不修改范围

- 只改 `hp_dynamicisland_liquid_glass.fragment`，除非实现后证明确有材质能力缺口。
- 保持现有 `EXTRA_VECTOR1/2/3` 参数和 Python 接口。
- 保持 `TEXTURE_0`、全屏顶点、Clamp、Bilinear 和岛外 `source` 原样返回。
- 不加入时间噪声、持续水波、预设动画背景或伪造截图。
- 不改 HUD 布局、输入模式、服务端天气/目标协议、UUID 和资源身份。
- 不使用动态数组、依赖导数的抗锯齿、mip LOD 或 GLES2 不确定 API。

## v3 的目标光学分层

数值是起点，不是靠猜就能验收的最终值。所有像素量都按当前 framebuffer 的物理像素计算。

### 1. 中心仍是玻璃

中心透过率目标为背景亮度的约 75%–90%。允许低强度中性 tint，但不能把复杂背景糊成一大块灰。

- 中心模糊从 `2.5–4.5 px` 起步。
- tint 总强度从 `0.02–0.06` 起步，不把深色 tint 当作玻璃体积。
- 文字、图标由 UI 层在上方清晰绘制，不参与背景模糊。

### 2. 边缘折射带

- `band = clamp(shortSide * 0.18, 10.0, 24.0)`。
- 峰值位移从 `shortSide * 0.05` 起步，范围约 `3–8 px`；紧凑态至少要让穿过边缘的直线明显弯折。
- 宽 epsilon 法线继续保持：`eps = clamp(band * 0.30, 1.0, 16.0)`。
- 位移只向岛内淡出。中心不能整块平移。
- 外缘保持锐采样，向内逐渐转为模糊。`rimSharp = (1-e)^2` 一类曲线可用，不要全区域同一模糊。
- 采样方向不要凭公式直接锁死。至少做一版 `refractedPixel = point + outward * bend * peak` 和一版 `refractedPixel = point - outward * bend * peak`，在竖线、横线上比较哪一版更像真实放大镜；最终只能保留一版确定方向。

### 3. 镜像 echo band

这是 v2 最明显的缺口。参考 Shayann 的 `mirrorMask`，但适配全屏纹理：

```glsl
float echoWidth = clamp(shortSide * 0.36, 14.0, 30.0);
float echoBand = 1.0 - clamp(insideDepth / echoWidth, 0.0, 1.0);
float echoMask = echoBand * echoBand * axisFade
               * smoothstep(0.0, 1.5, insideDepth);
vec2 echoPixel = refractedPixel - outward * echoMask * peakShift * 2.0;
vec3 echo = texture2D(
    TEXTURE_0, clamp(echoPixel / viewSize, uvMin, uvMax)).rgb;
transmitted = mix(transmitted, echo, echoMask * 0.28);
```

设计目标是靠外约三分之一区域出现宽而柔的亮暗翻转，不是一条贴在边上的硬白线。echo 必须随实时背景一起变化。

### 4. 明暗自适应

先算透射背景亮度，再给玻璃体一个统一方向：

- 暗背景：玻璃体轻微提亮、去饱和，外缘低角度反射更容易看见。
- 亮背景：玻璃体轻微压暗，内侧厚度线加深，避免白字和亮边一起吃进背景。
- 不按像素随机翻转，避免文字区域和玻璃背景出现强弱不一的斑块。

`sohumsuthar/liquid-glass` 针对 macOS 26 控制中心给出的实测近似是 `glass_L ≈ 0.58 * backdrop_L + 34`。换成 0–1 后，暗背景必须有约 `0.13` 的中性亮度截距，不能只给黑胶囊加 2% 白 tint。

可以用等价于下面的克制调色，不必照搬数值：

```glsl
float bgLuma = dot(transmitted, vec3(0.2126, 0.7152, 0.0722));
transmitted = transmitted * 0.58 + 0.13;
```

### 5. 立体高光

保留两层结构：

- 上左 key light：窄、明显、只占受光边缘的一部分。
- 反向 fill：宽、很弱，用来交代玻璃是圆角实体。
- Fresnel：抬亮低角度边缘，但不能盖成整圈白边。

控制中心像素扫描还观察到：上、下水平边有更亮 hairline，左右两侧反而更暗，不应默认为一整圈白色 Fresnel。对本项目至少做一次“动态岛上左 key”和“横向上亮、左右暗”的对照，选更接近 Apple 的实际表现。

建议起点：

```glsl
float key = pow(max(facing, 0.0), 7.0);
float fill = pow(max(-facing, 0.0), 11.0) * 0.12;
float hairline = (1.0 - smoothstep(0.2, 1.2, insideDepth));
hairline *= 0.025 + max(facing, 0.0) * 0.18;
```

整圈亮度上限应远低于 key light。若截图缩成 50% 后仍只看成一圈白边，直接判失败。

### 6. 内侧厚度线

在距可见轮廓约 `2–6 px` 的位置放一条很暗、很窄的内线，宽度随短边变化。它负责把“表面”和“玻璃厚度”分开。

- 暗线上不能有彩色描边。
- 圆角处必须连续，不能出现方块拐角。
- 外侧 hairline 与内侧暗线不能融合成粗黑边加粗白边。

## 采样预算

岛外必须在第一次覆盖率判断后原样返回。岛内目标不超过约 15 次 `texture2D`：

- 中心折射 RGB：3 次
- 9 点低采样模糊：9 次
- echo：1 次
- 可选受光侧环境反射：1 次
- 预留：1 次

如果必须减少，先删可选环境反射，不删 edge sharp/echo 层次。

## 实现顺序

1. 保留现有 SDF、宽 epsilon 法线和基础 Snell 位移。
2. 先把中心模糊降到能看清背景结构，确认不是一整块灰。
3. 加 edge sharp 与内部 soft 的渐变混合。
4. 加 mirror echo band，在高低纹理背景前各截一张图。
5. 再加背光自适应、key/fill 和内侧暗线。
6. 最后才调参数，不通过新增 UI toggle 或随机噪声掩盖问题。

每一步都应能指出画面里新增了哪一层；若截图说不清，说明该层没有达到视觉阈值。

## 验收场景

每次修改 shader 都必须重新启动自己的测试世界，热更 Python 不能证明 GLSL 已重新加载。

至少准备四组同一场景 A/B：

| 场景 | 判断 |
| --- | --- |
| 暗洞穴 | 玻璃不消失，也不出现灰蒙矩形；亮边只在受光侧明显 |
| 高对比建筑直边 | 直边在边带被压缩/折回，内部还能辨认原结构 |
| 天空与地面交界 | 地平线透入玻璃，不变成一条被均匀糊掉的带子 |
| 展开菜单 | 大圆角矩形仍有厚度和 echo，不像半透明黑框 |

再验证：

- 只转镜头：岛内纹理跟随变化。
- 岛从高对比竖线/横线上方移过：玻璃采样位置跟岛同步。
- 关闭后处理：同位置立即恢复原背景胶囊。
- 岛外做像素差分：除抗锯齿过渡外无变化。
- 打开聊天、背包、暂停菜单时没有悬空玻璃。

## 公开实现参考

这些项目用于理解光学结构，不整段复制：

1. Shayann 的物理拆卸与 mirror echo：
   https://github.com/shayann07/liquidglass
2. Oliver v2 的 softMax 光学法线、edge capture、adaptive rim 与 layered lighting：
   https://github.com/Oliverrr2424/webgl-apple-liquid-glass
3. iyinchao 的多 pass 质量版和超椭圆厚度：
   https://github.com/iyinchao/liquid-glass-studio
4. archisvaze 的圆顶 Snell 入门：
   https://github.com/archisvaze/liquid-glass
5. StarKnightt 的双高光与圆顶法线：
   https://github.com/StarKnightt/liquid-glass
6. LiquidLens 的 Flutter GLSL、固定像素 bezel 与真实 Snell 位移：
   https://github.com/DevBehindYou/LiquidLens
7. anuero/LiquidGlass 的单 Metal shader、clear/regular 材质和厚度模型：
   https://github.com/anuero/LiquidGlass
8. sohumsuthar/liquid-glass 的 macOS 26 控制中心亮度标定、四层合成和边缘放大方向：
   https://github.com/sohumsuthar/liquid-glass

本机源码快照位于 `.runtime/liquid-reference/`。

## 完成标准

把最终截图缩到 50% 后，旁人仍应能同时看到：

1. 背景确实透入；
2. 边缘有一条内容被压缩或放大的透镜带；
3. 透镜带内侧有柔和回卷；
4. 受光边和背光边不一样亮；
5. 文字和图标清楚，岛外没有变化。

第 2 项里的“压缩/放大”以实机对照后的主观缩放方向为准，不把错误方向写死。

只做到“实时背景 + 模糊 + 白边”仍判失败。
