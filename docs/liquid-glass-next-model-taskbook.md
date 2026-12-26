# 灵动岛 Apple Liquid Glass GLSL 重做任务书（v2）

编写日期：2026-11-19。

这份文档交给下一个直接改代码的模型。目标不是再加一层“深色毛玻璃”，而是把现有网易后处理从普通 blur + tint 升级成能看出玻璃厚度、边缘透镜压缩和真实背景折射的 Liquid Glass。直接开发前先读本任务书、现有实现和对应源码；不要只照着网页仓库整段抄 shader。

## 先给实现模型的结论

当前实现已经能实时取用游戏背景，问题不在“背景不会跟着岛动”，而在光学模型不够。

现有链路每帧执行：

1. `OnGameRenderTick` 读取岛控件的实际全局位置和尺寸。
2. `GetLiquidGlassGeometry()` 把 UI 左上原点翻成 fragment 左下原点。
3. `LiquidGlass.Update()` 只在几何变化时写参数，但后处理本身保持启用。
4. GPU 每帧重新读取当前 `TEXTURE_0`，背景和相机的变化会进入新的采样。

所以现在看到的是实时场景上的柔边九点模糊，不是冻结截图。它看起来不像 Apple，主要因为：

- 中心只是模糊，没有玻璃体；
- 边缘只是整体平移一点 UV，没有曲面斜率、Snell 光路和边缘压缩；
- 没有明显 Fresnel、内外双缘、轻微色散和局部镜像；
- 白边过均匀，像描边，不像移动光线下产生的玻璃高光；
- 模糊半径偏大且全岛一致，缺少“外缘较锐、内部渐柔”的层次。

验收背景实时性时，要选一条会穿过岛后的高对比地形线或雪地边缘，转动镜头并逐帧看。天空纯色区域即使采样完全正常，也看不出“实时跟随”。

## 本轮不要改的部分

- 保留现有每帧几何同步和 Y 翻转；不要另写一个猜测 UI 位置的动画时间线。
- 保留现有 JSON UI 内容层。文字、图标、纸娃娃和按钮继续由 UI 在上述后处理之后清晰绘制。
- 保留 Python 2.7 兼容、现有公开接口、生命周期和失败恢复。
- 不修改服务端协议、UUID、`.mcpy/runtime/assembled` 或资源身份。
- 不加入持续水波、自动抖动或随机时间噪声。第一版的“液态”来自已有弹簧伸缩、跟随运动和玻璃折射本身。
- 不让后处理覆盖岛外像素，不全局关闭其他后处理。
- 不在本任务里做组件融合 blob、多个玻璃窗口的通用框架或设置界面。先把单个岛的材质做对。

## 当前基线

关键文件：

| 文件 | 当前职责 |
| --- | --- |
| `resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment` | SDF 轮廓、宽 epsilon 法线、Snell 边缘折射、九点模糊、色散和 Fresnel 高光。 |
| `resource_pack_0g2CrQ48/materials/postprocess.material` | 全屏后处理材质，`TEXTURE_0`，双线性、Clamp。 |
| `behavior_pack_eheMQ28N/DislandScript/client/liquid_glass.py` | 后处理注册、参数缓存、开关和清理。 |
| `behavior_pack_eheMQ28N/DislandScript/client/IslandHUD.py` | 实际 UI 几何和背景三态显隐。 |
| `behavior_pack_eheMQ28N/DislandScript/client/hp_dynamicislandC.py` | `OnGameRenderTick` 中逐帧更新后处理。 |

现有实机证据：

- 网易引擎 `3.10.0.448891`，测试画面 `1704×888`。
- 紧凑态实际 UI 尺寸约 `90×25`，展开态约 `198×108`；这些都是 UI 逻辑单位，不等于最终物理像素。
- 300 帧采样出现 50 个不同几何状态，收起、展开、过冲和中间帧都能读到；说明之前卡住的是背景显隐或 `SetAlpha` 返回值判断，不是几何完全没更新。
- `CheckEnabledByName(...) = true`、`backgroundHidden = true`，后处理确实在 UI 下方执行。
- 现有截图只能作为“链路已接通”的证据：
  - `.runtime/liquid-glass-restart-check.png`
  - `.runtime/liquid-glass-expanded.png`
- `.runtime/liquid-glass-motion.mp4` 是录制工具输出的全白帧，不能作为运动验收。

