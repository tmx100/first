# 仙逆 VR · 垂直切片（灰盒）

## 目标
PICO Neo 3 单机 VR，10–15 分钟可玩垂直切片。三个场景，一条主线：恒岳派山门 → 剑冢 → 修魔海前哨（后续替换为血星）。

## 场景

| 场景文件 | 场景 ID | 主题 | 内容 |
|---|---|---|---|
| `Assets/Scenes/XianNi/01_MountainGate.scene` | `01_MountainGate` | 恒岳派山门 | 教学、出生点、传送阵 |
| `Assets/Scenes/XianNi/02_SwordTomb.scene` | `02_SwordTomb` | 剑冢 | 剑台、御剑、飞行光环、双向传送阵 |
| `Assets/Scenes/XianNi/03_DevilSea.scene` | `03_DevilSea` | 修魔海前哨 | 血海、黑礁、返回传送阵；后续换血星 |

传送拓扑（已核对，出生点 ID 全部对应）：

```
01_MountainGate  --FromMountainGate-->  02_SwordTomb
02_SwordTomb     --FromSwordTomb----->  03_DevilSea
03_DevilSea      --FromDevilSea------>  02_SwordTomb
02_SwordTomb     --FromSwordTomb----->  01_MountainGate
```

## 一键生成灰盒
Tuanjie 菜单：`仙逆 → 构建垂直切片灰盒`

生成内容：
- 三个场景，自动加入 Build Settings（山门为第 0 个场景）
- XR Origin（XRI Starter Assets 预制体）+ `XianNiPlayerRig` + `SwordFlightController`
- 出生点、传送阵、剑台、飞行光环
- 灰盒材质、方向光、雾效

该菜单**不弹任何模态框**，可直接被外部工具（MCP）驱动重复执行，幂等。

## 操作（灰盒）

| 操作 | PICO 手柄 | 编辑器 |
|---|---|---|
| 移动 | 左摇杆 | WASD |
| 转向 | 右摇杆左右 | Q / E |
| 升降 | 右摇杆上下 | 暂无 |
| 交互 / 下剑 | 右手 A | R |
| 上剑 | 左手 X | F |
| 加速 | 右手扳机 | 左 Shift |

## PICO 构建配置

菜单：`仙逆 → PICO 构建配置`

| 菜单项 | 作用 |
|---|---|
| 体检报告 | 打印平台、包名、SDK 版本、架构、脚本后端、图形 API、XR 加载器、Build Settings 场景 |
| 应用最小推荐改动 | 包名 `com.xianni.vrmax` + 架构 ARM64 + Android XR 加载器切到 `PXR_Loader` |
| 切换 Android 到 PICO Loader | 只切加载器 |
| 切换 Android 回 OpenXR Loader | 回滚 |

当前工程状态（已应用）：

| 项 | 值 |
|---|---|
| 包名 | `com.xianni.vrmax` |
| 架构 | ARM64（仅） |
| 脚本后端 | IL2CPP |
| Min SDK | 32 |
| 图形 API | Vulkan |
| 色彩空间 | Linear |
| Android XR 加载器 | `Unity.XR.PXR.PXR_Loader` |

> 注意：工程里没有配置任何 PICO 的 OpenXR Feature，之前的 OpenXR Loader 在 Neo 3 上跑不起来，
> 所以必须走 PICO 原生 SDK 路径。切回 OpenXR 前请先在 Project Settings → XR Plug-in Management → OpenXR
> 里把 PICO 的 Feature Group 勾上。

## 美术强化（程序化，零外部资产）

菜单 `仙逆 → 构建垂直切片灰盒` 现在会连美术一起重建。生成物落在 `Assets/_XianNi/Art/`：

| 子目录 | 内容 |
|---|---|
| `Textures/` | 程序化波纹法线图、石材凹凸法线图、粒子柔光点 |
| `Materials/` | 国风材质集（木/瓦/纸/布/玉/岩/苔/钢/铜/阵纹/石板） |
| `Sky/` | 每个主题一张 `Skybox/Procedural` 材质 |
| `PostFx/` | 每个主题一个 Volume Profile（ACES + Bloom + Vignette + 调色） |

