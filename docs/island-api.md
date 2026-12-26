# 灵动岛客户端控件 API

## 接入

保留行为包 `DislandScript/client/island_api.py`、`island_spring.py`，以及资源包
`ui/dynamic_island.json`、`textures/ui/dynamic_island_capsule.png`。
资源包 `_ui_defs.json` 必须登记 `ui/dynamic_island.json`。API 不依赖调试面板、
服务端或 mcpywrap。游戏代码兼容 Python 2.7，仅可在客户端 UI 线程调用。

```python
# -*- coding: utf-8 -*-
import mod.client.extraClientApi as clientApi
from DislandScript.client.island_api import AddIsland, DestroyIslands

ScreenNode = clientApi.GetScreenNodeCls()

class ExampleScreen(ScreenNode):
    def Create(self):
        # 宿主 JSON 需事先定义 /main_panel/content 面板。
        self.island = AddIsland(
            screen=self,
            parent_path="/main_panel/content",
            name="my_island",
            width=66, height=25,
            anchor="center", offset=(0, 0),
            transparency=0.0)

    def Expand(self):
        if not self.island.SetSize(198, 108, preset="expand"):
            print("island animation failed")
        self.island.SetTransparency(0.35)

    def CollapseImmediately(self):
        self.island.SetSize(66, 25, animated=False)

    def Destroy(self):
        # 必须接入宿主生命周期；API 不替换宿主 Destroy 方法。
        DestroyIslands(self)
        self.island = None
```

宿主 JSON 的对应父控件示例：

```json
{
  "main_panel": {
    "type": "panel",
    "size": ["100%", "100%"],
    "controls": [
      {"content": {"type": "panel", "size": [240, 140]}}
    ]
  }
}
```

生成路径为 `/main_panel/content/my_island`。在 `Create()` 或父控件已生成后添加，
不在 `__init__()` 中添加。API 不另建 screen，不修改宿主输入模式。

## 接管 HUD 顶部区域

本项目已提供 `DislandScript.client.IslandHUD.IslandHUD` 作为 HUD 接入示例。
客户端初始化完成后会用 `CreateUI(ModName, "island_hud", {"isHud": 1})` 创建它，
并把灵动岛挂到 HUD 自定义内容下的
`/variables_button_mappings_and_controls/safezone_screen_matrix/inner_matrix/`
`safezone_screen_panel/root_screen_panel/island_host`。
顶部原生按钮由客户端 `Hide*GUI(True)` API 隐藏。
点击 HUD 灵动岛会用 `expand` 预设展开到 `198×108`。
展开后点击岛外会用 `collapse` 预设收回到当前组件所需的尺寸，最小 `66×25`，
再次点击岛可重新展开。
透明外部点击层位于岛下方，仅展开时显示，设置 `isSwallow=False` 允许事件穿透到世界。
展开区域提供两行四个按钮，点击操作前收回灵动岛：

| 按钮 | 客户端接口 |
| --- | --- |
| 聊天 | `clientApi.OpenChatGui(True)` |
| 游戏菜单 | `clientApi.OpenPauseGui(True)`，对应 Esc 暂停菜单 |
| 第三人称 | `CreatePlayerView(clientApi.GetLocalPlayerId()).SetPerspective(1)`，切到背面第三人称 |
| 折叠菜单 | `clientApi.OpenFoldGui()` |

按钮挂在 HUD 岛的 `/island/actions` 子树，只在展开时显示；通用 `AddIsland()` 不添加这些按钮。

## HUD Widget

默认态提供一个随内容尺寸变化的紧凑组件槽位，客户端启动后显示实时帧率 `XX FPS`。
准心指向方块或实体时自动展开，顶部保留 FPS 并持续刷新；目标信息首行显示名称和类型，
第二行显示 identifier，右侧显示原生物品或纸娃娃预览。目标信息态的宽高
按实际文字和控件内容动态包裹。点击岛展开到至少 `198×108`，点击底部“编辑组件”，可用左右
按钮选择已注册的组件，再编辑其内容。
“应用”替换当前组件并收回；“清空”移除组件并收回；“返回”回到快捷按钮。
点击岛外放弃未应用的修改并收回。快捷菜单展开时紧凑槽位隐藏，目标信息展开时仍显示。

本轮只在当前 HUD 实例内保留选择和配置，重新启动客户端后恢复帧率组件。
内置文字组件限制为 32 个字符，岛的尺寸随组件内容自动适配。
Widget 使用真实 JSON UI 控件，未创建额外 screen，也没有锁定玩家移动。

