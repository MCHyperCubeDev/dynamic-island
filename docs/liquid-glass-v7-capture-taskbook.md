# 灵动岛 Liquid Glass v7：边缘捕获折射任务书

编写日期：2026-11-20。

本任务只解决一个事实：v6 的 Snell 位移存在，但实机上看不出光学折射。不要继续换 tint、加白边或把中心磨得更糊来冒充结果。

## 基线

- 唯一要修改的代码：
  `resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`
- 基线 SHA-256：
  `339B2FA1FC90A46FFB384ACD67842DE1928D94454D11CDF3B92C22C7E96540F4`
- v6 的真实问题：
  - 现有 3D 法线和 `refract()` 只产生约 1–2 px 的窄边位移。
  - `max_displacement = clamp(short_side * 0.085, 6.0, 18.0)` 会把真正的边缘捕获距离再次截断。
  - 画面里主要是中心 9-tap 模糊和亮度压缩，看不到连续背景被拉进边缘后折回。
- Oliver v2 的完整快照：
  `.runtime/liquid-reference/oliver-full/src/v2-shaders.js`
- 其默认值：
  `.runtime/liquid-reference/oliver-full/src/v2-material.js`

## 不改部分

- 不改 Python、material、JSON UI、协议、UUID 或参数名。
- 继续使用 `EXTRA_VECTOR1/2/3`、`TEXTURE_0`、现有圆角 SDF 和岛外提前返回。
- 不引入动态数组、时间噪声、额外 pass 或依赖 mip LOD。
- 本补丁先保留 `REFRACTION_DIRECTION = 1.0`。方向 A/B 由主模型在看清楚 capture 后决定。
- 在边缘捕获已经可见之前，不改 key light、fill、hairline、inner line、body tint 和亮度压缩。

## 必须移植的光学结构

### 1. 独立的边缘捕获域

可见轮廓继续用现有精确 `rounded_box()`。另写一个只给光学法线用的软 SDF，避免圆角内部的真实 SDF 梯度在两条轴之间突然切换。

```glsl
float soft_max(float a, float b, float k) {
    return 0.5 * (a + b + sqrt((a - b) * (a - b) + k * k))
        - k * 0.5;
}

float rounded_box_optical(
        vec2 point, vec2 half_size, float radius, float softness) {
    vec2 offset = abs(point) - half_size + vec2(radius);
    float inner = min(
        soft_max(offset.x, offset.y, softness),
        0.0);
    return inner
        + length(max(offset, vec2(0.0))) - radius;
}
```

用现有宽 epsilon 对该场求梯度，得到 `optical_outward`。在轮廓处仍使用精确 SDF 的 `outward`，向内再过渡：

```glsl
float capture_support = max(8.0, min(half_size.x, half_size.y) * 0.21);
float capture_x = clamp(inside_depth / capture_support, 0.0, 1.0);
float optical_mix = smoothstep(0.12, 0.55, capture_x);
vec2 bend_normal = normalize(
    mix(outward, optical_outward, optical_mix));
```

这层过渡必须保留。轮廓像素沿真实 SDF 法线退出；如果一开始就用光滑场，胶囊两端和圆角会出现方向偏折或折痕。

### 2. 强制捕获拉力

捕获距离按短边比例计算，不能继续被旧的 6–18 px 上限压扁：

```glsl
float capture_profile = pow(1.0 - capture_x, 1.64);
float lens_gain = clamp(max(EXTRA_VECTOR3.y, 0.0) * 0.5, 0.0, 1.5);
float capture_distance =
    short_side * 0.14 * 1.24 * lens_gain * capture_profile;
```

`EXTRA_VECTOR3.y` 当前默认值为 `2.0`，所以 `lens_gain = 1.0`，紧凑态边缘捕获峰值约为 `short_side * 0.1736`。它必须在 `capture_support` 内快速衰减，形成单侧折叠，而不是把整个岛平移。

保留现有 Snell 位移作为较宽、较浅的透镜层，但要把最终位移上限改为：

```glsl
float max_displacement = clamp(short_side * 0.24, 10.0, 44.0);
```

在 SDF 梯度无效的胶囊中线继续使用 `axis_fade`，不要接受胶囊中间出现竖线。

### 3. 合成采样位置

现有 `refraction_offset()` 已返回向内位移时，增加同一方向上的捕获项：

```glsl
vec2 capture_shift =
    bend_normal * (-1.0) * capture_distance * axis_fade;

displacement_r += capture_shift;
displacement_g += capture_shift;
displacement_b += capture_shift;
```

色散继续由原 R/G/B IOR 小差产生。不要把 capture 单独乘成大面积 RGB 分离，否则会变成彩虹描边。

这里只能先构造一次物理向内位移。最终位移仍由
`REFRACTION_DIRECTION` 统一翻转。若 `capture_shift` 也乘
`REFRACTION_DIRECTION`，后面的统一翻转会把它乘第二次，使捕获项在
`+1/-1` 两次候选里都保持向内；这种 A/B 无效，不能用于定方向。

