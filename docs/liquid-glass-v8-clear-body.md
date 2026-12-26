# 灵动岛 Liquid Glass v8：透明主体与中心保真

编写日期：2026-11-20。

v7 已证明边缘 capture 折射存在，向内方向实机胜出。当前剩余失败点不是折射，而是全岛固定的 `0.58 * color + 0.13` 亮度压缩把背景结构压成灰雾，展开态仍像磨砂板。

## 唯一修改

只改：
`resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`

保持 v7 的 capture、软光学法线、方向 `+1.0`、采样数量、tint、hairline、inner line 和 Python/material 不变。

## 亮度映射

新增一个按背景亮度选择的自适应映射，并同时用于 `transmitted` 和 `environment`：

```glsl
vec3 glass_tone(vec3 color) {
    float light = smoothstep(
        0.28, 0.78, dot(color, vec3(0.2126, 0.7152, 0.0722)));
    vec3 dark_tone = color * 1.04 + vec3(0.015);
    vec3 light_tone = color * 0.76 + vec3(0.035);
    return mix(dark_tone, light_tone, light);
}
```

替换现有两行：

```glsl
transmitted = transmitted * 0.58 + 0.13;
environment = environment * 0.58 + 0.13;
```

为：

```glsl
transmitted = glass_tone(transmitted);
environment = glass_tone(environment);
```

要求：

- 亮天空和高亮地形仍被轻微压暗，白字可读；
- 中灰和暗部不再被抬到同一条灰板上；
- 中心建筑、地面和实体轮廓的明暗差保留；
- 不改 `interior_blur`，本轮先单独验证亮度映射。

## 验收

使用 v7 相同 noon、机位和 ON/OFF 截图：

- 展开态中心能辨认石墙转角、地面色块，不再整块灰蒙；
- 左右边缘仍有 v7 的连续 capture 弯折；
- 亮天空与暗洞穴里白字仍清楚；
- 岛外保持原样；
- shader 必须经停止后同一世界重新 `run` 加载，不能靠热更。

只做到“更透但看不出来”或“更清楚但折射消失”都算失败。

## 最终验收（2026-11-20）

> 后续 v9 已针对稀疏 9 点模糊核产生的块状观感继续修正；当前实现以
> `liquid-glass-v9-blur-kernel.md` 为准。本节保留为 v8 历史验收记录。

最终 SHA-256：
`AD201FF2B90122C1373E713383527F095550E11A770693A1CB8FD9603262629C`

`glass_tone()` 已同时用于 `transmitted` 和 `environment`，旧固定映射
`color * 0.58 + 0.13` 已移除。源码、运行目录和当前会话加载版本一致。

展开态同一机位 ON/OFF 显示：

- 中心石墙转角、沙块和盔甲架仍可辨认；
- 左边缘天空/石墙交界有连续弧形弯折；
- 右边缘树叶、石墙和蓝色粒子被边缘捕获带拉伸；
- 亮天空仍被轻微压暗，白色文字清楚；
- 关闭玻璃后恢复锐利原景。

只把视角从 yaw `64.248`、pitch `40.0` 转到 yaw `88.248`、pitch `27.0`
后，玻璃内背景从石墙/沙地更新为树叶与盔甲架。玩家位置不变
`(564.30, 70.00, 1284.85)`。

最终截图与量化结果见 v7 任务书的“最终交付记录”。157 项回归测试通过，
日志无该 shader 的 compile/link error。

验证范围仅为 Windows OpenGL 实机；移动端性能、极老 GPU 和更多背景亮度组合仍未覆盖。
