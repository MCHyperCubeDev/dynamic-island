# 灵动岛 Liquid Glass v9：去除马赛克式模糊

编写日期：2026-11-20。

## 问题判断

当前 material 的 `TEXTURE_0` 已经配置为 `Bilinear`，不是最近邻采样。
画面里的块状、重影式“马赛克玻璃”主要来自以下组合：

- `sample_backdrop()` 只有 9 个稀疏采样点，中心权重 0.28，其余 8 点几乎落在同一外环；
- `blur` 默认值为 3 px，在 Minecraft 的大色块纹理上会直接保留块边；
- 中心区域完全使用这张稀疏模糊结果，缺少原始锐利细节。

只把 sampler 从 Nearest 改成 Bilinear 不会解决问题，因为当前已经使用 Bilinear。

## 修改范围

唯一修改：
`resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`

不改 Python、material、JSON UI、参数名、轮廓 SDF、capture、Snell 方向或亮度映射。

## 新模糊核

将 9 个单环采样改为 13 个三尺度采样：

- 中心权重 `0.20`；
- 内十字位于 `0.42 * blur`，每点权重 `0.09`；
- 对角环位于 `0.72 * blur`，每点权重 `0.07`；
- 外十字位于 `1.00 * blur`，每点权重 `0.04`。

权重合计必须为 1.0。继续使用 material 的 Bilinear 过滤，不依赖 mipmap、LOD 或额外 pass。

## 中心清晰度

保持边缘使用经过捕获和折射的锐利背景，中心则把 48% 的原始折射背景与
52% 的柔和背景混合。这样不会靠降低整块透明度来掩盖模糊，中心仍保留墙块、
地面和实体轮廓。

## 实机验收

必须真实停止会话，再启动原世界并 `runtime install`，不能靠 shader 热更。

- material 仍为 `Bilinear`；
- 默认 `blur = 3.0`；
- 边缘捕获与 ON/OFF 光学弯折仍存在；
- 中心不再出现明显环形重影和大块拼贴；
- 只转镜头时背景仍实时更新；
- 157 项测试通过；
- 日志无 shader compile/link error。

## 最终交付记录（2026-11-20）

最终 fragment SHA-256：
`42F09967995867B158872E89832D9240B244342AC9EA4CCBC6FB4A68A8FEC6A0`

> v10 已继续加强实际模糊半径并降低中心锐利占比；当前源码、截图和验收结果以
> `liquid-glass-v10-blur-strength.md` 为准。

源码与
`.mcpy/runtime/assembled/resource_pack/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`
的 SHA 完全一致。验证会话：
`d0907cffafa84a2d8744c5210114a23c`。

最终实机证据：

- `.runtime/liquid-glass-v9-expanded-on-final.png`
- `.runtime/liquid-glass-v9-expanded-off.png`
- `.runtime/liquid-glass-v9-kernel-compare-3x.png`
- `.runtime/liquid-glass-v9-left-ab-4x.png`
- `.runtime/liquid-glass-v9-right-ab-4x.png`
- `.runtime/liquid-glass-v9-center-ab-3x.png`

13 点核的权重合计 1.0，`material` 仍为 `textureFilter: "Bilinear"`。
默认 blur 仍为 3 px。实机中中心树冠、盔甲架和地面不再被单环采样压成大块灰糊，
右侧树冠及盔甲架仍保留明显的连续边缘折射。

`python -m unittest discover -s tests -v` 共 157 项通过。当前验证范围仍为
Windows OpenGL 1704×888；移动端和低端 GPU 的 19 次岛内纹理采样成本尚未实测。
