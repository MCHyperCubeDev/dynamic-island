# 灵动岛 Liquid Glass v10：恢复模糊强度

编写日期：2026-11-20。

v9 解决了 9 点单环模糊的块状感，但中心锐利占比 0.48 过高，整体观感偏清晰。
v10 保留 v9 的 13 点 Bilinear 采样核，增加平滑模糊的实际半径，并把中心锐利占比降到 0.24。

## 唯一修改

只改：
`resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`

- `interior_blur = clamp(EXTRA_VECTOR3.x * 1.60, 0.0, 6.0)`；
- 默认参数 `blur = 3.0` 时实际中心模糊约为 4.8 px；
- `center_clarity * 0.24` 代替 v9 的 `0.48`；
- 13 点三尺度核、Bilinear、capture、Snell、tone、轮廓和 Python 参数不变。

## 验收

- 中心树冠、石墙和地面应明显柔化，但保留明暗层次；
- 不能重新出现 v8 的单环重影和大块拼贴；
- 左右边缘继续有连续光学折射；
- shader 必须停止会话后重启原世界加载；
- 157 项测试通过，日志无 compile/link error。

## 最终交付记录（2026-11-20）

最终 fragment SHA-256：
`5441925246F9BA5AB90209D90DC32C3CFB98603435E38F0EC1F270B6CB694144`

源码与
`.mcpy/runtime/assembled/resource_pack/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`
的 SHA 完全一致。验证实例：
`3579a7cb-fbf0-445b-9df9-0a0e10144065`；验证会话：
`8945b694689b4b5b86fd9f4b052849bb`。

最终实机证据：

- `.runtime/liquid-glass-v10-expanded-on-final.png`
- `.runtime/liquid-glass-v10-expanded-off.png`
- `.runtime/liquid-glass-v10-left-ab-4x.png`
- `.runtime/liquid-glass-v10-right-ab-4x.png`
- `.runtime/liquid-glass-v10-center-ab-3x.png`
- `.runtime/liquid-glass-v9-v10-center-3x.png`
- `.runtime/liquid-glass-v10-evidence.json`

实机中中心天空与树林过渡明显柔化，树冠仍保留连续明暗层次；左侧天空高光
和右侧树冠在岛边缘都有连续弯折，岛外画面保持原样。没有重新出现 v8 的
单环重影和大块拼贴。`material` 仍为 `textureFilter: "Bilinear"`。

v10 ON/OFF 的整个岛内区域有 87.035% 像素变化超过阈值 3，平均绝对差为
29.220；中心区域有 90.133% 像素超过阈值，平均绝对差为 29.113。
v9 证据中有雨，v10 证据为晴天，因此
`liquid-glass-v9-v10-center-3x.png` 只用于比较模糊核观感，不能把像素差
解释成单纯版本差异。

`python -m unittest discover -s tests -v` 共 157 项通过。`engine.log` 与
`game.log` 按 compile/link 错误的双向精确正则检索均为 0 行。

运行验收结束后已恢复 `/gamerule doDaylightCycle true`，并保持玻璃开启、
灵动岛展开。当前验证范围仍为 Windows OpenGL 1704×888；19 次岛内纹理读取
在移动端和低端 GPU 上的成本尚未实测。
