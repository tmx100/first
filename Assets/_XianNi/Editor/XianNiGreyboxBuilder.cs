using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;
using XianNi;

namespace XianNi.EditorTools
{
    /// <summary>
    /// 一键生成三个场景：恒岳派山门、剑冢、修魔海前哨（后续可换血星主题）。
    /// 菜单位置：仙逆 / 构建垂直切片灰盒
    /// </summary>
    public static class XianNiGreyboxBuilder
    {
        private const string SceneFolder = "Assets/Scenes/XianNi";
        private const string MaterialFolder = "Assets/_XianNi/Art/Materials";
        private const string XrRigPath =
            "Assets/Samples/XR Interaction Toolkit/3.1.2/Starter Assets/Prefabs/XR Origin (XR Rig).prefab";

        private static XianNiArtKit.ArtMats Art;

        private class Materials
        {
            public Material Ground;
            public Material Stone;
            public Material DarkStone;
            public Material Sword;
            public Material Portal;
            public Material Bamboo;
            public Material Sea;
            public Material Gold;
            public Material Spawn;
            public Material Blood;
        }

        [MenuItem("仙逆/构建垂直切片灰盒")]
        public static void BuildAll()
        {
            // 不弹任何模态框：编辑器被对话框阻塞时，外部工具（MCP 桥接）会直接卡死。
            if (EditorSceneManager.GetActiveScene().isDirty)
            {
                EditorSceneManager.SaveOpenScenes();
            }

            EnsureFolder(SceneFolder);
            EnsureFolder(MaterialFolder);

            Materials materials = CreateMaterials();
            Art = XianNiArtKit.EnsureMaterials();
            Random.InitState(20261117);

            BuildMountainGate(materials);
            BuildSwordTomb(materials);
            BuildDevilSea(materials);

            AddScenesToBuildSettings();
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();

            EditorSceneManager.OpenScene($"{SceneFolder}/{XianNiScenes.MountainGate}.scene");
            Debug.Log("[XianNi] 垂直切片灰盒已生成完毕：01_MountainGate / 02_SwordTomb / 03_DevilSea。按 Play 即可从山门开始。");
        }