现有测试基线为 `python -m unittest discover -s tests -v`，修改前重新跑一次并记录实际结果，不要沿用旧数量当成本轮结果。

### 2026-11-19 最新实机回归

- shader 源码和游戏运行目录中的文件 SHA-256 都是 `99B9D9E386FDF5B135D73C20F3CE59695A00260FFB80EA9C5A5CEE6180B188E8`。
- 干净重启会话 `ecb7bf4716df4e1a90075534b315ee5a` 后没有 shader 编译或链接错误。
- 探针结果为 `top_ui = hud_screen`、`registered = true`、`enabled_engine = true`、`background_hidden = true`；紧凑态实际 rect 为 `270×75` 物理像素，半径 `36`。
- `.runtime/liquid-glass-v3-raw.png` 是关闭后处理后的实黑胶囊基线；`.runtime/liquid-glass-v3-ready.png` 是同一高纹理场景开启玻璃后的结果，地形斜线在边缘可见压缩/折回。
- `.runtime/liquid-glass-v3-moved-after.png` 是只转动镜头后的结果，岛内背景随相机改变，证明不是冻结截图。
- `.runtime/liquid-glass-v3-ab-contact-sheet.png` 把关闭、开启和转镜头三态放在同一张对照图里。
- `.runtime/liquid-glass-v3-expanded.png` 验证展开态继续共用同一后处理和实时背景。
- 本轮单元测试为 `157` 项全部通过。
- 尚未覆盖移动端 GPU 帧耗时、极老设备的 `highp` 支持、非零 `GetScreenViewInfo()` offset，以及全部生命周期分支。

## 网上项目筛选结论

搜索日期为 2026-11-19。优先看真正做 SDF、折射、色散和 Fresnel 的项目；CSS `backdrop-filter: blur()` 类项目不作为主参考。

### 1. 首选的物理公式参考：shayann07/liquidglass

- 仓库：https://github.com/shayann07/liquidglass
- 固定快照：https://github.com/shayann07/liquidglass/blob/9effb52bcb9d36e8048666b935f9d4ac46b99b47/docs/research/synthesised-shader.agsl
- 许可：Apache-2.0。
- 本机快照：`.runtime/liquid-reference/current-github/shayann-synthesised-shader.agsl`

这是目前最值得吸收的一套光学拆解，原因不是它支持平台多，而是它把每一步写清楚了：

- 圆角 SDF 决定轮廓，斜面高度决定光路。
- 用宽 epsilon 的 SDF 梯度求外法线，避免胶囊中线出现零梯度接缝。
- 超椭圆斜面斜率经 Snell 折射后，才得到边缘位移。
- 色散按 R/G/B 分别采样同一个折射位置。
- 模糊放在折射之后，并随 `e = depth / band` 从边缘锐到内部柔。
- 有外侧薄反射、内侧厚度线、Fresnel 和镜像边缘带。
- 明确要求向外多记录一圈背景，因为边缘会采样到玻璃轮廓之外。

其中 `snellShift` 的写法特别适合网易 GLSL：不用 `asin`、`atan`、`tan`，速度和兼容性都比直接搬 archisvaze 的三角函数实现稳。

不要整段搬运其 19-tap、色彩空间、触摸放大、可访问性和双 pass 架构。第一版只取光学核心，并用当前单 pass 输入完成。

### 2. 最接近 Apple 视觉的完整 WebGL 参考：Oliverrr2424/webgl-apple-liquid-glass

- 仓库：https://github.com/Oliverrr2424/webgl-apple-liquid-glass
- 固定快照：https://github.com/Oliverrr2424/webgl-apple-liquid-glass/blob/e8030bd0732bc91652e44b85f84e2ed7aa498679/src/v2-shaders.js
- 许可：MIT。
- 本机快照：`.runtime/liquid-reference/current-github/oliver-v2-shaders.js`

值得直接吸收的结构：

- 可见轮廓使用精确圆角 SDF，光学法线使用另一层平滑或高阶超椭圆场，避免圆角对角线折痕。
- 用 `softMax` 抹平圆角矩形内部的脊线。
- 边缘捕获和主体折射分开：外缘先形成被压缩的内容带，内部再做轻微透镜。
- 色散是几个物理像素，不是大面积彩虹。
- 高光分成方向性 key light、反向内阴影、细轮廓线和内部 echo。
- 背景模糊是折射前或采样过程中完成的，最后才是 body/tint/absorption。
- 参数以短边比例定义，适合胶囊和展开矩形共用一套材质。

