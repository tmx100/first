# 港通天下 · 海洋文明叙事展厅

一个可自由漫游、可交互、可管理的 Web 3D 文物展览馆（前身为「星骸馆」深空展厅，现为港口博物馆风格的海洋叙事展厅）：Vue 3 + Three.js + FastAPI + MySQL，支持 WebXR 网页 VR。

- **展厅**：Blender 程序化建模的环形砂岩浮雕展厅（`HALL_maritime_gallery.glb`，约 6.7 万面 / 11.7 MB）——入口主墙浅浮雕题额「港通天下 · 中国港口历史陈列」；五个篇章按参观习惯顺序环绕（入口右转沿 θ 递增依次为序厅 → 第一篇章唐宋明州 → 第二篇章元明远航 → 第三篇章清代海贸 → 终章现代港口）；每个篇章标题下方悬置一块半透明浮空的背景展示界面（RGBA 贴图 + 自发光，alpha 混合），内容为该篇章的历史背景与关键词；展陈含 10 座石质展台、黄铜立柱围栏、罗盘拼花地面、蓝金星穹顶与筒灯灯带；入口处为规整造型的导览屏（椭圆砂岩基座 + 黄铜压边 + 收颈立柱 + 倾斜金属框屏体）；导览屏旁（入口主墙右侧）设有墙面灯光开关，按下后关闭基础照明、只保留 6 盏掠射浮雕墙的展陈射灯与每件文物的重点射灯，再次按下恢复常规照明。墙面浮雕走「底色烘焙明暗 + 法线贴图」而非实体雕刻，常规照明由暖金博物馆灯光（半球光 + 主光 + 暖光池）照亮；在展文物 2 件：战国·羽人划船纹青铜缶（序厅 Z1-2 展台）、南宋·金叶子（第一篇章 Z2-2 展台，五片折叠金薄片错落叠放，约 8.5×11.2 cm）；WASD + 鼠标第一人称漫游；场景就绪后自动播放展厅引导语音；支持 WebXR（VR 头显或模拟器）。
- **文物交互**：射线拾取文物 → 弹出信息面板 + 播放讲解语音，文物本体颜色不变，仅轮廓周边透出微弱暖金边光（悬停 / 选中 / 手持三档，手持时略微增强并缓慢呼吸）；按 `F` 拾取、鼠标拖动移动、松开/`Esc` 放下；`B` 或面板按钮触发碎裂（预切碎片 GLB 或实时 Voronoi 破碎）；`R` 重置恢复原样。
- **账号体系**：普通用户仅可进展厅；管理员额外拥有「管理后台」入口（文物增删改查、上下架、GLB / 封面上传、语音管理、用户与角色管理、数据概览）。
- **资源策略**：GLB 模型、WebP 封面、MP3 语音作为静态资源存磁盘，数据库只保存路径与文字信息。

> 规划文档见 `docs/线上科幻文物展览馆-项目规划方案.md`；Git 克隆、拉取、提交与分支协作见 `docs/仓库操作指南.md`。
>
> 仓库分支：`main` 为本项目；旧 VRMax Unity 项目归档在 `archive/vrmax-unity`；`add-egypt-models` 为保留的古埃及模型素材分支。

---

## 1. 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3 `<script setup>` · Vite 6 · TypeScript · Pinia · Vue Router 4 · Element Plus（暗色）· Three.js 0.187 |
| 3D 能力 | `PointerLockControls` 漫游 · `RoomEnvironment` PMREM 环境光 · `three-mesh-bvh` 碰撞 · `@dgreenheck/three-pinata`（DestructibleMesh 碎裂） |
| 后端 | FastAPI · SQLAlchemy 2 · PyMySQL · PyJWT · bcrypt · mutagen · Pillow |
| 数据库 | MySQL 8（`utf8mb4`）；单元测试用临时 SQLite |
| 生产构建 | `vite build` 产出 `frontend/dist`，由 FastAPI 直接托管 SPA 与 `/static` 静态资源 |

## 2. 目录结构