        private static void BuildMountainGate(Materials mats)
        {
            Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            GameObject root = new GameObject("MountainGate");

            // 地面与石板路：石板本身有接缝和高低差，比一整块平面耐看
            CreateCube("Ground", new Vector3(0f, -0.5f, 0f), new Vector3(150f, 1f, 170f), mats.Ground, root.transform);
            XianNiProps.StonePath(root.transform, -16f, 33f, 3.7f, Art, Art.Paving, Art.PavingDark);

            // ── 神道尽头：踏跺 → 月台 → 牌坊 ─────────────────────────
            // 这里原来只有八级踏面直接悬在 2 米高处，牌坊却还留在地面高度：
            // 玩家走上台阶，穿过牌坊的瞬间就整段掉回地面。所以台阶必须落在
            // 真正的台基上，牌坊也搬到台基顶面，后沿再补一段下行梯接回神道。
            const float StepRise = 0.25f;
            const int StepCount = 8;
            const float StairRun = 1.35f;
            const int RearStepCount = 8;
            const float RearRun = 0.95f;

            float terraceTop = StepRise * StepCount;                    // 2.0
            float stairFirstZ = 2f;
            float stairLastZ = stairFirstZ + (StepCount - 1) * StairRun; // 11.45
            float terraceFrontZ = stairLastZ + 0.75f;                    // 12.2
            const float TerraceDepth = 5.4f;
            float terraceBackZ = terraceFrontZ + TerraceDepth;           // 17.6
            float terraceCenterZ = terraceFrontZ + TerraceDepth * 0.5f;
            float stairFootZ = stairFirstZ - 0.75f;                      // 1.25

            for (int i = 0; i < StepCount; i++)
            {
                CreateCube(
                    $"Step_{i:00}",
                    new Vector3(0f, i * StepRise, stairFirstZ + i * StairRun),
                    new Vector3(7.2f, StepRise * 2f, 1.5f),
                    mats.Stone,
                    root.transform);
            }

            // 垂带：台阶两侧的斜坡石墙。它同时解决两件事——挡住踏步下面的空腔，
            // 以及让玩家不会从 2 米高的台阶侧面走下去（露出的高度要大于 stepOffset，
            // 否则角色会直接踩上去再掉下来）。
            float stairSpanZ = terraceFrontZ - stairFootZ;
            float wainscotLength = Mathf.Sqrt(stairSpanZ * stairSpanZ + terraceTop * terraceTop);
            float wainscotPitch = Mathf.Atan2(terraceTop, stairSpanZ) * Mathf.Rad2Deg;
            for (int side = -1; side <= 1; side += 2)
            {
                GameObject wainscot = CreateCube(
                    side < 0 ? "Wainscot_L" : "Wainscot_R",
                    new Vector3(side * 3.85f, terraceTop * 0.5f + 0.1f, (stairFootZ + terraceFrontZ) * 0.5f),
                    new Vector3(0.5f, 1.15f, wainscotLength),
                    mats.Stone,
                    root.transform);
                wainscot.transform.localRotation = Quaternion.Euler(-wainscotPitch, 0f, 0f);
            }

            // 月台：牌坊的台基，顶面与第八级踏面齐平。
            // 台体用砖石；顶面复用石板路的生成方式——单纯给一块平面换材质是看不出铺装的，
            // 必须是一块块石板拼出来才有接缝和高低差。
            CreateCube(
                "Terrace",
                new Vector3(0f, terraceTop * 0.5f, terraceCenterZ),
                new Vector3(13f, terraceTop, TerraceDepth),
                Art.Bricks,
                root.transform);
            XianNiProps.StonePath(
                root.transform,
                terraceFrontZ + 0.1f,
                terraceBackZ - 0.1f,
                12.4f,
                Art,
                Art.Paving,
                Art.PavingDark,
                terraceTop - 0.04f);

            // 后沿下行梯：八级落回地面，接上通往传送阵的神道
            for (int i = 0; i < RearStepCount; i++)
            {
                CreateCube(
                    $"RearStep_{i:00}",
                    new Vector3(0f, terraceTop - (i + 2) * StepRise, terraceBackZ + 0.75f + i * RearRun),
                    new Vector3(7.2f, StepRise * 2f, 1.5f),
                    mats.Stone,
                    root.transform);
            }

            // 月台望柱栏杆：两侧长边 + 台阶两侧的短边，把台面围起来
            XianNiProps.Railing(root.transform, new Vector3(-6.35f, terraceTop, terraceFrontZ), new Vector3(-6.35f, terraceTop, terraceBackZ - 0.9f), Art);
            XianNiProps.Railing(root.transform, new Vector3(6.35f, terraceTop, terraceFrontZ), new Vector3(6.35f, terraceTop, terraceBackZ - 0.9f), Art);
            XianNiProps.Railing(root.transform, new Vector3(3.75f, terraceTop, terraceFrontZ + 0.12f), new Vector3(6.35f, terraceTop, terraceFrontZ + 0.12f), Art, 2.6f);
            XianNiProps.Railing(root.transform, new Vector3(-3.75f, terraceTop, terraceFrontZ + 0.12f), new Vector3(-6.35f, terraceTop, terraceFrontZ + 0.12f), Art, 2.6f);
            XianNiProps.Railing(root.transform, new Vector3(3.75f, terraceTop, terraceBackZ - 0.12f), new Vector3(6.35f, terraceTop, terraceBackZ - 0.12f), Art, 2.6f);
            XianNiProps.Railing(root.transform, new Vector3(-3.75f, terraceTop, terraceBackZ - 0.12f), new Vector3(-6.35f, terraceTop, terraceBackZ - 0.12f), Art, 2.6f);

            // 牌坊主体：整座落在月台顶面，所以每个高度都加 terraceTop
            float gy = terraceTop;
            CreateCube("Gate_Pillar_L", new Vector3(-3.9f, gy + 3.5f, 14f), new Vector3(1.1f, 7f, 1.1f), mats.Stone, root.transform);
            CreateCube("Gate_Pillar_R", new Vector3(3.9f, gy + 3.5f, 14f), new Vector3(1.1f, 7f, 1.1f), mats.Stone, root.transform);
            CreateCube("Gate_Base_L", new Vector3(-3.9f, gy + 0.25f, 14f), new Vector3(1.75f, 0.5f, 1.75f), Art.Rock, root.transform);
            CreateCube("Gate_Base_R", new Vector3(3.9f, gy + 0.25f, 14f), new Vector3(1.75f, 0.5f, 1.75f), Art.Rock, root.transform);
            CreateCube("Gate_Lintel", new Vector3(0f, gy + 6.95f, 14f), new Vector3(9.6f, 0.85f, 1.35f), Art.Wood, root.transform);

            // 匾额 + 金框
            CreateCube("Gate_Sign", new Vector3(0f, gy + 6.05f, 13.86f), new Vector3(3.1f, 0.95f, 0.24f), Art.WoodDark, root.transform);
            CreateCube("Sign_Top", new Vector3(0f, gy + 6.57f, 13.82f), new Vector3(3.3f, 0.08f, 0.20f), Art.ClothGold, root.transform);
            CreateCube("Sign_Bottom", new Vector3(0f, gy + 5.53f, 13.82f), new Vector3(3.3f, 0.08f, 0.20f), Art.ClothGold, root.transform);
            CreateCube("Sign_Left", new Vector3(-1.60f, gy + 6.05f, 13.82f), new Vector3(0.08f, 1.08f, 0.20f), Art.ClothGold, root.transform);
            CreateCube("Sign_Right", new Vector3(1.60f, gy + 6.05f, 13.82f), new Vector3(0.08f, 1.08f, 0.20f), Art.ClothGold, root.transform);
            CreateCube("Sign_Inlay", new Vector3(0f, gy + 6.05f, 13.74f), new Vector3(2.55f, 0.62f, 0.06f), Art.Jade, root.transform);

            // 两层飞檐 + 正脊
            CreateCube("Gate_Attic", new Vector3(0f, gy + 8.25f, 14f), new Vector3(6.4f, 1.0f, 1.7f), Art.WoodDark, root.transform);
            XianNiProps.Eave(root.transform, "Eave_Lower", new Vector3(0f, gy + 7.55f, 14f), 10.8f, 2.9f, Art);
            XianNiProps.Eave(root.transform, "Eave_Upper", new Vector3(0f, gy + 9.05f, 14f), 7.0f, 2.1f, Art);
            CreateCube("Ridge", new Vector3(0f, gy + 9.32f, 14f), new Vector3(0.36f, 0.36f, 2.1f), Art.ClothGold, root.transform);

            // 幡旗
            XianNiProps.Banner(root.transform, new Vector3(-5.9f, 0f, 11.2f), Art, true);
            XianNiProps.Banner(root.transform, new Vector3(5.9f, 0f, 11.2f), Art, false);

            // 石灯笼：近处两盏带实光，远处只留自发光，省点光源。
            // 台阶两侧那两盏原来放在 x=±3.4，正好插进 7.2 米宽的踏步里面，
            // 挪到垂带外侧（垂带外沿 4.1）才站得住。
            Color lantern = XianNiThemeColors.LanternColor(XianNiTheme.MountainGate);
            XianNiProps.StoneLantern(root.transform, new Vector3(-5.0f, 0f, 6.2f), Art, lantern, true, 1.25f);
            XianNiProps.StoneLantern(root.transform, new Vector3(5.0f, 0f, 6.2f), Art, lantern, true, 1.25f);
            // 出生点两侧的石灯：原来在 x=±3.9，右侧那盏正好挡在剑台前面，
            // 从出生点看过去剑只剩半截。推到神道外侧。
            XianNiProps.StoneLantern(root.transform, new Vector3(-7.0f, 0f, -7.5f), Art, lantern, false, 1.1f);
            XianNiProps.StoneLantern(root.transform, new Vector3(7.0f, 0f, -7.5f), Art, lantern, false, 1.1f);

            // 竹林：带节竹竿 + 下垂叶簇。
            // 沿神道两侧成篱，既做遮挡也做边界：玩家一旦偏出中轴太远，
            // 主体建筑（都在 x=0 一线）就会滑出视野，画面只剩空地。
            for (int i = 0; i < 64; i++)
            {
                float side = i % 2 == 0 ? -1f : 1f;
                float x = side * Random.Range(9.2f, 13.0f);
                float z = Random.Range(-18f, 34f);
                Vector3 basePosition = new Vector3(x, 0f, z);
                float height = Random.Range(5.4f, 7.8f);

                XianNiProps.BambooStalk(root.transform, basePosition, height, mats.Bamboo, i);

                XianNiProps.BambooLeaves(root.transform, basePosition, height * 0.5f, mats.Bamboo, 7);
            }

            // 神道外侧零星散竹，把整齐的两道篱打散
            for (int i = 0; i < 18; i++)
            {
                float side = Random.value < 0.5f ? -1f : 1f;
                Vector3 basePosition = new Vector3(
                    side * Random.Range(15f, 24f),
                    0f,
                    Random.Range(-18f, 34f));
                float height = Random.Range(4.6f, 7.2f);
                XianNiProps.BambooStalk(root.transform, basePosition, height, mats.Bamboo, 100 + i);
                XianNiProps.BambooLeaves(root.transform, basePosition, height * 0.5f, mats.Bamboo, 5);
            }

            BuildPlayAreaFence(root.transform);

            // 岩石 + 苔痕：必须避开中轴道路，否则会正好长在出生点正前方挡路
            for (int i = 0; i < 12; i++)
            {
                float side = Random.value < 0.5f ? -1f : 1f;
                float x = side * Random.Range(6.5f, 25f);
                float z = Random.Range(-18f, 30f);
                Vector3 position = new Vector3(x, Random.Range(0.2f, 0.9f), z);

                XianNiProps.RockCluster(root.transform, position, Random.Range(1.1f, 2.6f), Art.Rock, 3);

                if (Random.value < 0.7f)
                {
                    XianNiProps.GrassTuft(root.transform, new Vector3(x, 0f, z + 0.7f), Art.Leaf, 4);
                }
            }

            // 地面斑块：苔痕与土色，破开一整块平地
            for (int i = 0; i < 46; i++)
            {
                float x = Random.Range(-28f, 28f);
                float z = Random.Range(-18f, 32f);
                if (Mathf.Abs(x) < 2.6f)
                {
                    continue;
                }

                XianNiProps.GroundPatch(root.transform, new Vector3(x, 0f, z), Random.Range(2.2f, 5.5f), Art.Moss);
            }

            // 草丛填缝，避免大片空地过于干净
            for (int i = 0; i < 220; i++)
            {
                float x = Random.Range(-20f, 20f);
                if (Mathf.Abs(x) < 3.6f)
                {
                    continue;
                }

                XianNiProps.GrassTuft(
                    root.transform,
                    new Vector3(x, 0f, Random.Range(-16f, 20f)),
                    Art.Leaf,
                    6);
            }

            // 传送阵：阵纹 + 外圈石环。山门这道阵是门禁——
            // 剑台没凑齐四颗灵石就按不开，玩家的第一步必须是找灵石。
            CreatePortal(
                root.transform,
                "Portal_To_SwordTomb",
                new Vector3(0f, 0.10f, 28f),
                XianNiScenes.SwordTomb,
                "FromMountainGate",
                mats,
                true);
            GroundSeal(root.transform, "PortalStoneRing", new Vector3(0f, 0f, 28f), 1.12f, Art.Rock, 32);

            CreateSpawn(root.transform, new Vector3(0f, 0f, -10f), "Default", mats, true);
            CreateSpawn(root.transform, new Vector3(0f, 0f, -10f), "FromSwordTomb", mats, false);

            // 山门也得有剑可上：之前这里直接把 swordMount 置空，结果按 F 永远没反应，
            // 玩家会以为"按键坏了"。放在神道右侧空地，离开出生点约 7 米——
            // 太近会贴着镜头（灵石直接糊在脸上），太远又够不到 mountRange。
            GameObject swordMount = BuildSwordMount(root.transform, new Vector3(5.2f, 0f, -5.6f), mats);

            // 三枚灵石散在整条轴线上，逼玩家把神道、台阶、月台、下行梯都走一遍
            BuildSpiritStones(root.transform);

            SwordFlightController flight = CreatePlayer(new Vector3(0f, 0f, -10f), mats);
            if (flight != null)
            {
                flight.swordMount = swordMount.transform;
            }

            // 山中雾团
            XianNiProps.Mist(
                root.transform,
                new Vector3(0f, 1.2f, 4f),
                new Vector3(48f, 3f, 62f),
                new Color(0.82f, 0.88f, 0.86f, 0.10f),
                46);

            // 远景山峦：把空荡的地平线填掉，靠雾过渡成剪影
            XianNiProps.DistantHills(root.transform, Art.Hill, 18, 118f, 188f, 24f, 52f, 16f);

            SetupEnvironment(
                root.transform,
                XianNiTheme.MountainGate,
                XianNiScenes.MountainGate,
                "恒岳派山门");

            SaveScene(scene, XianNiScenes.MountainGate);
        }