### 实时帧率组件

`DislandScript/client/fps_widget.py` 是一个通过 `RegisterWidget` 接入的动态组件示例，
复用 `dynamic_island.widget_text` 的平滑字体和居中布局。
客户端在 HUD 创建后注册并插入 `fps`，通过客户端系统 `Update` 每 0.5 秒读取一次
`GameComponentClient.GetFps()`，四舍五入为整数并显示为 `60 FPS`。
只在数字变化时修改现有标签，不重建控件；切换、清空组件或销毁 HUD 后停止读取。
在“编辑组件”中选择“实时帧率”并应用，可以重新装回，帧率组件没有可编辑字段。
此示例直接更新自身标签，没有新增通用 `UpdateWidget` 或数据订阅机制。

### 准心目标信息组件

`DislandScript/client/target_info_widget.py` 每 0.1 秒检查准心，距离上限 15 格。
命中时展开目标面板，移开 0.25 秒后收回。顶部 FPS 保留原组件，岛尺寸随内容调整。
连续对准同一 identifier 的普通方块达到 3 秒时自动收回；换坐标仍累计时间，
换方块类型或移开准心后重新计时。容器方块不受此限，等待服务端确认容器类型期间也不提前收回。
菜单、聊天、背包和组件编辑优先于准心信息。
对准实体或掉落物时，岛会根据目标脚底、包围盒高度与相机视角投影到上方；
掉落物可通过准星射线附近的客户端实体检测选中，遮挡在方块后的掉落物不会显示。
对准容器时则投影到方块上方，两者移动时共用平滑跟随动画。
目标移开或切到普通方块后，岛回到屏幕顶部。

收缩态使用帧率组件时，右侧显示实时天气图标（晴天、雨、雪或雷暴），
宽度随帧率文字增加；对准目标、打开菜单或切换其他组件时隐藏。
天气由服务端每五秒同步一次，雪依据当前玩家所在群系判断；
非主世界不显示天气图标。
四个天气图标使用 16 帧、8 FPS 的原生 `flip_book` 循环，单帧 20×20，
按从左到右排列成 320×20 的单行图集（不能使用竖排图集），
图集由 `captures/separated_icons/animate_weather.py` 从现有素材生成。

目标面板只保留名称和 identifier 两行文字。掉落物由服务端读取实际物品信息，
显示物品的名称、identifier 和原生物品图标；方块也显示原生物品图标，
有附魔数据时保留光效；实体显示绑定实际实体的纸娃娃。
普通目标按最低可用等级显示各档推荐工具，和装备、手持物一起用图标展示；
图标每行最多六个，总共最多 54 个。对准箱子等容器时，岛在方块上方显示
名称、identifier 和按实际槽位排列的物品格；每个有物品的格子在图标右下角显示数量，
包括单件的 `1`，空格不显示数字。空容器也显示空格，双箱最多六行。
详情、品质文字、非容器物品数量和交易不在面板中显示。

血量用空心、整心和半心表达，每行最多十颗。最大生命超过 40 时按比例映射到
二十颗心。护甲用整甲和半甲，最高显示十枚。没有对应数据时隐藏图标行。
服务端仍通过 `RequestTargetInfo` / `UpdateTargetInfo` 提供目标数据。

在 HUD 创建完成后获取实例：

```python
import mod.client.extraClientApi as clientApi

hud = clientApi.GetUI("hp_dynamicisland", "island_hud")
if hud is not None:
    hud.InsertWidget("text", {"text": u"正在建造"})
```

### `hud.RegisterWidget(key, title, template, editor_template=None, render=None, load=None, read=None)`

- `key` 是唯一的英文标识符；`title` 是编辑器中的显示名。
- `template` 为 `namespace.control` 格式的紧凑控件模板，在 `widget_slot` 中创建。
- `editor_template` 是可选的编辑控件模板，在 `174×38` 编辑区内创建；无编辑模板也可选择应用。
- `render(screen, path, data)` 给新紧凑控件设置内容。
- `load(screen, path, data)` 给新编辑控件加载配置。
- `read(screen, path, data)` 读取编辑结果，返回配置 `dict`。
- 三个回调都是可选的普通客户端函数；`path` 指向本次创建的模板根节点。
  只允许在回调提供的子树内设置控件，数据使用简单字典；回调不能修改其他 widget。