它的完整实现依赖 WebGL2、mip LOD、动态数组和预渲染背景；网易当前材质是单张 `TEXTURE_0`，不能原样复制。先借公式和视觉分层，不引入它的 renderer。

### 3. 适合看多 pass 模糊和超椭圆的实现：iyinchao/liquid-glass-studio

- 仓库：https://github.com/iyinchao/liquid-glass-studio
- 固定快照：https://github.com/iyinchao/liquid-glass-studio/blob/f7b28c36305a862f5cffed3ddd51511cf1204f56/src/shaders/fragment-main.glsl
- 许可：MIT。
- 本机快照：`.runtime/liquid-reference/current-github/iyinchao-fragment-main.glsl`

它的主 shader 展示了：

- 超椭圆和 blob 的 SDF；
- 沿边缘厚度计算的入射、折射角；
- 彩色分通道采样；
- Fresnel、glare 和内阴影；
- 独立的横纵高斯 pass。

它适合作为“第二阶段质量版”的路线：先做一张全分辨率基础 glass，确有性能余量时再考虑独立的降采样模糊 pass。第一版不要直接引入多 pass，网易的 pass 输入顺序和纹理容量要另行实测。

### 4. 短小可读的 Snell 入门：rukkiecodes/liquid-glass

- 仓库：https://github.com/rukkiecodes/liquid-glass
- 固定快照：https://github.com/rukkiecodes/liquid-glass/blob/8c718502167099fddc4951a20f72b2aa49a680a3/core/refraction.ts
- 仓库 README 声明 MIT；GitHub 当前未自动识别 LICENSE 文件，因此只建议理解公式，不建议复制代码。
- 本机快照：`.runtime/liquid-reference/current-github/rukkie-refraction.ts`

它的 `refractDisplacement()` 展示了标准单次折射：

- 平面中心 `nz ≈ 1` 时位移为零；
- 斜面边缘才产生位移；
- 位移等于折射方向乘玻璃内行程。

这个“中心清晰、仅斜面弯曲”的物理直觉应保留。它本身没有明显色散，且 Web 版依赖浏览器支持形变的 `backdrop-filter`，不是最终方案。

### 5. 简单圆顶与高光参考：archisvaze/liquid-glass

- 仓库：https://github.com/archisvaze/liquid-glass
- 固定快照：https://github.com/archisvaze/liquid-glass/blob/dd9e4acdbd614fa4335e51da0540f3b5e5811296/webgl.html
- 许可：MIT。
- 本地已有：`.runtime/liquid-reference/archisvaze-liquid-glass/webgl.html`

它用：

```glsl
surfaceHeight(t) = pow(1.0 - pow(1.0 - t, 4.0), 0.25)
thetaR = asin(clamp(sin(slopeAngle) / IOR, -1.0, 1.0))
displacement = h * thickness * (tan(slopeAngle) - tan(thetaR))
```

适合第一轮对照，但这不是最终首选：`asin/atan/tan` 较贵，单像素梯度容易产生中线接缝，也缺少足够强的内部模糊和色散层次。

### 6. 补充高光与圆顶：StarKnightt/liquid-glass

- 仓库：https://github.com/StarKnightt/liquid-glass
- 固定快照：https://github.com/StarKnightt/liquid-glass/blob/5ed54a1a2c38390034121a79e1b81afeaf709e53/src/components/ui/liquid-glass.tsx
- 许可：MIT。
- 本地已有：`.runtime/liquid-reference/StarKnightt-liquid-glass/src/components/ui/liquid-glass.tsx`

它的球形法线、窄/宽双高光、Fresnel 和 5 点磨砂很适合作为高光补片。持续 idle 漂移、自动 ripple、鼠标弹簧和 wobble 不属于本次需求。

## 目标光路

以下是建议实现顺序。所有值先按最终 framebuffer 像素算，再转 UV；用 `max` 防零尺寸，所有折射采样都 clamp 到纹理有效范围。

### 1. 轮廓与“有效像素比例”

继续使用现有圆角 SDF，先算当前像素相对岛边缘的内向距离：

