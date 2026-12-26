# 液态玻璃通用接口

液态玻璃现在由 `behavior_pack_eheMQ28N/LiquidGlass/__init__.py` 独立提供。
灵动岛只是它的一个调用者，其他 JSON UI 控件可以复用同一套绑定方式。

```python
import mod.client.extraClientApi as clientApi
from LiquidGlass import LiquidGlassManager

glass = LiquidGlassManager(clientApi.GetLevelId())
surface = glass.Attach(
    screen_node,
    "/root/panel",
    backgrounds=[
        ("/root/panel/default", 1.0),
        ("/root/panel/hover", 1.0),
        ("/root/panel/pressed", 1.0),
    ],
    radius=12.0,
    opacity=0.9,
    visible=lambda: clientApi.GetTopUI() == "hud_screen",
)

# 在 GameRenderTickEvent 中调用一次；控件移动、缩放、显隐会自动跟随。
glass.Update()

# 单独改变玻璃参数。
surface.SetOpacity(0.75)
surface.SetRadius(16.0)
surface.SetVisible(False)
surface.SetVisible(True)

# 销毁当前界面时释放它的绑定。
glass.DestroyForScreen(screen_node)

# 单独移除一个绑定也可以用 glass.Detach(surface)。
# 仅在整个客户端系统退出时销毁共享管理器。
glass.Destroy()
```

`Attach()` 注册失败返回 `None`；只有注册成功且该帧参数更新成功，才会隐藏背景。
修改句柄前先确认它不是 `None`。非法路径、重复绑定及非有限参数会抛出 `ValueError`。
`SetVisible()` 只控制玻璃；UI 本身的显隐仍由 UI 控件控制。

`screen_node` 必须是拥有该控件的 `ScreenNode`，`path` 是绝对控件路径。
`backgrounds` 只填写玻璃控件内部原本用于绘制底图的状态节点；启用玻璃时这些
节点会被设为透明，关闭或销毁时恢复原 alpha，控件本身和文字内容仍保持可交互、清晰。

`opacity` 与 `visible` 可以是值，也可以是无参函数。每个绑定会读取最新的
`GetGlobalPosition()`、`GetSize()` 和屏幕视口，所以不需要把尺寸、动画坐标复制到
玻璃模块里。隐藏父节点也会停用玻璃；半离屏时保留原轮廓裁切，全离屏则停用。
`SetRadius()` 只改变圆角，模糊强度仍由 shader 的固定玻璃参数控制。
原背景 alpha 没有通用读取接口，需要通过 `(path, alpha)` 明确传入恢复值；
单独传背景路径时恢复为 `1.0`。若只绑定一张 image 的区域，请用外层 panel 作为
玻璃控件、image 作为其背景子节点，避免把整个控件和内容一起隐藏。

同一 `level_id` 取得的是同一个管理器，HUD、弹窗等调用者共享注册和渲染管理。
一个客户端系统监听 `GameRenderTickEvent` 并更新一次即可；本项目已经在
`hp_dynamicislandC.OnGameRenderTick` 接入，其他 UI 只需要 `Attach()` 和销毁清理。
不要从其他界面调用共享管理器的 `Destroy()`，那会移除所有界面的玻璃。

每个控件拥有独立的四 pass 后处理，实例间通过 `PostPassResultToOtherPass` 将前一块
玻璃合成图送到后一个实例的 `TEXTURE_3`，区域外保留前一块的结果。合成顺序按
引擎实例注册顺序，释放后复用原槽位，不等于 JSON UI 的 `layer` 顺序。
当前适合少量同时显示的玻璃控件，每新增一块都有半分辨率模糊和全屏合成成本。
没有承诺无限数量或自动融合玻璃形状。

它处理的是游戏场景背景，原生 UI 继续画在玻璃上面，不会获取其他 UI 的图像。
父控件的滚动裁剪、任意旋转、JSON UI 层级遮挡不在当前自动支持范围内。
弹窗需要使用与该弹窗匹配的 `visible` 条件，避免被其他界面覆盖后玻璃仍留在场景上。

实现沿用既有材质和 GLSL 资源名，独立 Python 包不依赖 `DislandScript`。
迁移其他 AddOn 时，需要同时带上 `LiquidGlass/`、两份 GLSL 与 `postprocess.material`
中的两项材质定义，以及渲染帧监听和客户端销毁清理。
已查阅的 SDK 没有删除已注册后处理的接口，`Detach()` 因此会禁用并回收槽位，
反复开关界面不按次数增加实例；槽位总数由会话中同时绑定数量的峰值决定。

## 游戏内开关

`/liquid_glass off` 关闭灵动岛的液态玻璃并恢复原底图，`/liquid_glass on` 重新开启。
只影响执行指令的玩家；切换维度、重新进入世界后都保持上次的选择，首次使用默认开启。

网易通用设置页（暂停菜单 → 模组设置 → 灵动岛）提供同样的功能：“液态玻璃”开关等同于
`/liquid_glass`，“调试界面”按钮等同于 `/island_debug`。开关与指令共用引擎保存的同一个值。

上架前需把 `DislandScript/config.py` 的 `SettingItemId` 换成开发者平台上本模组的 ItemID，
正式客户端按它查找设置页里的模组信息；名称和图标参数只在开发环境中生效。

图形模式为灵动视效或光追（仅渲染龙提供）时自动关闭，切回后恢复指令设定的状态；
此时 `/liquid_glass on` 不会强制开启。渲染龙的“花式”“简单”模式目前没有公开接口可以识别，
需要手动执行 `/liquid_glass off`。

## 本次验证

- `python -m unittest discover -s tests -v`：175 项通过，其中 17 项针对通用玻璃接口，
  覆盖多区域连接、位置/尺寸/缩放跟随、父节点显隐、失败回退、释放恢复和槽位复用。
- `python tests/check_liquid_glass_render.py`：Chromium WebGL 执行实际合成 GLSL，
  分离与重叠区域、透明度归零、直角形状共四项通过，区域外像素无变化。
  这里使用受控输入纹理，验证 shader 合成而不证明网易引擎的纹理绑定。
- 原有六项高光检查、14 项密集 Gaussian 检查通过；`mcpy build` 成功，
  构建包含独立 `LiquidGlass` 包。
- 未完成本次游戏实机验证：原实例要求的 `3.10.0.448891` 已不在可用引擎列表；
  显式选择已安装的 `3.10.0.467018` 后，部署检查返回 `occupancy_unknown`，
  指出一个没有可核验会话归属的运行中游戏进程。未关闭该进程或绕过占用保护。
  待相关游戏正常保存退出后，重开当前项目验证新参数、跨实例纹理连接和真实画面。