        private static void SetupEnvironment(
            Transform root,
            XianNiTheme theme,
            string sceneId,
            string displayName)
        {
            XianNiArtKit.EnsureFolder(XianNiArtKit.ArtRoot);

            Material skybox = XianNiArtKit.EnsureSkybox(theme);
            VolumeProfile profile = XianNiArtKit.EnsurePostProfile(theme);

            XianNiArtKit.AddPostVolume(root, profile);
            CreateLight(root, XianNiThemeColors.SunColor(theme), XianNiThemeColors.SunIntensity(theme));
            CreateBootstrap(sceneId, displayName, theme, skybox);
            XianNiArtKit.ConfigureCameraAndQuality();
        }

        /// <summary>
        /// 神道活动边界：四面隐形墙把玩家留在中轴走廊内。
        ///
        /// 不是为了限制而限制。MountainGate 的主体（牌坊、台阶、传送阵、石灯、幡旗）
        /// 全都在 x=0 一线，玩家横向走出十来米，这些东西就整体滑出视野，
        /// 画面只剩一片空地和雾——看起来就像"场景根本没做"。
        /// 视觉上两侧是竹篱，墙有存在的理由，不会像空气墙那样突兀。
        /// </summary>
        private static void BuildPlayAreaFence(Transform parent)
        {
            GameObject fence = new GameObject("PlayAreaFence");
            fence.transform.SetParent(parent, false);

            // 左右两道：x = ±13，z 覆盖 -20 ~ 36
            // 高度必须够：御剑能飞到十几米，8 米高的墙拦不住，会直接飞出场景落到空白地面。
            // 做成 60 米高的"护山大阵"，从地面到高空都出不去。
            AddInvisibleWall(fence.transform, new Vector3(-13f, 30f, 8f), new Vector3(0.6f, 60f, 56f));
            AddInvisibleWall(fence.transform, new Vector3(13f, 30f, 8f), new Vector3(0.6f, 60f, 56f));

            // 前后两道
            AddInvisibleWall(fence.transform, new Vector3(0f, 30f, -20f), new Vector3(26f, 60f, 0.6f));
            AddInvisibleWall(fence.transform, new Vector3(0f, 30f, 36f), new Vector3(26f, 60f, 0.6f));
        }