```glsl
float d = rounded_box(point, size * 0.5, radius);
float coverage = 1.0 - smoothstep(-feather, feather, d);
if (coverage <= 0.0) {
    gl_FragColor = source;
    return;
}
float insideDepth = max(-d, 0.0);
```

`radius` 继续跟随现有 UI，不要固定成高度一半。紧凑态接近胶囊，展开态应保持圆角矩形。

### 2. 宽 epsilon 法线，修掉胶囊中线接缝

不要继续仅用 ±1 像素梯度。用大约 `clamp(band * 0.3, 1.0, 16.0)` 的 epsilon 求梯度：

```glsl
float eps = clamp(band * 0.3, 1.0, 16.0);
vec2 g = vec2(
    rounded_box(point + vec2(eps, 0.0), halfSize, radius)
        - rounded_box(point - vec2(eps, 0.0), halfSize, radius),
    rounded_box(point + vec2(0.0, eps), halfSize, radius)
        - rounded_box(point - vec2(0.0, eps), halfSize, radius)
);
float gLen = length(g);
vec2 normal = g / max(gLen, 1e-5);
float axisFade = smoothstep(0.15, 0.80, gLen / (2.0 * eps));
```

`axisFade` 在中线淡出折射，避免胶囊中间出现一条竖线或方向突然翻转。`band` 建议先从 `clamp(min(size.x, size.y) * 0.20, 8.0, 22.0)` 开始，采样后按截图调整。

如果精确 SDF 在圆角内部出现 45 度法线折痕，再引入 Oliver v2 的 soft max 作为“仅法线使用”的场；轮廓、抗锯齿和最终覆盖率仍用精确 SDF。

### 3. 超椭圆斜面与 Snell 位移

以边缘向内距离定义 `e`：

```glsl
float e = clamp(insideDepth / band, 0.0, 1.0);
```

推荐采用 Shayann 的无三角函数公式：

```glsl
float bevel_slope(float e, float p) {
    float u = 1.0 - clamp(e, 0.002, 0.998);
    float up = pow(u, p);
    return pow(u, p - 1.0)
        / pow(max(1.0 - up, 1e-4), 1.0 - 1.0 / p);
}

float snell_shift(float slope, float ior) {
    float inv = inversesqrt(1.0 + slope * slope);
    float si = slope * inv;
    float ci = inv;
    float st = si / max(ior, 1.0001);
    float ct = sqrt(max(1.0 - st * st, 0.0));
    return (si * ct - ci * st) / max(ci * ct + si * st, 1e-4);
}
```

`p` 从 `2.8` 到 `3.2` 起步，`ior` 从 `1.45` 到 `1.55`。将边缘峰值位移限制在当前短边约 `3%–8%`，避免短胶囊和大矩形共用固定像素时过度扭曲。

位移方向必须在实机上用高对比竖线验证。Shayann 的推导是沿外法线向外采样，把玻璃外侧内容压进边缘带；Oliver 和 archisvaze 的符号实现各有差异。不要凭直觉定方向，用竖线和横线分别穿过岛后确认：

- 外缘应看到背景线被压缩或折回；
- 中间平原区域接近原样；
- 越靠外缘越明显，向内平滑降到零；
- 不出现整块画面平移、双线刺穿或圆角折痕。

可加少量中心放大，但第一版限制在 `1.01–1.03`。当前 `EXTRA_VECTOR` 容量有限，放大常量可先留在 shader，不急着扩参数。

### 4. 色散

只对已经做好的折射位置做分通道采样，不要从原始 UV 各算一次完全不同方向的折射：

```glsl
float chromaPx = dispersionPx * bend; // 总分离从 0.5~1.0 物理像素起步
vec2 uvR = (refractedPixel - outward * chromaPx) / viewSize;
vec2 uvG = refractedPixel / viewSize;
vec2 uvB = (refractedPixel + outward * chromaPx) / viewSize;
```

这里 `push` 已经是物理像素位移，不能再乘一次 `dispersionPx`。当前单 pass 用 `outward * (0.45 * bend)` 直接构造约 0.9 像素的总分离；雨林、雪地和日光下都不能出现明显彩边。

### 5. 模糊位置与层次

不要在折射前把整块背景均匀糊掉。先得到折射 UV，再做低采样模糊：