采样顺序保持：

1. 用捕获后的 R/G/B UV 读 sharp backdrop；
2. 用绿色捕获 UV 做现有低采样模糊；
3. 外缘按 `rim_sharp` 偏向 sharp，向内偏向 soft；
4. 再做现有 echo、body 和光照。

### 4. 中心保真

边缘捕获可见前只允许做两件事：

- 确认 `interior_blur` 仍来自现有参数，默认不超过 4.5 px；
- 确认中心没有整块 UV 平移。

如果中心仍然发灰，记录原因，但不要在本补丁里重写亮度压缩和 tint。先让用户看出“边缘背景被连续拉开并折回”，再处理材质观感。

## 实现模型交付要求

1. 只改 fragment，先检查基线 SHA。
2. 提交改动后的完整 SHA。
3. 静态搜索并确认：
   - 有 `capture_profile`、`capture_distance`、`bend_normal`；
   - 旧 `max_displacement` 已提高；
   - Python/material/资源身份没有被改。
4. 安装后必须真实重启游戏；不做热更冒充 shader 重载。
5. 日志不得有 shader compile/link error。
6. 主模型负责最终方向和视觉验收。实现模型不得凭截图外的公式宣称“已有折射”。

## 主模型实机验收

使用固定 `noon`、固定用户机位和高对比场景。常驻态与展开态各拍同机位 ON/OFF。

硬门槛：

- 高对比直边穿过左右、上下边缘时，至少约 3 个物理像素的连续位移；“整块平移”不算。
- 收缩到原截图 50% 后，仍能看出一条宽而连续的边缘捕获带。
- 中心仍可辨认建筑、地面或实体结构，不能只剩均匀灰雾。
- 白字在亮天空、沙地和暗背景上清楚。
- 轮廓不能退化成整圈白描边。
- 只转镜头时，捕获内容跟随当前帧变化。
- 后处理关闭后恢复原图；岛外像素不变。
- 对比 `REFRACTION_DIRECTION = +1/-1` 后只保留实机胜者。

只做到 blur + tint + 白边，继续判失败。

## 最终交付记录（2026-11-20）

> 后续 v9 已调整模糊核与中心清晰度；当前 fragment SHA、截图和测试结果以
> `liquid-glass-v9-blur-kernel.md` 为准。本节保留 v7/v8 光学验收历史。

- 最终 fragment SHA-256：
  `AD201FF2B90122C1373E713383527F095550E11A770693A1CB8FD9603262629C`
- 运行目录
  `.mcpy/runtime/assembled/resource_pack/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`
  的 SHA-256 与源码完全相同。
- 验证实例：`3579a7cb-fbf0-445b-9df9-0a0e10144065`。
- 验证会话：`6dba1fcc15d04540a184c3241882d839`。
- 最终方向：`REFRACTION_DIRECTION = +1.0`。向内采样在实机中形成连续边缘捕获；
  `-1.0` 曾出现大片黑带和重复轮廓，未采用。
- capture 与 Snell 合计约 15 次纹理采样。最终源码保留软光学 SDF、
  `capture_support`、`capture_profile`、`capture_distance` 和统一的最终方向翻转。

最终实机证据：

- `.runtime/liquid-glass-v8-final-expanded-on.png`
- `.runtime/liquid-glass-v8-final-expanded-off.png`
- `.runtime/liquid-glass-v8-final-turned-on.png`
- `.runtime/liquid-glass-v8-final-turned-off.png`
- `.runtime/liquid-glass-v8-final-compact-on.png`
- `.runtime/liquid-glass-v8-final-live.png`
- `.runtime/liquid-glass-v8-final-turned-left-ab-4x.png`
- `.runtime/liquid-glass-v8-final-turned-right-ab-4x.png`
- `.runtime/liquid-glass-v8-final-turned-center-ab-3x.png`
- `.runtime/liquid-glass-v8-final-follow-left-4x.png`

只旋转视角、不移动玩家后，岛内从石墙/沙地变为树叶与盔甲架，说明捕获读取的是当前帧。
左边缘天空/石墙交界连续弯折，右边缘树叶与石墙发生可见错位；中心仍可辨认墙块、地面和实体。

像素统计保存在 `.runtime/liquid-glass-v8-final-evidence.json`：

- 转动后的 ON/OFF 对比中，岛内 71.713% 的像素变化超过阈值 3；
- 岛内平均绝对差为 9.708；
- 仅转镜头时，岛内平均绝对差为 22.685；
- 岛外动态粒子较少的静态区域有 99.442% 像素完全一致。

当前 `engine.log` 与 `game.log` 中没有该 shader 的 compile/link error。
完整回归 `python -m unittest discover -s tests -v` 共 157 项通过。

边界：当前只验证了 Windows OpenGL 实机与固定测试场景；移动端、极老 GPU、极端亮度场景和长期性能尚未验证。
