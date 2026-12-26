# 灵动岛 Liquid Glass v11：对齐 iOS 26 Regular 模糊

编写日期：2026-11-20。

## 校准目标

本地 iOS 26 Liquid Glass 参考实现给出：

- `regular.blurRadius = 24 pt`；
- `clear.blurRadius = 12 pt`；
- `thick.blurRadius = 40 pt`。

当前灵动岛使用 `regular`，目标模糊半径固定为 `24 pt`。当前窗口 UI 缩放为
3 倍，因此物理采样跨度约为 `72 px`。这比 v10 的 4.8 px 明显更接近 iOS
系统材质。

## 实现路线

不再把 13 个稀疏点直接铺到更大的半径上。v11 使用三遍后处理：

1. `1/4` 分辨率横向 9 点 Gaussian；
2. `1/4` 分辨率纵向 9 点 Gaussian；
3. 全分辨率 Liquid Glass 合成，模糊纹理双线性放大。

这样宽模糊由降采样、分离式 Gaussian 和双线性重建共同完成，不会出现
v8 的环形重影或大块拼贴。

## 修改范围

- `resource_pack_0g2CrQ48/materials/postprocess.material`
- `resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass.fragment`
- `resource_pack_0g2CrQ48/shaders/glsl/hp_dynamicisland_liquid_glass_blur.fragment`
- `behavior_pack_eheMQ28N/DislandScript/client/liquid_glass.py`

Python 只增加后处理 pass 和修改 `blur` 的单位/默认值，不改 UI、布局、协议或
光学参数。

## 验收

- 中心背景达到 iOS Regular 量级，建筑和实体只保留色彩及明暗方向；
- 岛边缘仍能看出连续折射，不能全岛均匀模糊；
- 左右转动镜头时背景实时变化；
- 不出现单环重影、马赛克块或 1/4 分辨率方格；
- shader 必须停止会话后重开世界加载；
- 157 项测试继续通过，日志无 compile/link error。

## 基线

v10 fragment SHA-256：
`5441925246F9BA5AB90209D90DC32C3CFB98603435E38F0EC1F270B6CB694144`