- 中心允许 `2–4` 个物理像素的磨砂；
- 边缘保留更多可用结构，以 `e` 或 `insideDepth` 从外到内增加模糊；
- 第一版保持约 9 点采样，可把当前 9 个点换算成等距离圆盘或两圈 4 点加中心；
- 采样半径必须乘当前像素比例，不能假设 1080p；
- 每次采样先 clamp UV，避免贴屏幕边缘采到另一侧。

推荐构型：

```glsl
float blurPx = mix(edgeBlurPx, interiorBlurPx, smoothstep(0.0, 1.0, e));
vec3 soft = nine_tap(refractedUV, blurPx / viewSize);
vec3 sharp = three_channel_sample(refractedUVR, refractedUVG, refractedUVB);
float rimSharp = (1.0 - e) * (1.0 - e);
vec3 glass = mix(soft, sharp, rimSharp);
```

若一张全分辨率 9 点模糊在手机上明显掉帧，再考虑先降采样，或第二 pass 横纵分离。没有实测前不要先写多 pass。

### 6. 玻璃体、反射与高光

Apple 感不是四面一条白线，而是几个很克制的层次：

- 主体：背景颜色轻微去饱和、压缩高光、很小的中性 tint；默认不要整块深灰。
- 外缘：约 0.5–1 像素的细亮线。
- 内侧：同一条线里侧有更宽、很淡的暗厚度线，压低“塑料描边感”。
- Fresnel：只出现在曲面边缘，中心为零；不要用全岛统一 alpha。
- Key highlight：方向固定在上方偏左，随外法线变化，宽度窄；可再加一层更宽的弱反射。
- Opposite rim：反光对侧有极弱的暗边或彩色反射，防止轮廓只有白色。
- Echo：如果采样预算允许，在边缘内侧取一个非常弱的背景镜像，宽度约为短边的 8%–15%，强度低于 8%。

第一版可先不做动态读取背景亮度，也不做整岛自动明暗反转。当前 FPS 文本是白色；在雪地、白云和亮天空下必须保证可读。先通过轻 tint、暗内缘和轻微背景压亮/压暗解决，不要把文字一起变色。

## 参数建议

不要一次性暴露十几个参数。最初只增加当前 shader 内常量，等视觉稳定再把必须逐帧变化的量放进 `EXTRA_VECTOR`。

| 参数 | 初始建议 | 作用 |
| --- | ---: | --- |
| `bandPx` | `clamp(shortSide * 0.20, 8, 22)` | 折射与厚度作用带。 |
| `bevelPower` | `3.0` | 2 更圆，3–4 更接近 squircle。 |
| `ior` | `1.50` | 玻璃折射率。 |
| `peakShiftPx` | `shortSide * 0.04` | 边缘采样最大位移。 |
| `dispersionPx` | `0.7` | 总色散，先控制在 1 px 内。 |
| `interiorBlurPx` | `2.5–4` | 内部磨砂。 |
| `edgeBlurPx` | `0.75–1.5` | 外缘仍保留折射结构。 |
| `innerLens` | `0.015–0.03` | 中心轻微放大，可先关闭。 |
| `tint` | `0.03–0.08` | 中性玻璃体，不做深色底。 |
| `rimWidthPx` | `0.6–1.2` | 细外缘。 |
| `innerShadowWidthPx` | `3–7` | 内侧厚度线。 |
| `fresnelGain` | `0.08–0.18` | 边缘反射，不要全网白。 |
| `highlightGain` | `0.12–0.25` | 顶部方向性高光。 |

这些是起调值，不是验收常量。必须先看 1704×888 实机截图，再检查至少一种手机或更小窗口比例。

## 建议实施阶段

### 阶段 A：只验证几何和背景实时性

保留现有 blur，暂时不调外观。用高对比条纹、雪地边缘或树线穿过岛后，转动镜头并采样以下数据：

- 相机是否变化；
- `rect` 是否保持正确；
- 后处理开关是否保持 true；
- 岛外像素是否逐位不变。

这一阶段不要求好看，只证明“每帧用的是当前帧场景”。

### 阶段 B：只做 SDF、宽 epsilon 法线和 Snell

暂时关闭 tint 和大部分高光，只输出 refraction debug：

- 用竖线检查左右边缘；
- 用横线检查上下边缘；
- 看过紧凑胶囊、展开矩形、动画中间帧；
- 不出现中线接缝、圆角对角线折痕和大范围平移。

如果方向、比例如一还没有对，不要继续堆模糊和高光。

### 阶段 C：加色散和分层模糊