分层做法：

1. 天空盒（程序化渐变，反推 tint，太阳盘）
2. 主光（软阴影，按主题给色/强度/朝向）
3. 三色环境光（天顶/地平线/地面），压暗地面反弹色避免整场发灰
4. 相机后处理（ACES 色调映射、Bloom 关高质量滤波、VR 克制暗角）
5. 材质（URP Lit + 法线贴图 + 自发光，`_EmissionColor` 控制在不过曝区间）
6. 构件：飞檐（坡面 + 瓦垄 + 檐口 + 起翘 + 斗拱）、石灯笼（带点光与呼吸）、
   幡旗、石栏、匾额（含玉嵌条）
7. 铺装：石板路（薄片压进地面，双材质微差）、岩石体块堆叠、地面苔痕斑块
8. 植被：竹竿 + 顶部叶簇、草丛
9. 远景：一圈低多边形山峦收住地平线
10. 雾粒子：贴地雾团，生命周期淡入淡出

剑冢/修魔海额外：石灯笼冷/暖光区分、剑台灵石与阵纹光圈、浮空岛带倒锥根。

## 关键脚本

| 脚本 | 作用 |
|---|---|
| `XianNiGameManager` | 常驻、异步切场景、按出生点落位 |
| `XianNiPlayerRig` | 缓存头显/手柄/CharacterController，转换输入 |
| `SwordFlightController` | 御剑：上剑、飞行、转向、升降、下剑 |
| `XianNiXRInput` | 静态输入层，含编辑器键盘回退 |
| `XianNiEditorDrive` | 编辑器键盘驾驶（地面移动/转向/眼高），仅编辑器 |
| `XianNiDebugHud` | 编辑器调试面板，仅编辑器 |
| `XianNiSmokeTest` | 全链路冒烟测试，仅编辑器 |
| `XianNiPortal` | 传送阵：靠近按 A 激活，走入阵心切场景 |
| `XianNiSceneBootstrap` | 场景主题：雾、环境光、相机背景色 |
| `XianNiSpawnPoint` | 出生点标记，`spawnId` 与传送阵目标对应 |
| `XianNiGreyboxBuilder` | 编辑器一键生成灰盒 |
| `XianNiPicoSetup` | PICO 构建配置体检与修复 |
| `XianNiArtKit` | 程序化贴图/材质/天空盒/后处理 |
| `XianNiProps` | 飞檐/石灯笼/石栏/幡旗/石板路/岩石/远景山丘/雾粒子 |
| `XianNiSeaAnimator` | 血海滚动法线 + 起伏 |
| `XianNiLightFlicker` | 灯光呼吸 |

## 编辑器验证（不接头显）

可以在 PC 上不接头显跑通全链路，用来把「逻辑 bug」和「串流问题」分开归因。

### 键盘驾驶

编辑器下 `XianNiPlayerRig` 自动挂载 `XianNiEditorDrive` 与 `XianNiDebugHud`（两者整体包在 `#if UNITY_EDITOR` 内，不进 Player 构建）。

| 按键 | 作用 |
|---|---|
| W A S D | 移动 / 御剑推进 |
| Q E | 转向 |
| 空格 / Ctrl（或 C） | 升 / 降（御剑） |
| F | 上剑 |
| R | 交互（激活传送阵）/ 下剑 |
| 左 Shift | 加速 |

菜单 `仙逆 → 调试 → 键盘驾驶` 全局切换。**接串流头显前必须先关掉**，否则会和 XRI 的位移打架。

### 为什么用开关而不是自动探测

PICO Live Preview 插件会注册一个名为 `PICO Live Preview HMD` 的伪设备：`isTracked` 恒为 `true`，`devicePosition` 钉在 `(0,0,0)`，`XRSettings.loadedDeviceName` 显示 `PICO LP Display`。而 `XRSettings.isDeviceActive` 只说明 Loader 挂上了——即使系统里根本没有 OpenXR runtime。