        private static void AddInvisibleWall(Transform parent, Vector3 center, Vector3 size)
        {
            GameObject wall = new GameObject("Wall");
            wall.transform.SetParent(parent, false);
            wall.transform.position = center;

            BoxCollider box = wall.AddComponent<BoxCollider>();
            box.size = size;
        }

        private static void BuildSwordTomb(Materials mats)
        {
            Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            GameObject root = new GameObject("SwordTomb");

            CreateCube("Ground", new Vector3(0f, -0.5f, 0f), new Vector3(90f, 1f, 110f), mats.DarkStone, root.transform);
            XianNiProps.StonePath(root.transform, -30f, 50f, 3.9f, Art, Art.Paving, Art.PavingDark);

            // 环形崖壁，越往外越高，形成"冢"的围合感
            for (int i = 0; i < 20; i++)
            {
                float angle = i * Mathf.PI * 2f / 20f;
                float radius = Random.Range(34f, 44f);
                float height = Random.Range(10f, 26f);
                CreateCube(
                    $"Cliff_{i:00}",
                    new Vector3(Mathf.Sin(angle) * radius, height * 0.5f, Mathf.Cos(angle) * radius),
                    new Vector3(Random.Range(4f, 9f), height, Random.Range(4f, 9f)),
                    Art.Rock,
                    root.transform);
            }

            // 更远处插天的石峰，撑住远景剪影
            for (int i = 0; i < 8; i++)
            {
                float angle = Random.Range(0f, Mathf.PI * 2f);
                float radius = Random.Range(52f, 70f);
                float height = Random.Range(28f, 52f);
                CreateCube(
                    $"Spire_{i:00}",
                    new Vector3(Mathf.Sin(angle) * radius, height * 0.5f, Mathf.Cos(angle) * radius),
                    new Vector3(Random.Range(5f, 10f), height, Random.Range(5f, 10f)),
                    mats.DarkStone,
                    root.transform);
            }

            // 浮空岛：上面一块石板，下面吊一块倒锥形，避免"悬空方片"的塑料感
            for (int i = 0; i < 7; i++)
            {
                Vector3 position = new Vector3(Random.Range(-18f, 18f), Random.Range(4f, 12f), Random.Range(-20f, 34f));
                float size = Random.Range(4f, 7f);

                CreateCube(
                    $"FloatingIsland_{i:00}",
                    position,
                    new Vector3(size, 0.9f, size),
                    Art.Rock,
                    root.transform);

                GameObject underside = CreateCube(
                    $"FloatingIsland_{i:00}_Root",
                    position - Vector3.up * (size * 0.62f),
                    new Vector3(size * 0.55f, size * 1.1f, size * 0.55f),
                    mats.DarkStone,
                    root.transform);
                underside.transform.rotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 180f);
            }

            // 残剑：插满地面，倾斜角度随机
            for (int i = 0; i < 30; i++)
            {
                Vector3 position = new Vector3(Random.Range(-24f, 24f), 1.2f, Random.Range(-24f, 36f));
                GameObject sword = CreateCube(
                    $"DeadSword_{i:00}",
                    position,
                    new Vector3(0.09f, Random.Range(1.6f, 3.2f), 0.09f),
                    mats.Sword,
                    root.transform);
                sword.transform.rotation = Quaternion.Euler(
                    Random.Range(-18f, 18f),
                    Random.Range(0f, 360f),
                    Random.Range(-28f, 28f));
            }

            Vector3[] ringPositions =
            {
                new Vector3(0f, 5f, 4f),
                new Vector3(6f, 7f, 12f),
                new Vector3(-5f, 9f, 20f),
                new Vector3(7f, 11f, 30f),
                new Vector3(0f, 6f, 40f)
            };

            for (int i = 0; i < ringPositions.Length; i++)
            {
                CreateRing(root.transform, $"FlightRing_{i:00}", ringPositions[i], 2.4f, Art.Rune);
            }

            // 剑台：石座 + 插剑 + 剑阵光圈
            GameObject mount = BuildSwordMount(root.transform, new Vector3(0f, 0f, 2f), mats);

            CreatePortal(
                root.transform,
                "Portal_Back_MountainGate",
                new Vector3(0f, 0.10f, -34f),
                XianNiScenes.MountainGate,
                "FromSwordTomb",
                mats);
            GroundSeal(root.transform, "PortalStoneRing_Back", new Vector3(0f, 0f, -34f), 1.12f, Art.Rock, 32);

            CreatePortal(
                root.transform,
                "Portal_To_DevilSea",
                new Vector3(0f, 0.10f, 46f),
                XianNiScenes.DevilSea,
                "FromSwordTomb",
                mats);
            GroundSeal(root.transform, "PortalStoneRing_Fwd", new Vector3(0f, 0f, 46f), 1.12f, Art.Rock, 32);

            // 冷色石灯笼，沿路指引
            Color lantern = XianNiThemeColors.LanternColor(XianNiTheme.SwordTomb);
            XianNiProps.StoneLantern(root.transform, new Vector3(-3.6f, 0f, -22f), Art, lantern, true);
            XianNiProps.StoneLantern(root.transform, new Vector3(3.6f, 0f, -22f), Art, lantern, true);
            XianNiProps.StoneLantern(root.transform, new Vector3(-3.6f, 0f, 12f), Art, lantern, true);
            XianNiProps.StoneLantern(root.transform, new Vector3(3.6f, 0f, 12f), Art, lantern, true);
            XianNiProps.StoneLantern(root.transform, new Vector3(-3.6f, 0f, 38f), Art, lantern, false);
            XianNiProps.StoneLantern(root.transform, new Vector3(3.6f, 0f, 38f), Art, lantern, false);

            CreateSpawn(root.transform, new Vector3(0f, 0f, -26f), "Default", mats, true);
            CreateSpawn(root.transform, new Vector3(0f, 0f, -26f), "FromMountainGate", mats, false);
            CreateSpawn(root.transform, new Vector3(0f, 0f, 38f), "FromDevilSea", mats, false);