- 新注册的组件会加入左右选择列表。重复 key、非法模板和非函数回调抛出 `ValueError`。
- 紧凑控件应是纯展示内容；内部不要添加抢占岛点击的交互子控件。

例：在自己的已登记 UI JSON 中定义 `my_widgets.compact` 和 `my_widgets.editor`，
其中紧凑模板有一个 `/label`，编辑模板有一个真正的 edit_box `/value`：

```python
def render_status(screen, path, data):
    screen.GetBaseUIControl(path + "/label").asLabel().SetText(
        data.get("text", u"待办"))

def load_status(screen, path, data):
    screen.GetBaseUIControl(path + "/value").asTextEditBox().SetEditText(
        data.get("text", u"待办"))

def read_status(screen, path, data):
    text = screen.GetBaseUIControl(path + "/value").asTextEditBox().GetEditText()
    if text is None:
        raise ValueError("could not read widget input")
    return {"text": text}

hud.RegisterWidget("status", u"待办", "my_widgets.compact", "my_widgets.editor",
                   render_status, load_status, read_status)
hud.InsertWidget("status", {"text": u"建造基地"})
```

### `hud.InsertWidget(key, data=None)` / `hud.ClearWidget()`

- `InsertWidget` 创建新的展示控件、调用 render，然后才移除旧控件，成功返回 `True`。
  未知 key、非字典 data 抛出 `ValueError`；引擎创建或删除失败返回 `False` 并保留旧选择。
- `ClearWidget` 成功返回 `True`，重复清空也返回 `True`；删除失败返回 `False`。
- Widget 生命周期归 HUD 所有，销毁 HUD 时连同槽位、编辑控件一起移除。
- 该机制属于 `IslandHUD`，不会给通用 `AddIsland()` 自动添加 widget 或编辑按钮。

### `hud.RegisterJsonWidget(definition)`

当 Widget 的内容可以用 JSON 控件树表达时，可以只写 JSON 控件和字段路径，
不为每个 Widget 编写三个 Python 回调。JSON UI 负责完整视觉布局，Python 只负责把
编辑器字段同步到紧凑态字段。

```python
hud.RegisterJsonWidget({
    "key": "status",
    "title": u"状态",
    "template": "widget_examples.status_compact",
    "editor_template": "widget_examples.status_editor",
    "fields": [{
        "name": "text",
        "compact": "label",
        "editor": "value",
        "default": u"状态",
        "max_length": 32
    }]
})
```

