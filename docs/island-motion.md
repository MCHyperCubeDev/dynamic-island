# 灵动岛动效参考与调校

## 借鉴范围

保留解析阻尼弹簧、1/120 秒采样、引擎侧动画链及中断速度继承，增加展开、收回、
状态切换三种预设。老调用不指定预设时行为不变；具体参数和用法见 [island-api.md](island-api.md)。

预设的 response/damping 是本项目本地调校值，不是苹果原生常数，也没有通过 iOS
真机逐帧拟合。采样频率不等于实际渲染帧率。

## 资料依据

1. [Apple SwiftUI spring(response:dampingFraction:blendDuration:)](https://developer.apple.com/documentation/swiftui/animation/spring(response:dampingfraction:blendduration:))：
   描述弹簧替换时保留速度。通用默认值 0.5 / 0.825 并不代表灵动岛专用参数。
2. [DynamicNotchKit / DynamicNotchStyle.swift](https://github.com/mrkai77/DynamicNotchKit/blob/cd0b3e52d537db115ad3a9d89601f20e0bee8d27/Sources/DynamicNotchKit/DynamicNotch/DynamicNotchStyle.swift)：
   macOS 第三方库将出现、消失、状态转换分别设为 bouncy/snappy、smooth、snappy，
   duration 均为 0.4。本项目仅借鉴分场景思路，不复制代码，也不将 duration 当作 response。
3. [Fluid_DynamicIsland / ContentView.swift](https://github.com/pratikg29/Fluid_DynamicIsland/blob/052c786a8d3cac39a361908d9c71c71d83e90ed3/BlobIslandEffect/BlobIslandEffect/ContentView.swift)：
   iPhone 示例通过 Canvas 模糊和 alphaThreshold 制作融合效果，主要由滚动驱动。
   本轮不加入这种渲染效果，以免把宽高动画 API 扩展成特效渲染系统。
4. [Apple ActivityKit / Displaying live data](https://developer.apple.com/documentation/activitykit/displaying-live-data-with-live-activities)：
   原生 Live Activity 的系统时序不能由第三方复刻中的 spring 参数直接推断。

## 展开内容过渡

2026-11-11 查阅 [Apple HIG / Live Activities](https://developer.apple.com/design/human-interface-guidelines/live-activities)
的 Adding transitions and animating content updates 和 Expanded presentation：
展开时保持元素相对位置连续，内容更新可以使用默认替换过渡，也可以组合 opacity、
movement 和 scale；Live Activity 的系统与自定义动画最长两秒。
这不等于规定 compact → expanded 必须使用某组淡化时长和缩放比例。
[ActivityKit](https://developer.apple.com/documentation/activitykit/displaying-live-data-with-live-activities)
也说明增删内容视图会淡入淡出；[Motion](https://developer.apple.com/design/human-interface-guidelines/motion)
建议动画简短、准确，并允许取消。
网易 JSON UI 没有可验证的 UI transform scale 属性，因此这里采用同一设计意图的可移植实现：

- 直接对按钮三个背景状态的 image 和文字 label 使用 `alpha`，保留它们原来的透明度比例；
- 初次展开等待 100ms，再用 180ms 淡入；收回使用 140ms 淡出；
- 面板使用短距离 `offset` 让内容从略低位置进入、向下淡出；
- 四个按钮使用 `size` 从 `76×22` 到 `84×24`，提供克制的缩放感；
- 收回时先淡出，动画结束后才 `SetVisible(False)`；
- 淡入未完成、收回期间按钮关闭触摸，淡入完成后再恢复；
- 连点时按已播放进度生成反向动画，失效的结束回调不能改变新状态；
- 岛外壳裁剪子内容，按钮不会在外壳缩小时溢出；
- 动画注册或挂载失败时立即回到确定的可见性和尺寸状态。

上述时间和幅度均是项目调校值，不是 Apple 公开的灵动岛常数。
这不是 iOS 私有实现的逐帧复制；按钮尺寸动画不改变文字字形大小，文字使用淡入淡出。
动画由引擎侧播放，不添加逐帧 Python 定时器。固定数量的内容动画定义按 HUD 实例隔离，
在销毁时移除结束回调并注销定义。

本轮验证：58 项模拟单元测试通过，11 个业务脚本通过 Python 2 兼容语法解析，
UI JSON 通过严格解析。最初部署检查为 `can_apply:false`，随后进程占用消失，检查变为
`can_apply:true`，但两处全局包链接冲突仍在。实际 `run` 被 `pack_conflict` 拒绝，
失败会话为 `315901557e2f44e2aa572b7d1f91c36c`。
触摸/鼠标实机画面、实际帧率和 iOS 真机一致性未验收。

## 验证边界

2026-11-10：45 项单元测试通过，10 个业务脚本通过 Python 2 兼容语法解析，
2 个 UI JSON 文件通过严格解析。

回归测试覆盖预设参数、auto 分类、数值覆盖、旧调用兼容、混合轴变化、中断速度、
重复目标不重播、立即设尺寸以及非法参数无副作用。此前 24 项实机验收记录属于上一版，
不能自动当作新预设的实机或 iOS 一致性证明。

本轮尝试启动实机时被 `pack_conflict` 阻止：全局包目录中的
`behavior_pack_eheMQ28N`、`resource_pack_0g2CrQ48` 链接与受管部署 UUID 冲突。
未再次删除全局链接、修改包身份或绕过部署保护；新预设实机效果仍待确认。