            SwordFlightController flight = CreatePlayer(new Vector3(0f, 0f, -26f), mats);
            if (flight != null)
            {
                flight.swordMount = mount.transform;
            }

            XianNiProps.Mist(
                root.transform,
                new Vector3(0f, 2.5f, 8f),
                new Vector3(70f, 6f, 90f),
                new Color(0.62f, 0.76f, 0.95f, 0.09f),
                54);

            XianNiProps.DistantHills(root.transform, Art.Hill, 16, 126f, 196f, 38f, 74f, 14f);

            SetupEnvironment(root.transform, XianNiTheme.SwordTomb, XianNiScenes.SwordTomb, "剑冢");

            SaveScene(scene, XianNiScenes.SwordTomb);
        }

        private static void BuildDevilSea(Materials mats)
        {
            Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            GameObject root = new GameObject("DevilSea");

            CreateCube("SeaBed", new Vector3(0f, -2.2f, 0f), new Vector3(120f, 1f, 130f), mats.DarkStone, root.transform);

            // 血海：滚动法线贴图做流动感，保留碰撞让玩家不至于掉下去
            GameObject sea = CreateCube("Sea", new Vector3(0f, -0.15f, 0f), new Vector3(120f, 0.2f, 130f), mats.Sea, root.transform);
            XianNiSeaAnimator seaAnimator = sea.AddComponent<XianNiSeaAnimator>();
            seaAnimator.target = sea.GetComponent<Renderer>();
            seaAnimator.bobAmplitude = 0.0f;

            // 石堤：从出生点通向传送阵，避免踩在水面上
            XianNiProps.StonePath(root.transform, -34f, 8f, 3.9f, Art, Art.Paving, Art.PavingDark, 0.10f);

            for (int i = 0; i < 26; i++)
            {
                float angle = Random.Range(0f, Mathf.PI * 2f);
                float radius = Random.Range(11f, 40f);
                float height = Random.Range(1.5f, 13f);
                CreateCylinder(
                    $"BlackRock_{i:00}",
                    new Vector3(Mathf.Sin(angle) * radius, height * 0.5f - 0.1f, Mathf.Cos(angle) * radius),
                    new Vector3(Random.Range(1.2f, 3.8f), height, Random.Range(1.2f, 3.8f)),
                    Art.Rock,
                    root.transform);
            }

            for (int i = 0; i < 6; i++)
            {
                CreateCube(
                    $"BrokenPillar_{i:00}",
                    new Vector3(Random.Range(-16f, 16f), Random.Range(1f, 4f), Random.Range(-8f, 24f)),
                    new Vector3(Random.Range(0.8f, 1.5f), Random.Range(2f, 6f), Random.Range(0.8f, 1.5f)),
                    mats.Blood,
                    root.transform);
            }

            // 观景石台（带石栏），给"前哨"一点人造痕迹
            CreateCube("Platform_Main", new Vector3(0f, 0.16f, -28f), new Vector3(14f, 0.6f, 14f), Art.Bricks, root.transform);
            XianNiProps.Railing(root.transform, new Vector3(-6.6f, 0.46f, -34.6f), new Vector3(6.6f, 0.46f, -34.6f), Art);
            XianNiProps.Railing(root.transform, new Vector3(-6.6f, 0.46f, -34.6f), new Vector3(-6.6f, 0.46f, -21.6f), Art);
            XianNiProps.Railing(root.transform, new Vector3(6.6f, 0.46f, -34.6f), new Vector3(6.6f, 0.46f, -21.6f), Art);

            // 血星：远景剪影 + 自发光
            GameObject bloodStar = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            bloodStar.name = "BloodStar";
            bloodStar.transform.SetParent(root.transform, false);
            bloodStar.transform.localPosition = new Vector3(6f, 52f, 104f);
            bloodStar.transform.localScale = Vector3.one * 26f;
            bloodStar.GetComponent<Renderer>().sharedMaterial = mats.Blood;
            Object.DestroyImmediate(bloodStar.GetComponent<Collider>());

            CreatePortal(
                root.transform,
                "Portal_Back_SwordTomb",
                new Vector3(0f, 0.10f, -40f),
                XianNiScenes.SwordTomb,
                "FromDevilSea",
                mats);
            GroundSeal(root.transform, "PortalStoneRing", new Vector3(0f, 0f, -40f), 1.12f, Art.Rock, 32);

            Color lantern = XianNiThemeColors.LanternColor(XianNiTheme.DevilSea);
            XianNiProps.StoneLantern(root.transform, new Vector3(-4.2f, 0f, -34f), Art, lantern, true);
            XianNiProps.StoneLantern(root.transform, new Vector3(4.2f, 0f, -34f), Art, lantern, true);
            XianNiProps.StoneLantern(root.transform, new Vector3(-4.2f, 0f, -12f), Art, lantern, true);
            XianNiProps.StoneLantern(root.transform, new Vector3(4.2f, 0f, -12f), Art, lantern, true);

            CreateSpawn(root.transform, new Vector3(0f, 0.46f, -30f), "Default", mats, true);
            CreateSpawn(root.transform, new Vector3(0f, 0.46f, -30f), "FromSwordTomb", mats, false);

            CreatePlayer(new Vector3(0f, 0.46f, -30f), mats);

            XianNiProps.Mist(
                root.transform,
                new Vector3(0f, 1.0f, 0f),
                new Vector3(90f, 4f, 100f),
                new Color(0.85f, 0.35f, 0.30f, 0.10f),
                60);

            XianNiProps.DistantHills(root.transform, Art.Hill, 16, 116f, 178f, 26f, 56f, 8f);

            SetupEnvironment(root.transform, XianNiTheme.DevilSea, XianNiScenes.DevilSea, "修魔海前哨");

            SaveScene(scene, XianNiScenes.DevilSea);
        }