两个判据都区分不了「伪 HMD」和「真串流头显」，所以不做自动探测，改成显式声明。

### 相机眼高

无头显时 `TrackedPoseDriver` 不提供头部位置，`Main Camera` 停在原点，眼睛贴地。`XianNiEditorDrive` 把 `Camera Offset.localPosition.y` 抬到 1.65。只改 Camera Offset、不动 Main Camera，避免和追踪驱动抢同一个 transform。

### 链路冒烟测试

菜单 `仙逆 → 调试 → 运行链路冒烟测试`：切回山门 → 进入播放 → 用 `XianNiPlayerRig` 的输入注入口驱动全链路，结果以 `[SMOKE]` 前缀输出到 Console。

用代码注入而不是模拟按键，是因为 Input System 走 raw input，通过窗口消息投递的按键不会被识别，无法自动化。

最近一次结果（16 项全通过）：

```
地面移动 5.13m / 转向 72.3° / 激活传送阵 / 切入 02_SwordTomb 0.2s
出生点落位 / 上剑 / 禁用 controller / 飞行 7.08m / 速度 9.0m/s
爬升 10.58m / 飞行转向 36.3° / 落地 / 恢复 controller / 贴地
切入 03_DevilSea 0.2s
=== 通过 16 / 失败 0 ===
```

## 已验证

- 三个场景生成成功，`Assembly-CSharp` 编译无错误无警告
- 场景层级：`MountainGate_Greybox`（46 子物体）/ `XR Origin (XR Rig)`（含两个自定义组件）/ `SceneBootstrap`
- Inspector 引用全部落地：`player`、`head`、`leftHand`、`rightHand`、`controller`、`locomotionRoot`、`swordVisual`、`swordMount`（剑冢）
- `SwordFlightController.groundMask` = `Physics.DefaultRaycastLayers`（此前为 0，会导致离地与落地射线全部打空）
- Play 模式 Game 视图渲染正常：地面、台阶、牌坊匾额、竹子、岩石、发光传送阵可见
- 三场景已重建为"低多边形国风"版本：场景体积 198KB → 2.5MB（构件数量级提升）
- Play 截图确认：山门（日景暖光/石板路/石灯笼/幡旗/竹林/飞檐/远景山）/ 剑冢（夜景冷光/阵纹环/石灯笼/雾）
- 出包已验证可行但耗时长（URP Lit 的 ForwardLit 单 pass 有 7168 个变体，约 50 分钟），暂缓
- 链路冒烟测试 16/16 通过：地面移动、转向、传送激活、三段场景切换、出生点落位、上剑、飞行位移、爬升、飞行转向、落地贴地全部正常
- 编辑器相机眼高已修正（此前无头显时相机停在原点、眼睛贴地）

## 后续替换为“血星”
1. 复制 `03_DevilSea.scene` 为 `03_BloodStar.scene`，或直接替换场景内环境资产。
2. 把 `SceneBootstrap.theme` 改为 `BloodStar`。
3. 更新 `XianNiScenes` 常量与传送阵 `targetSceneName`。
4. 替换天空盒、雾色、地面/血海材质、灯光与 VFX；传送阵与飞行逻辑不动。

## 剩余美术短板（截图可见）
- 竹子只有细杆 + 顶部稀疏扁平叶，远看像棒棒糖
- 远景山体是生硬灰板，与天空割裂
- 地面斑块对比太淡，草地上那层苔痕几乎看不出
- 草地是亮绿三角片，突兀

## 下一步
- 接 PICO 串流：需要 PC 侧 PICO Live Preview 客户端或 SteamVR（工程里已装 PICO Live Preview 插件，会注册伪 HMD）
- 灵石插槽 + 画符激活传送阵（替换当前按 A 占位）
- 御剑舒适度：速度暗角、固定地平线、瞬移下剑
- 剑冢飞行光环计分与完成反馈
- 妖兽 AI 与飞剑战斗
- PICO 真机 72fps 性能验证