`compact` 和 `editor` 是相对于各自模板根节点的子控件名称。
当前声明式字段支持 `type: "text"`（默认值），紧凑态控件使用 `label`，
编辑态控件使用 `dynamic_island.smooth_text_edit_box`（继承 `common.text_edit_box`）。
岛内文字统一使用 JSONUI 的 `"font_type": "smooth"`；自定义组件的 label 也需设置该属性，
输入框复用上述模板即可同时覆盖正文和占位提示。该属性只切换引擎已有的平滑字形，
中文缺字时仍会回退到游戏中文字体。
紧凑态岛根据组件实际宽高自动调整，最小 `66×25`，左右各留 8px，上下各留 5px。
文字使用自然宽高并居中，更新文字、多行内容或控件尺寸后，岛会用已有弹簧动画跟随。
自定义组件根节点使用固定尺寸，或用 `100%cm` / `100%c` 包裹子控件；
不要让自适应根节点与其子控件相互依赖 `100%` 尺寸。
展开态按操作面板或编辑面板的实际尺寸调整，最小 `198×108`。
展开态操作按钮四周保留 12px；组件示例继承 `dynamic_island.widget_text` 复用排版。
这些数值是本项目对 Apple HIG「均匀边距、同心放置、文字易读」的适配，
不是 Apple 规定的像素值；参考 [Live Activities](https://developer.apple.com/design/human-interface-guidelines/live-activities)。
更复杂的控件仍可使用
`RegisterWidget()` 自定义回调；布局、背景、图标、动画和按钮都继续放在 JSON 中。

HUD 创建时会自动读取资源包中的
`modconfigs/island_widgets.json`，所以常规组件不需要改 Python：

```json
{
    "widgets": [
        {
            "key": "status",
            "title": "状态",
            "template": "widget_examples.status_compact",
            "editor_template": "widget_examples.status_editor",
            "fields": [
                {
                    "name": "text",
                    "compact": "label",
                    "editor": "value",
                    "default": "状态",
                    "max_length": 32
                }
            ]
        }
    ]
}
```

文件必须放在资源包 `modconfigs/` 目录。`template` 和
`editor_template` 仍然来自资源包 UI JSON，并登记到 `_ui_defs.json`。
加入新的对象到 `widgets` 后，它会自动出现在灵动岛的左右组件切换列表。

## 接口约定

### `AddIsland(screen, parent_path, name="island", width=66, height=25, anchor="center", offset=(0, 0), transparency=0.0, on_click=None)`

- 返回独立 `Island` 对象。初始尺寸、透明度直接生效，无入场尺寸动画。
- `parent_path` 为所属 screen 内的绝对父控件路径，`/` 表示根控件。
- `name` 为英文字母或下划线开头的字母、数字、下划线名称；不接受完整路径。
- `anchor` 同时设置父锚点和自身锚点，可用九个标准位置：
  `top_left`、`top_middle`、`top_right`、`left_middle`、`center`、
  `right_middle`、`bottom_left`、`bottom_middle`、`bottom_right`。
- `offset` 为相对锚点的像素偏移。父级裁剪或 stack/grid 排版约束仍由宿主控制。
- `on_click` 可选，传入 UI 类函数后，鼠标和触摸在灵动岛范围内弹起时都会触发。
- 不存在的父控件、同名冲突、非法参数抛出 `ValueError`；创建或初始设置失败抛出
  `RuntimeError`。不会接管已存在的控件。

### `SetSize(width, height, animated=True, response=None, damping=None, preset=None)`

- 宽高为有限数值，均不得小于 `25`，不接受布尔值或数字字符串。
- 不传 `preset` 保留旧行为：默认 `response=0.4`、`damping=0.84`，每个缩小轴强制临界阻尼。
- 可选 `preset="expand" / "collapse" / "resize" / "auto"`，使用下述分场景预设。
- 中途改目标从当前控件尺寸开始，继承解析计算的当前速度。
- 相同目标不重播；`animated=False` 即使目标相同也立即结束过渡并设定尺寸。
- `response >= 1/120`，`0 < damping <= 1`；可选参数供高级调试使用。
- 返回引擎操作成功与否的 `bool`；注册失败保留原轨迹，播放失败清除轨迹，允许重试。
- 每个实例独立动画命名空间；新旧动画交替注册，切换后注销旧定义，销毁时注销剩余定义。

#### 分场景动效

| preset | response | damping | 用途 |
| --- | --- | --- | --- |
| `expand` | 0.44 | 0.80 | 展开、来电、Face ID，轻微回弹 |
| `collapse` | 0.40 | 1.00 | 收回，从静止出发不回弹 |
| `resize` | 0.36 | 0.90 | 紧凑信息或内容状态切换，较克制的弹性 |
| `auto` | 自动选择以上三种 | | 通用宽高调节 |

`auto` 比较上一次请求的目标尺寸，而不是回弹中的瞬时尺寸：两轴不减且至少一轴增加
用 `expand`；两轴不增且至少一轴减少用 `collapse`；一增一减用 `resize`。
业务明确知道转场含义时应显式选择，例如“音乐 → 投送”使用 `resize`，而不是仅凭变小
视为收回。失败后没有有效目标时以当前显示尺寸判断。

指定预设后两轴都使用该预设阻尼，不再按缩小轴强制覆盖。显式 `response` 或 `damping`
分别覆盖预设对应数值；不传预设的老调用保留原先缩小轴处理，位置参数也不变。
所有预设仍从实际控件尺寸开始并继承速度；中途收回时可能先沿原方向运动再反向，
临界阻尼不意味着强行抹除已有速度。`Show/Hide` 仍只控制可见性，不新增出入场动画。

以上是本项目调校值，**不是 iOS 原生灵动岛常数**；`response` 不是严格动画结束时间，
也不是 SwiftUI 新 API 的 `duration`。借鉴来源与限制见 [island-motion.md](island-motion.md)。

### `SetTransparency(value)`

- `0.0` 不透明，`1.0` 完全透明；有限数值自动限制到此范围。
- 立即生效，不改变尺寸、速度或动画链；相同值不重复写入。
- 返回 `True`。非法数值抛出 `ValueError`。

### `SetClickCallback(callback)`

- 设置按钮弹起回调；`callback` 必须是当前 UI 类函数，`None` 关闭点击交互。
- 返回 `True`。回调参数沿用 `SetButtonTouchUpCallback` 的 `args` 字典。
- 点击区域跟随当前岛尺寸变化；不传回调时不接管点击输入。

### `Show()` / `Hide()`

只切换显示状态，不重置尺寸与透明度，也不暂停或重建尺寸动画，返回 `True`。

### `Destroy()` / `DestroyIslands(screen)`

- `Destroy()` 仅移除该实例创建且仍持有所有权标记的控件，注销动画，释放轨迹与宿主引用。
- `DestroyIslands(screen)` 销毁该宿主下的全部 API 实例；**必须放在宿主 `Destroy()` 中**。
  不删除其他控件，不改变宿主的生命周期函数。
- 均可重复调用，返回 `bool`。删除失败保留所有权，可再次调用重试。
- 不缓存 BaseUIControl、不使用周期计时器；宿主被垃圾回收时另有弱引用清理兜底，
  但不能用垃圾回收替代明确的生命周期接入。
- 控件被移除或替换后不会接管替代节点。已销毁对象调用其他操作抛出 `RuntimeError`。

## 多实例与现有示例

同一界面在不同父路径下可使用相同名称；同一父路径下需使用不同名称。
不同界面无需协调名称。调用者分别保存 `AddIsland()` 返回对象即可。

`DislandScript/client/IslandDebugUI.py` 是完整调用示例：
在 `/island_host` 下创建灵动岛，状态按钮调用 `SetSize()`，透明度滑块调用
`SetTransparency()`，界面销毁时调用 `DestroyIslands()`。

调试页配套操作：

| 控件 | 验证用途 |
| --- | --- |
| 宽 / 高滑块 | 暂存宽 25～300、高 25～160；拖动本身不更改岛尺寸 |
| 动画应用 / 立即应用 | 将暂存宽高传入 `SetSize()`，分别开启或关闭过渡 |
| 切换路径 | 依次在 `/island_host`、`/island_host/left`、`/island_host/right` 下重新创建主岛 |
| 显示/隐藏 | 调用 `Show()` / `Hide()`，保留状态 |
| 销毁 / 重建 | 用 `Destroy()` 删除主岛，再用当前宽高、透明度调用 `AddIsland()` |
| 双岛动画 | 创建副岛并为两岛设置不同尺寸；再次点击切换副岛目标 |
| 移除副岛 | 只移除副岛，不影响主岛 |

底部显示主岛完整控件路径。透明度滑块只控制主岛，副岛固定透明度 35%，用于观察隔离。
主岛销毁期间仍可调整宽高、透明度，再点击重建验证初始参数。副岛会随页面关闭一并清理。
状态按钮使用上面的语义预设，状态行显示“展开 / 收回 / 切换”；动画应用使用 `auto`，
副岛使用 `resize`，用于对照不同场景的弹性。

## 验证

```text
python -m unittest discover -s tests -v
```

测试覆盖弹簧数学特性、动画衔接、路径/参数检查、多实例隔离、透明度、直接设尺寸、
隐藏显示、销毁、宿主释放及引擎失败处理。Mock 测试不等于游戏画面验收。

游戏内可通过 `/island_debug` 打开现有调试面板，切换音乐、收回等状态并拖动透明度滑块。
### 自动化实机验收

在专用、无人同时操作的本地 mcpy 会话中运行，先等待世界进入 HUD，再安装测试输入适配：

```text
mcpy --local --non-interactive runtime install --session SESSION --json
python tests/live_island_check.py --session SESSION --output .runtime/island-check
```

输出目录每轮使用新路径，保存 `report.json`（含命令、输入操作结果、状态断言）和 9 张
后台窗口截图。脚本不启动或关闭游戏进程，但会重新打开本模组的调试界面；请勿用于
正在人工操作其他界面的会话。

界面按钮和滑块均经新快照 + `mcpy.input.run` 的引擎输入操作，不直接调用业务回调。
完成输入后另查实际控件尺寸、路径、业务状态和资源释放，不以 `completed` 代替效果断言。
根节点挂载、无效输入、精确透明度端点及定时采样反向动画另直接验证公开 API。
测试用 `mcpy.*` 只存在于临时运行探针，业务 API 不依赖它。

输入后端将滑轨最右边界视为裁剪坐标，因此交互测试使用 `0.01` / `0.99`；精确的
`0.0` / `1.0` 端点通过 API 断言和截图单独验证。当前只验证 Windows 网易引擎
`3.10.0.448891`、1703×806 客户区；不代表全部设备、UI 缩放或手机比例已经验收。

本次实测记录见 [island-validation.md](island-validation.md)。