        /// <summary>
        /// 剑台：石座 + 插剑 + 四颗灵石 + 剑阵光圈。
        /// 两个场景共用，山门也需要它——否则 SwordFlightController.swordMount 为空，
        /// 按 F 上剑永远不触发（玩家会以为按键失灵）。
        /// </summary>
        private static GameObject BuildSwordMount(Transform parent, Vector3 localPosition, Materials mats)
        {
            GameObject mount = new GameObject("SwordMount");
            mount.transform.SetParent(parent, false);
            mount.transform.localPosition = localPosition;

            CreateCube("Mount_Pedestal", new Vector3(0f, 0.35f, 0f), new Vector3(1.7f, 0.7f, 1.7f), Art.Rock, mount.transform);
            CreateCube("Mount_Pedestal_Top", new Vector3(0f, 0.75f, 0f), new Vector3(2.0f, 0.12f, 2.0f), mats.Stone, mount.transform);

            // 剑必须是一整把：剑柄、剑格、剑身挂在同一个节点上一起倾斜。
            // 之前每块各自设 y 和旋转角度，剑身歪 28°、剑格却是平的，
            // 远远看去就是三根互不相干的棍子。
            GameObject sword = new GameObject("Sword");
            sword.transform.SetParent(mount.transform, false);
            sword.transform.localPosition = new Vector3(0f, 0.78f, 0f);
            sword.transform.localRotation = Quaternion.Euler(12f, 0f, 0f);

            CreateCube("Sword_Pommel", new Vector3(0f, 0.02f, 0f), new Vector3(0.13f, 0.09f, 0.13f), Art.ClothGold, sword.transform);
            CreateCube("Sword_Grip", new Vector3(0f, 0.27f, 0f), new Vector3(0.09f, 0.42f, 0.09f), Art.WoodDark, sword.transform);
            CreateCube("Sword_Guard", new Vector3(0f, 0.52f, 0f), new Vector3(0.56f, 0.08f, 0.14f), Art.ClothGold, sword.transform);
            CreateCube("Sword_Blade", new Vector3(0f, 1.54f, 0f), new Vector3(0.22f, 1.96f, 0.05f), mats.Sword, sword.transform);

            // 剑尖：一块小方体绕 Z 转 45°，正视图里就是一个尖角
            GameObject tip = CreateCube("Sword_Tip", new Vector3(0f, 2.58f, 0f), new Vector3(0.156f, 0.156f, 0.05f), mats.Sword, sword.transform);
            tip.transform.localRotation = Quaternion.Euler(0f, 0f, 45f);

            // 四颗灵石：必须落在台面四角上。放在半径 1.55 的外圈时，
            // 台面只有 1.1 的半径，四颗珠子就变成半空中飘着的光球。
            // index 0 保留为"原本就在的那颗"，其余三颗隐藏，等玩家找回灵石再点亮。
            GameObject[] slotStones = new GameObject[4];
            for (int i = 0; i < 4; i++)
            {
                float angle = i * 90f + 45f;
                Vector3 offset = Quaternion.Euler(0f, angle, 0f) * new Vector3(0.76f, 0f, 0f);
                GameObject stone = XianNiProps.Sphere(
                    "SocketStone_" + i,
                    new Vector3(offset.x, 1.0f, offset.z),
                    0.5f,
                    Art.Jade,
                    mount.transform);
                stone.transform.localScale = new Vector3(0.22f, 0.36f, 0.22f);
                stone.SetActive(i == 0);
                slotStones[i] = stone;
            }

            // 剑阵：Clear 默认在 XY 平面画圈，不转就是竖着的一个大呼啦圈，
            // 摆在剑台旁会像一扇悬空的怪门。转 90° 放平贴地，并缩到石座尺寸。
            GameObject mountArray = XianNiProps.Clear(
                mount.transform,
                "MountArray",
                new Vector3(0f, 0.06f, 0f),
                Vector3.one * 0.5f,
                Art.Rune,
                44);
            mountArray.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);

            // 石位与"剑台觉醒"的表现：
            // 四颗灵石里 index 0 是原本就在的那颗，另外三颗要玩家从场景里找回。
            // 觉醒后立一道青光柱 —— 这比换材质可靠，不依赖材质实例化。
            GameObject column = CreateCylinder(
                "AwakenColumn",
                new Vector3(0f, 7f, 0f),
                new Vector3(0.14f, 7f, 0.14f),
                Art.Rune,
                mount.transform);
            Collider columnCollider = column.GetComponent<Collider>();
            if (columnCollider != null)
            {
                columnCollider.enabled = false;
            }

            column.SetActive(false);

            GameObject lightHost = new GameObject("AwakenLight");
            lightHost.transform.SetParent(mount.transform, false);
            lightHost.transform.localPosition = new Vector3(0f, 1.6f, 0f);
            Light awakenLight = lightHost.AddComponent<Light>();
            awakenLight.type = LightType.Point;
            awakenLight.color = new Color(0.45f, 0.92f, 1f);
            awakenLight.range = 14f;
            awakenLight.intensity = 0f;
            awakenLight.shadows = LightShadows.None;

            XianNiMountSocket socket = mount.AddComponent<XianNiMountSocket>();
            Transform[] slotTransforms = new Transform[4];
            for (int i = 0; i < 4; i++)
            {
                slotTransforms[i] = slotStones[i] != null ? slotStones[i].transform : null;
            }

            socket.slotStones = slotTransforms;
            socket.awakenColumn = column;
            socket.awakenLight = awakenLight;
            socket.arrayRing = mountArray.transform;