```
.
├── backend/
│   ├── app/                    # FastAPI 应用
│   │   ├── main.py             # 入口：CORS、路由挂载、/static、SPA 托管
│   │   ├── config.py           # 配置（.env / 环境变量）
│   │   ├── database.py         # 引擎与会话
│   │   ├── models.py           # User / Audio / Artifact ORM
│   │   ├── schemas.py          # 请求体校验
│   │   ├── serializers.py      # 统一输出结构
│   │   ├── security.py         # bcrypt 哈希 + JWT
│   │   ├── seed.py             # 按 seed/manifest.json 幂等写入种子数据
│   │   ├── routers/            # auth / exhibition / admin_artifacts / admin_audios / admin_uploads / admin_users
│   │   └── services/           # files.py（上传校验落盘）、scene.py（展厅聚合）
│   ├── seed/manifest.json      # 种子清单（由 scripts/generate_assets.py 生成）
│   ├── static/                 # models/ · images/ · audio/（静态资源，按路径入库）
│   ├── tests/                  # pytest 30 个用例
│   ├── requirements.txt / requirements-dev.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── three/MuseumEngine.ts   # 3D 引擎（加载、漫游、拾取、碰撞、碎裂、重置、语音、WebXR）
│   │   ├── three/collisions.ts     # BVH 碰撞
│   │   ├── api/                    # Axios 实例 + 各模块 API
│   │   ├── stores/                 # Pinia：登录态、展厅状态
│   │   ├── views/                  # LoginView / ExhibitionView / admin/*
│   │   └── styles/base.css         # 深空博物馆主题变量与 Element Plus 适配
│   ├── e2e-smoke.mjs / e2e-hall.mjs / e2e-admin-crud.mjs  # 开发期端到端自检脚本
│   └── vite.config.ts              # /api、/static 代理到 127.0.0.1:8000
├── scripts/generate_assets.py      # 素材打包：GLB/封面/语音合成 → backend/static + manifest
├── tools/blender/                  # Blender 无头脚本建模（展厅 + 文物 + 预览渲染）
├── assets/
│   ├── exports/                    # Blender 导出的 GLB
│   ├── blender/                    # .blend 工程
│   ├── review/                     # Cycles 预览图（审核用）
│   └── tmp/                        # 统计 json、日志、e2e 截图
└── docs/                           # 规划方案、仓库操作指南
```

## 3. 本地运行

### 3.0 一键启动（推荐）

根目录提供了启动脚本，自动完成：检查 `.env` → 创建/校验后端虚拟环境与依赖 → 建库与种子数据 → 检查前端依赖 → 启动后端 8000 与前端 5173（或生产模式构建后仅用 8000 托管）→ 打开浏览器。**已在运行的端口会自动复用，不会重复启动**。

```text
Windows：双击 start.bat
      或命令行  python scripts\start.py
macOS/Linux：python3 scripts/start.py
```

可选参数：

```bash
python scripts/start.py --prod       # 生产模式：npm run build 后由后端 8000 单端口托管
python scripts/start.py --no-open    # 不自动打开浏览器
python scripts/start.py --reinstall  # 强制重装后端 pip / 前端 npm 依赖
```

按 `Ctrl+C` 可停止本次由脚本启动的服务（复用的已有服务不受影响）。首次运行若缺少 `backend/.venv` 或 `frontend/node_modules`，脚本会自动创建并安装依赖（约 2~5 分钟）。

> 以下 3.2~3.5 为手动分步方式，便于排查问题或单独调试。

### 3.1 环境要求

- Node.js ≥ 18（建议 20+）
- Python 3.11+（项目在 3.14 虚拟环境下验证）
- MySQL 8（`127.0.0.1:3306`，`utf8mb4`）
- 现代浏览器（Chrome / Edge）；WebXR 需要头显或模拟器扩展

### 3.2 初始化数据库