先单独打开 R/G/B 分离，再打开 9 点模糊。检查：

- 岛中心仍能辨认背景结构；
- 边缘有轻微压缩；
- 色散只在边缘可见；
- 亮天空和暗洞穴没有发灰矩形、黑边或过曝白圈。

### 阶段 D：加玻璃体与光照

按“主体 tint、细外缘、暗内缘、Fresnel、key highlight、echo”的顺序逐项打开。每项都能单独关闭，确认哪一层负责哪个视觉特征。

### 阶段 E：回接真实 HUD

恢复背景三态隐藏和后处理开关，验证紧凑、快捷菜单、组件编辑、目标信息、实体预览、容器、跟随、窗口缩放、HUD 隐藏和 UI 重建。不要为了 shader 调试改交互层级。

## 必须做的实机验收

### 背景与运动

- 静止看复杂场景：岛后画面确实来自当前背景。
- 只转镜头，不动岛：岛后纹理内容随镜头连续变化。
- 岛跟随实体或目标移动：折射轮廓紧贴真实控件，不落后一帧。
- 收起、展开、反向、过冲：边缘压缩区域和玻璃体一起改变尺寸，没有残留旧轮廓。
- 岛贴屏幕边缘：UV 被 clamp，但没有拉出屏幕另一侧的颜色。

截图和录屏之外，保留至少一组逐帧数据，例如 camera yaw/pitch、rect、view size 和 enable 状态。`.runtime/liquid-glass-motion.mp4` 当前是白帧，不能复用为证据。

### 视觉

- 明亮天空：不能变成奶白不透明块，文字仍清楚。
- 雪地：白字和天气图标可读，Fresnel 不把整条边缘吞掉。
- 树林、水边、建筑直边：边缘应有可辨认的压缩/折回，不能只有均匀模糊。
- 暗洞穴：玻璃体不能消失，也不能出现灰蒙矩形。
- 圆角：内外高光连续，没有方块状边角或法线折痕。
- 文字、图标、数量、纸娃娃：保持清晰，彩色边不扩散到 UI 内容层。

### 隔离与生命周期

- 岛外画面 A/B 差异为零或仅抗锯齿过渡内的可解释差异。
- hover/pressed 不闪回黑色实底。
- 打开聊天、背包、暂停菜单、切 HUD、退出重进时无悬空玻璃。
- 效果初始化、参数更新或背景恢复失败时，原背景能回来。
- 只关闭本项目后处理，不影响其他模组。

### 性能

- shader 修改后必须重启自己的测试世界；Python 热更不能证明 GLSL 已重新加载。
- 记录实际 shader/材质加载证据。`SetParameter` 返回 true 不等于 shader 编译正确。
- 桌面先记录紧凑和展开态的开启/关闭 FPS 或帧耗时。
- 有移动设备时再测 9 点采样、色散和 pow 的成本。没有设备就明确写“移动端未验收”，不要把桌面结果外推成手机结论。

## 失败与降级边界

可以接受的降级：

- 单 pass、9 点采样、无 mip LOD；
- 色散低于 1 像素或暂时关闭；
- 不做背景亮度自动反转；
- 不实现触摸放大和持续波动。

不能称为完成的降级：

- 只是更深或更浅的毛玻璃；
- 只是给现有 blur 加一条白边；
- 只做了整块 UV 平移；
- 只通过静态截图展示；
- 岛外像素发生变化；
- 背景不会随相机或场景更新。

如果网易 GLSL ES 100 编译器不接受某一公式，先换成显式展开和标量实现。不要因为移植失败就把物理折射删成 blur；报告具体编译错误和不支持语法，再选择近似。

## 最终交付给用户的内容

1. 实际改了哪些文件，为什么仍然保持单 pass。
2. 一张最终参数表，说明紧凑态和展开态如何共用短边比例。
3. 最终光路说明，特别是折射方向如何验证。
4. 测试结果、shader 重启证据、紧凑/展开/目标/容器截图。
5. 背景随相机变化的逐帧证据，以及岛外 A/B 差异。
6. 开/关性能数据和尚未验证的平台。

完成标准：用户在复杂背景前转动相机时，能清楚看见岛后的内容通过一个有厚度、有边缘压缩、有轻微色散和高光的玻璃，而不是一块实时移动的深色模糊贴图。文字和图标保持清晰，岛的运动与光学层同步，关闭后无残留。