            return mount;
        }

        /// <summary>
        /// 三枚散落的灵石。位置刻意分散：一枚在神道旁、一枚要上台阶过牌坊、
        /// 一枚在下行梯之后——玩家必须走完整条轴线才凑得齐。
        /// </summary>
        private static void BuildSpiritStones(Transform parent)
        {
            GameObject group = new GameObject("SpiritStones");
            group.transform.SetParent(parent, false);

            // y 必须跟着所在台面走：第二枚在月台上，写 0 会被埋进 2 米高的台基里，
            // 玩家站在它正上方的石板上，却看不见任何东西。
            Vector3[] spots =
            {
                new Vector3(7.6f, 0f, 2.2f),
                new Vector3(-5.0f, 2.0f, 16.6f),
                new Vector3(4.6f, 0f, 23.4f),
            };

            for (int i = 0; i < spots.Length; i++)
            {
                GameObject stoneRoot = new GameObject($"SpiritStone_{i:00}");
                stoneRoot.transform.SetParent(group.transform, false);
                stoneRoot.transform.localPosition = spots[i];

                GameObject gem = XianNiProps.Sphere(
                    "Gem",
                    new Vector3(0f, 0.95f, 0f),
                    0.5f,
                    Art.Jade,
                    stoneRoot.transform);
                gem.transform.localScale = new Vector3(0.24f, 0.52f, 0.24f);
                gem.transform.localRotation = Quaternion.Euler(6f, 0f, 5f);

                // 悬在半空的球体会挡住角色，捡取判定靠距离，不需要碰撞
                Collider gemCollider = gem.GetComponent<Collider>();
                if (gemCollider != null)
                {
                    gemCollider.enabled = false;
                }

                GameObject mark = XianNiProps.Clear(
                    stoneRoot.transform,
                    "Mark",
                    new Vector3(0f, 0.03f, 0f),
                    Vector3.one * 0.22f,
                    Art.Rune,
                    24);
                mark.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);

                XianNiSpiritStone stone = stoneRoot.AddComponent<XianNiSpiritStone>();
                stone.stoneId = "stone_" + i;
            }
        }

        private static SwordFlightController CreatePlayer(Vector3 position, Materials mats)
        {
            GameObject prefab = AssetDatabase.LoadAssetAtPath<GameObject>(XrRigPath);
            if (prefab == null)
            {
                Debug.LogError($"[XianNi] 找不到 XR Origin 预制体：{XrRigPath}");
                return null;
            }

            GameObject player = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
            player.name = "XR Origin (XR Rig)";
            player.transform.position = position;

            XianNiPlayerRig rig = player.GetComponent<XianNiPlayerRig>();
            if (rig == null)
            {
                rig = player.AddComponent<XianNiPlayerRig>();
            }

            rig.head = XianNiPlayerRig.FindDeep(player.transform, "Main Camera");
            rig.leftHand = XianNiPlayerRig.FindDeep(player.transform, "Left Controller");
            rig.rightHand = XianNiPlayerRig.FindDeep(player.transform, "Right Controller");
            rig.controller = player.GetComponent<CharacterController>();

            Transform locomotion = XianNiPlayerRig.FindDeep(player.transform, "Locomotion");
            rig.locomotionRoot = locomotion != null ? locomotion.gameObject : null;

            GameObject sword = CreateCube(
                "SwordVisual",
                new Vector3(0f, -0.95f, 0.55f),
                new Vector3(0.1f, 0.04f, 1.5f),
                mats.Sword,
                player.transform);
            Collider swordCollider = sword.GetComponent<Collider>();
            if (swordCollider != null)
            {
                swordCollider.enabled = false;
            }

            sword.SetActive(false);
            rig.swordVisual = sword.transform;

            SwordFlightController flight = player.GetComponent<SwordFlightController>();
            if (flight == null)
            {
                flight = player.AddComponent<SwordFlightController>();
            }

            flight.player = rig;
            flight.groundMask = Physics.DefaultRaycastLayers;
            return flight;
        }

        private static void CreateSpawn(Transform parent, Vector3 position, string spawnId, Materials mats, bool withPad)
        {
            GameObject spawn = new GameObject($"Spawn_{spawnId}");
            spawn.transform.SetParent(parent, false);
            spawn.transform.localPosition = position;
            XianNiSpawnPoint point = spawn.AddComponent<XianNiSpawnPoint>();
            point.spawnId = spawnId;

            if (withPad)
            {
                GameObject pad = CreateCylinder(
                    "SpawnPad",
                    position + Vector3.up * 0.02f,
                    new Vector3(1.8f, 0.02f, 1.8f),
                    mats.Spawn,
                    parent);

                Collider padCollider = pad.GetComponent<Collider>();
                if (padCollider != null)
                {
                    padCollider.enabled = false;
                }
            }
        }

        /// <summary>
        /// 贴地的石阵纹：Clear 默认躺在 XY 平面（竖着立起来），这里压平到地面，
        /// 和传送阵的阵心同心。
        /// </summary>
        private static void GroundSeal(Transform parent, string name, Vector3 center, float radiusScale, Material material, int segments = 40)
        {
            GameObject seal = XianNiProps.Clear(
                parent,
                name,
                new Vector3(center.x, 0.02f, center.z),
                Vector3.one * radiusScale,
                material,
                segments);
            seal.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);
        }

        private static XianNiPortal CreatePortal(
            Transform parent,
            string name,
            Vector3 position,
            string targetScene,
            string targetSpawn,
            Materials mats,
            bool requireAwakenedMount = false)
        {
            GameObject portalObject = new GameObject(name);
            portalObject.transform.SetParent(parent, false);
            portalObject.transform.localPosition = position;

            GameObject ring = CreateRing(portalObject.transform, "Ring", Vector3.zero, 2.2f, mats.Portal);
            Renderer[] renderers = ring.GetComponentsInChildren<Renderer>();

            // 竖立的圆环绕 Y 轴自转会周期性转到侧面、整圈消失，像坏掉一样。
            // 传送阵本来就该是地上的阵纹，压平之后自转才是绕阵心转，怎么转都完整。
            ring.transform.localRotation = Quaternion.Euler(90f, 0f, 0f);

            XianNiPortal portal = portalObject.AddComponent<XianNiPortal>();
            portal.targetSceneName = targetScene;
            portal.targetSpawnId = targetSpawn;
            portal.ringRenderers = renderers;
            portal.startActive = false;
            portal.requireAwakenedMount = requireAwakenedMount;
            return portal;
        }

        private static GameObject CreateRing(Transform parent, string name, Vector3 position, float radius, Material material)
        {
            GameObject root = new GameObject(name);
            root.transform.SetParent(parent, false);
            root.transform.localPosition = position;

            const int segments = 16;
            float segmentLength = 2f * Mathf.PI * radius / segments * 0.95f;

            for (int i = 0; i < segments; i++)
            {
                float angle = i * Mathf.PI * 2f / segments;
                float degrees = angle * Mathf.Rad2Deg;

                GameObject segment = CreateCube(
                    $"Segment_{i:00}",
                    new Vector3(Mathf.Sin(angle) * radius, Mathf.Cos(angle) * radius, 0f),
                    new Vector3(0.22f, segmentLength, 0.22f),
                    material,
                    root.transform);
                segment.transform.localRotation = Quaternion.Euler(0f, 0f, -degrees);

                Collider segmentCollider = segment.GetComponent<Collider>();
                if (segmentCollider != null)
                {
                    segmentCollider.enabled = false;
                }
            }

            return root;
        }

        private static GameObject CreateCube(string name, Vector3 position, Vector3 scale, Material material, Transform parent)
        {
            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = position;
            go.transform.localScale = scale;

            Renderer renderer = go.GetComponent<Renderer>();
            if (renderer != null && material != null)
            {
                renderer.sharedMaterial = material;
            }

            return go;
        }

        private static GameObject CreateCylinder(string name, Vector3 position, Vector3 scale, Material material, Transform parent)
        {
            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = position;
            go.transform.localScale = scale;

            Renderer renderer = go.GetComponent<Renderer>();
            if (renderer != null && material != null)
            {
                renderer.sharedMaterial = material;
            }

            return go;
        }

        private static void CreateBootstrap(string sceneId, string displayName, XianNiTheme theme, Material skybox)
        {
            GameObject go = new GameObject("SceneBootstrap");
            XianNiSceneBootstrap bootstrap = go.AddComponent<XianNiSceneBootstrap>();
            bootstrap.sceneId = sceneId;
            bootstrap.displayName = displayName;
            bootstrap.theme = theme;
            bootstrap.skyboxOverride = skybox;
        }

        private static void CreateLight(Transform parent, Color color, float intensity)
        {
            GameObject go = new GameObject("Directional Light");
            go.transform.SetParent(parent, false);
            go.transform.rotation = Quaternion.Euler(48f, -32f, 0f);

            Light light = go.AddComponent<Light>();
            light.type = LightType.Directional;
            light.color = color;
            light.intensity = intensity;
            light.shadows = LightShadows.Soft;
            light.shadowStrength = 0.85f;
            light.shadowBias = 0.045f;
            light.shadowNormalBias = 0.4f;

            RenderSettings.sun = light;
        }

        private static Materials CreateMaterials()
        {
            Texture2D stone = XianNiArtKit.StoneNormal();
            Texture2D ripple = XianNiArtKit.RippleNormal();

            return new Materials
            {
                Ground = XianNiArtKit.MakeMaterial(
                    "M_Ground",
                    new Color(0.285f, 0.315f, 0.265f),
                    Color.black,
                    0f,
                    0.10f,
                    stone,
                    6f),
                Stone = XianNiArtKit.MakeMaterial(
                    "M_Stone",
                    new Color(0.545f, 0.545f, 0.505f),
                    Color.black,
                    0f,
                    0.18f,
                    stone,
                    2f),
                DarkStone = XianNiArtKit.MakeMaterial(
                    "M_DarkStone",
                    new Color(0.145f, 0.155f, 0.165f),
                    Color.black,
                    0f,
                    0.14f,
                    stone,
                    3f),
                Sword = XianNiArtKit.MakeMaterial(
                    "M_Sword",
                    new Color(0.72f, 0.76f, 0.80f),
                    Color.black,
                    0.92f,
                    0.78f,
                    null,
                    1f),
                Portal = XianNiArtKit.MakeMaterial(
                    "M_Portal",
                    new Color(0.10f, 0.42f, 0.62f),
                    new Color(0.16f, 0.75f, 0.95f) * 1.8f,
                    0f,
                    0.62f,
                    null,
                    1f),
                Bamboo = XianNiArtKit.MakeMaterial(
                    "M_Bamboo",
                    new Color(0.175f, 0.355f, 0.185f),
                    Color.black,
                    0f,
                    0.24f,
                    null,
                    1f),
                Sea = XianNiArtKit.MakeMaterial(
                    "M_Sea",
                    new Color(0.235f, 0.035f, 0.045f),
                    new Color(0.055f, 0.005f, 0.008f),
                    0.18f,
                    0.92f,
                    ripple,
                    6f),
                Gold = XianNiArtKit.MakeMaterial(
                    "M_Gold",
                    new Color(0.86f, 0.66f, 0.28f),
                    new Color(0.14f, 0.09f, 0.02f),
                    0.88f,
                    0.68f,
                    null,
                    1f),
                Spawn = XianNiArtKit.MakeMaterial(
                    "M_Spawn",
                    new Color(0.10f, 0.78f, 0.78f),
                    new Color(0.10f, 0.70f, 0.70f) * 1.8f,
                    0f,
                    0.55f,
                    null,
                    1f),
                Blood = XianNiArtKit.MakeMaterial(
                    "M_Blood",
                    new Color(0.48f, 0.035f, 0.045f),
                    new Color(0.42f, 0.02f, 0.02f) * 1.4f,
                    0f,
                    0.48f,
                    stone,
                    4f)
            };
        }

        private static void SaveScene(Scene scene, string name)
        {
            string path = $"{SceneFolder}/{name}.scene";
            EditorSceneManager.SaveScene(scene, path);
            Debug.Log($"[XianNi] 已生成灰盒场景：{path}");
        }

        private static void AddScenesToBuildSettings()
        {
            string[] paths =
            {
                $"{SceneFolder}/{XianNiScenes.MountainGate}.scene",
                $"{SceneFolder}/{XianNiScenes.SwordTomb}.scene",
                $"{SceneFolder}/{XianNiScenes.DevilSea}.scene"
            };

            List<EditorBuildSettingsScene> existing = new List<EditorBuildSettingsScene>(EditorBuildSettings.scenes);
            List<EditorBuildSettingsScene> ordered = new List<EditorBuildSettingsScene>();

            // 三个切片场景固定排在前面，山门为启动场景；其余场景原样保留在后面。
            foreach (string path in paths)
            {
                EditorBuildSettingsScene match = null;
                foreach (EditorBuildSettingsScene scene in existing)
                {
                    if (scene.path == path)
                    {
                        match = scene;
                        break;
                    }
                }

                if (match == null)
                {
                    match = new EditorBuildSettingsScene(path, true);
                }

                match.enabled = true;
                ordered.Add(match);
            }

            foreach (EditorBuildSettingsScene scene in existing)
            {
                if (!ordered.Exists(s => s.path == scene.path))
                {
                    ordered.Add(scene);
                }
            }

            EditorBuildSettings.scenes = ordered.ToArray();
        }

        private static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path))
            {
                return;
            }

            string parent = Path.GetDirectoryName(path)?.Replace('\\', '/');
            string folderName = Path.GetFileName(path);

            if (!string.IsNullOrEmpty(parent) && !AssetDatabase.IsValidFolder(parent))
            {
                EnsureFolder(parent);
            }

            AssetDatabase.CreateFolder(parent, folderName);
        }
    }
}