```sql
CREATE DATABASE IF NOT EXISTS scifi_museum CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 3.3 启动后端（FastAPI，8000）

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# 复制并按本机修改数据库账号
copy .env.example .env               # Linux/macOS: cp .env.example .env

# 可选：手动建表并写入种子数据（首次启动 AUTO_SEED=true 时也会自动执行）
python -m app.seed

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 健康检查：<http://127.0.0.1:8000/api/v1/health>
- 接口文档：<http://127.0.0.1:8000/docs>

**演示账号**（来自 `.env`，首次启动写入）：

| 角色 | 用户名 | 密码 | 能力 |
| --- | --- | --- | --- |
| 管理员 | `admin` | `admin123` | 全部功能 + 管理后台 |
| 普通用户 | `visitor` | `user123` | 仅展厅（访问 `/admin/*` 跳 403） |

> 登录页底部也展示了这两组演示账号。生产部署请务必修改 `.env` 中的密码与 `JWT_SECRET_KEY`。
>
> **旧库升级**：项目启动时会 `create_all` 建新表，但不会给已有表补列。若你之前已建过 `artifacts` 表，请执行一次：
> ```sql
> ALTER TABLE artifacts ADD COLUMN deleted_at DATETIME NULL;
> CREATE INDEX idx_artifacts_deleted_at ON artifacts (deleted_at);
> ```

### 3.4 启动前端（Vite，5173）

```bash
cd frontend
npm install
npm run dev
```

打开 <http://127.0.0.1:5173>。开发服务器将 `/api`、`/static` 代理到 `http://127.0.0.1:8000`。

### 3.5 生产构建（单端口 8000）

```bash
cd frontend
npm run build        # 产出 frontend/dist
```

之后重启（或保持运行）后端，直接访问 <http://127.0.0.1:8000>：FastAPI 会托管 `frontend/dist` 的静态文件与 SPA 路由，无需再开 Vite。

## 4. 展厅操作说明

| 操作 | 键位 / 入口 |
| --- | --- |
| 进入漫游 | 登录后进入 `/exhibition`，点击「开启语音并进入漫游」（会锁定鼠标并开始播放引导语音） |
| 移动 | `W A S D` / 方向键，`Shift` 加速；鼠标转动视角 |
| 选中文物 | 鼠标对准文物点击（射线拾取），弹出右侧信息面板并自动播放讲解语音 |
| 拾取 / 放下 | 对准可拾取文物按住 `F`（或点击面板「拾取」），拖动鼠标带着文物移动；松开 `F` 或按 `Esc` 放下 |
| 破坏 | 选中后按 `B` 或点击面板「破坏」：优先加载预切碎片 GLB，无碎片文件时用 Pinata 实时 Voronoi 破碎，并带粒子与音效反馈 |
| 重置 | 按 `R` 或点击面板「重置」：恢复完整模型与初始位置 |
| 墙面灯光开关 | 入口主墙右侧（导览屏旁）的「展厅灯光」开关：鼠标点击（或准星对准后左键）按下 → 关闭基础照明，只留掠射浮雕墙与文物的展陈射灯；按键与指示灯亮起暖金光，左上角状态显示“展陈射灯”；再次按下恢复常规照明。适合在展厅内停留观赏浮雕与文物时使用 |
| 语音 / 静音 | 面板与顶栏按钮可重播引导、暂停/继续讲解、全局静音（`M`） |
| WebXR | 顶栏 VR 按钮；浏览器不支持会给出提示。本地 `127.0.0.1` / `localhost` 属于安全上下文；局域网访问需 HTTPS 或 Chrome 的 insecure-origin 开关，真机需头显或 Immersive Web Emulator |

## 5. 管理后台（仅管理员可见）

- `/admin` 数据概览：文物总数 / 在展 / 语音 / 用户、最近更新、分类标签、快捷入口。
- `/admin/artifacts` 文物管理：关键字 / 分类 / 状态筛选与分页；封面缩略；讲解语音与模型资源列；上架开关即时生效；编辑、删除（二次确认）。
- `/admin/artifacts/new`、`/admin/artifacts/:id/edit` 文物编辑：基本信息、位置/旋转/缩放、碰撞盒、交互能力（可拾取 / 可破坏 / 点击距离）、排序与上架；主模型 GLB、碎片 GLB、封面图在线上传（带进度条与资源 ID 回显）。
- `/admin/audios` 语音资源：上传 MP3（自动读取时长）、类型（文物讲解 / 展厅引导）、启用开关、试听、编辑、删除保护（被引用或当前引导语音时返回 409）。
- `/admin/users` 用户管理：角色调整、启用/禁用（保护：至少保留一名启用管理员、不能禁用/降级自己）。

**删除语义**：文物删除为逻辑删除（`status=0` + `deleted_at`），并把编号归档为 `原编号~del{id}`、释放原编号；删除后展厅与后台默认列表立即不可见，静态文件保留在磁盘。上传接口会校验扩展名、文件魔数与大小（主模型 GLB ≤ 100MB、语音 MP3 ≤ 20MB、图片 ≤ 5MB），文件以 UUID 重命名，数据库仅存受白名单校验的 `/static/...` 路径。

## 6. 素材再生成（可选）

仓库已包含生成好的全部素材（`backend/static/`、`backend/seed/manifest.json`、`assets/`），直接运行即可。若要修改模型或文案重新生成：

### 6.1 Blender 无头建模

需要本机安装 Blender（脚本在 Blender 5.2.2 LTS 验证，路径示例 `F:/develop/Blender 5.2/blender.exe`）：

```bash
# ① 展厅浮雕 / 地面 / 穹顶 / 导览屏贴图（numpy + PIL，无需 Blender，约 2 分钟）
python tools/blender/make_hall_textures.py

# ② 新展厅建模 + 导出 GLB + Cycles 三张预览渲染（约 8 分钟；--quick 约 2 分钟，--no-render 只导出）
blender -b --python tools/blender/build_hall_maritime.py -- [--quick] [--no-render]

# ③ 战国·羽人划船纹青铜缶（贴图 → 模型 → 三视图）
python tools/blender/make_fou_textures.py
blender -b --python tools/blender/build_fou.py
python tools/compose_three_views.py

# ④ 南宋·金叶子（贴图 → 模型 → 三视图）
python tools/blender/make_leaf_textures.py
blender -b --python tools/blender/build_leaf.py
python tools/compose_leaf_views.py
```

- `make_hall_textures.py` → `assets/textures/hall/`：6 张墙面 `wall_*_basecolor.jpg`（2048×1024，砂岩底色并烘焙顶光明暗）+ `wall_*_normal.jpg`（1536×768）、`floor_wood_*`、`dome_stars.jpg`、`kiosk_screen.png`、墙面灯光开关铭牌 `switch_label.png`（768×384）、五篇章半透明背景面板 `panel_z1.png`~`panel_z5.png`（1536×512 RGBA）；布局记录在 `assets/tmp/hall_layout.json`（参观动线 `visit_route`、出生点、展台槽位与 three 坐标、五篇章文案与旁白、5 块浮空面板参数 `panels`、墙面灯光开关坐标 `light_switch`）。
- `build_hall_maritime.py` → `assets/exports/HALL_maritime_gallery.glb`、`assets/blender/hall_maritime.blend`、预览图 `assets/review/hall_maritime/`（Cycles：`00_overview.png`、`01_entrance_title.png`、`02_relief_detail.png`、`04_light_switch.png`；Web 实际运行验收：`03_web_entry.png`、`04_web_z1_panel.png`、`05_web_panel_close.png`、`06_web_selected.png`、`07_web_held.png`、`08_web_light_switch_closeup.png`、`09_web_light_switch_pressed.png`、`10_web_exhibit_z1.png`、`11_web_exhibit_artifact.png`、`12_web_exhibit_hall.png`、`13_web_exhibit_entrance.png`、`14_web_normal_z1.png`）。
- 旧深空展厅脚本 `tools/blender/build_hall.py`（`S1_hall.glb`）与旧文物脚本（`build_relic_core.py`、`build_relic_batch.py`）为历史资产，`scripts/generate_assets.py` 现在只打包 `HALL_maritime_gallery.glb`、`CN01_FEATHER_BOAT_FOU.glb` 与 `SS02_GOLD_LEAF.glb`（在展 2 件：CN01 序厅 Z1-2、SS02 第一篇章 Z2-2，摆位见该脚本 `ARTIFACTS`）。
- 青铜缶建模沿用「器身/器盖/盖钮/铺首衔环为实体几何，纹饰走底色 + 法线贴图」的方案（约 1.8 万面）。
- 金叶子（`leaf_spec.py` + `make_leaf_textures.py` + `build_leaf.py`）→ `assets/textures/leaf/`：`leaf_gold_basecolor.jpg`、`leaf_gold_normal.jpg`、`leaf_gold_metalrough.png`（2048×2048，横向五列分别对应五片）、`leaf_reverse_basecolor.jpg`（背面/折边）；`assets/exports/SS02_GOLD_LEAF.glb`（约 2.2 万三角面 / 3.9 MB，单网格两材质：正面金色图集 + 背面暗金）、`assets/blender/artifacts/SS02_GOLD_LEAF.blend`、`assets/tmp/leaf_stats.json`（各片包围盒实测）。五片薄壳（正面 + 背面 + 包边，厚 0.9 mm）按左后→右前错落叠放，顶角沿斜线折向背面并翘起；大起伏由顶点位移承担，四层软 Voronoi 褶皱、钤印戳记「陈二郎十分金」与左侧折边缝走贴图；三视图 `docs/南宋金叶子-三视图.png`（3500×1440，正视/侧视/俯视并排，尺寸标注 单片长 10.40 / 单片宽 2.52 / 片厚 0.09 / 叠放总宽 8.54 / 整体高 11.23 / 进深 2.70 cm），预览图 `assets/review/artifacts/SS02_GOLD_LEAF_whole.png`、`assets/review/leaf/leaf_detail.png` 与三视正交线稿 `line_front/side/top.png`，Web 实际运行验收图 `web_z2_normal.png`、`web_z2_exhibit.png`。

其余旧脚本：`blender -b --python tools/blender/build_relic_batch.py -- --only R03,R05` 等仍可单独运行，用于复现 `assets/review/` 中的历史预览图。

脚本会导出完整 GLB、预切碎片 GLB、`.blend`，并用 Cycles 渲染审核预览图到 `assets/review/`，统计写入 `assets/tmp/*_stats.json`。

### 6.2 打包静态资源、封面与语音

```bash
# 在仓库根目录，用后端虚拟环境的 Python
backend/.venv/Scripts/python.exe scripts/generate_assets.py               # 缺失的语音才合成
backend/.venv/Scripts/python.exe scripts/generate_assets.py --force-tts   # 强制重新合成全部语音
backend/.venv/Scripts/python.exe scripts/generate_assets.py --only guide,R02
```

脚本完成：复制 GLB → `backend/static/models/`；预览图裁切为 4:3（1280×960）WebP → `images/covers/`；用 `edge-tts`（晓晓 / 云希 / 晓伊）合成讲解 MP3 → `audio/`（网络失败重试后降级为本机 SAPI Huihui + ffmpeg）；最后重写 `backend/seed/manifest.json`。清单变化后执行 `python -m app.seed` 即可把新文物/语音增量写入空库；已有数据时 seed 幂等跳过。

### 6.3 交互式建模：BlenderMCP 直连（可选）

若本机开着 Blender 图形界面，并在插件 `blender_mcp.py`（MCP for Blender，v2.4 / 协议 19）里启用了 9876 端口的服务，可用 `tools/blender/mcp_client.py` 直接操作当前会话，无需 Unity 桥接（WorkBuddy 里的 `unityMCP.blender_bridge` 依赖 Unity Editor 在线）：

```bash
python tools/blender/mcp_client.py ping                       # 存活探测
python tools/blender/mcp_client.py scene                      # 场景概览
python tools/blender/mcp_client.py items --query relic        # 列出对象/材质/集合
python tools/blender/mcp_client.py info Cube                  # 单对象详情
python tools/blender/mcp_client.py run -c "import bpy; print(bpy.app.version_string)"
python tools/blender/mcp_client.py run --file <脚本.py>       # 在 Blender 主线程执行
python tools/blender/mcp_client.py shot assets/tmp/shot.png   # 离屏渲染 3D 视口
python tools/blender/mcp_client.py export assets/tmp/out.glb --objects Cube
```

退出码：`0` 成功、`1` Blender 侧脚本报错、`2` 无法连接/超时；`--host/--port/--timeout/--json` 为全局参数。插件侧默认只提供 `execute_code`、`export_scene`、`get_viewport_screenshot` 等基础能力，不含付费生成器。

## 7. 测试与自检

### 7.1 后端单元测试（30 个用例）

```bash
cd backend
.venv/Scripts/python.exe -m pytest tests -q
```

覆盖：种子数据与展厅契约、登录/注册/改密/禁用即失效、文物 CRUD 与逻辑删除（含删除后列表/统计排除、编号释放重建）、上传校验与落盘、语音引用/删除保护、用户与角色保护、场景版本号等。测试使用临时 SQLite 与临时静态目录，不会污染开发库。

### 7.2 前端类型检查与构建

```bash
cd frontend
npm run type-check   # vue-tsc --noEmit
npm run build
```

### 7.3 端到端自检脚本（开发期，可选）

脚本依赖 `playwright-core` 与本机 Chrome（默认 `C:/Program Files/Google/Chrome/Application/chrome.exe`），并需要后端 8000、前端 5173 已启动：

```bash
cd frontend
npm install --no-save playwright-core
node e2e-smoke.mjs         # 登录 → 后台 6 个页面截图 → 展厅加载并进入漫游
node e2e-hall.mjs          # 展厅：移动、点击选中、F 拾取拖动、放下、B 破坏、R 重置
node e2e-admin-crud.mjs    # 新增文物+三文件上传 → 搜索 → 删除后列表消失；访客访问后台 → 403
```

可用环境变量覆盖：`SMOKE_BASE`、`SMOKE_ADMIN_USER`、`SMOKE_ADMIN_PASS`、`SMOKE_USER_USER`、`SMOKE_USER_PASS`。截图输出到 `assets/tmp/e2e/`。这些脚本仅用于开发回归，未列入 `package.json`。

## 8. 主要接口速览（前缀 `/api/v1`）

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/auth/login` / `/auth/register` | 公开 | 登录（返回 JWT 与角色）/ 注册普通用户（受 `ALLOW_REGISTER` 控制） |
| GET | `/auth/me` · PUT `/auth/password` | 登录 | 当前用户 / 修改密码 |
| GET | `/exhibition/scene` | 登录 | 展厅聚合：`hall`、`hall_guide`、启用文物列表与 `scene_version` |
| GET | `/exhibition/artifacts/{id}` | 登录 | 单件在展文物（下架/已删除 404） |
| GET/POST | `/admin/artifacts` | 管理员 | 分页筛选（排除已删除）/ 新建 |
| GET/PUT/DELETE | `/admin/artifacts/{id}` | 管理员 | 详情 / 更新 / 逻辑删除；PATCH `/{id}/status` 上下架 |
| GET/POST/PUT/DELETE | `/admin/audios` | 管理员 | 语音列表与管理（删除受引用与引导语音保护） |
| POST | `/admin/uploads/model` · `/image` | 管理员 | 上传 GLB（返回资源路径）/ 图片（自动转 WebP） |
| GET/PATCH | `/admin/users` | 管理员 | 用户列表 / 角色与状态调整；GET `/admin/stats` 概览 |

统一响应：`{ "code": 0, "message": "...", "data": ... }`；前端 Axios 拦截器自动解包，401 清理本地登录态并跳转 `/login?expired=1&redirect=...`。

## 9. 已知说明

- 三个 e2e 脚本面向本机 Chrome 无头调试（SwiftShader 渲染 WebGL），CI 中如需运行请自行调整浏览器路径与启动参数。
- WebXR 需要真实头显或浏览器模拟器扩展；无设备时顶栏按钮会提示当前环境不支持。
- 语音合成依赖网络（edge-tts 访问微软服务），失败会自动重试并降级本机 SAPI，音色会与在线神经语音略有差异。
- 生产环境请关闭或修改 `AUTO_SEED`/`ALLOW_REGISTER`、替换 `JWT_SECRET_KEY` 与演示账号密码，并在 HTTPS 下部署以启用 WebXR。

## 10. 性能与卡顿排查

3D 展厅自带两级自适应画质，无需手动配置：

- **像素预算**：按窗口 CSS 尺寸与设备 DPR 计算像素比上限（常规设备约 360 万像素，避免 4K / 高缩放屏填充率过高）；
- **动态分辨率**：进入漫游后每秒统计平均 FPS，低于 45 时逐级降低渲染分辨率（最低约 50%~65%），高于 58 时缓慢回升；
- **软件渲染降档**：启动时探测 WebGL 实际 GPU，若发现 SwiftShader / llvmpipe 等软件渲染器（浏览器关闭了「使用硬件加速」），自动关闭抗锯齿与实时阴影、降低像素预算，并在展厅左上角提示开启硬件加速。

若在自己的浏览器里仍觉得卡顿，可按以下顺序排查（同一台电脑上不同浏览器/窗口大小差异很大）：

1. 打开浏览器 `chrome://gpu`（Edge 同址，Firefox 为 `about:support`），确认 **WebGL / WebGL2 为 Hardware accelerated**；若显示 Software only，在浏览器设置→系统里开启「使用硬件加速（如可用）」并重启浏览器。
2. 关闭其他占用显卡的标签页（视频、地图、在线文档）、浏览器扩展，或笔记本的节能/省电模式（部分设备会限制 GPU 与帧率）。
3. 展厅窗口不要无必要地全屏放大到 4K；窗口越小，像素填充越少，越流畅。使用生产构建（`start.bat` 或 `python scripts/start.py --prod`）比开发模式少一层 Vite 热更新开销。
4. 确认没有停留在远程桌面 / 虚拟机 / 后台最小化状态（浏览器会节流后台页面的渲染帧）。
5. 关闭页面中残留的「性能提示」后，可通过控制台查看实际渲染信息：开发模式下 `window.__museumEngine.gpu`、`renderScale`、`renderer.info.render`。
