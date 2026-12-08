using UnityEditor;
using UnityEngine;
using XianNi;

namespace XianNi.EditorTools
{
    /// <summary>
    /// 国风构件库：石灯笼、石栏、幡旗、飞檐、石板路、竹叶、草丛、雾气。
    /// 全部用基础几何拼，保证低多边形体块感，同时把剪影做出中式特征。
    /// </summary>
    public static class XianNiProps
    {
        // ────────────────────────────────────────────── 基础图元

        public static GameObject Cube(string name, Vector3 position, Vector3 scale, Material material, Transform parent)
        {
            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Cube);
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = position;
            go.transform.localScale = scale;

            if (material != null)
            {
                go.GetComponent<Renderer>().sharedMaterial = material;
            }

            return go;
        }

        public static GameObject Cylinder(string name, Vector3 position, Vector3 scale, Material material, Transform parent)
        {
            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = position;
            go.transform.localScale = scale;

            if (material != null)
            {
                go.GetComponent<Renderer>().sharedMaterial = material;
            }

            return go;
        }

        public static GameObject Sphere(string name, Vector3 position, float scale, Material material, Transform parent)
        {
            GameObject go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = position;
            go.transform.localScale = Vector3.one * scale;

            if (material != null)
            {
                go.GetComponent<Renderer>().sharedMaterial = material;
            }

            Object.DestroyImmediate(go.GetComponent<Collider>());
            return go;
        }

        /// <summary>挂程序化网格。用于方盒拼不出来的形体：山峦、草叶、苔痕、竹竿。</summary>
        public static GameObject MeshObject(string name, Vector3 position, Mesh mesh, Material material, Transform parent)
        {
            GameObject go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.position = position;

            MeshFilter filter = go.AddComponent<MeshFilter>();
            filter.sharedMesh = mesh;

            MeshRenderer renderer = go.AddComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            renderer.receiveShadows = true;

            return go;
        }

        private static void NoCollider(GameObject go)        {
            Collider collider = go.GetComponent<Collider>();
            if (collider != null)
            {
                Object.DestroyImmediate(collider);
            }
        }

        // ────────────────────────────────────────────── 石灯笼

        /// <summary>
        /// 石灯笼：基座 + 竿 + 中台 + 火袋（自发光）+ 笠 + 宝珠 + 暖光点光源。
        /// VR 里点光源开销大，range 控制在 10 米内，只有近处几盏带光。
        /// </summary>
        public static GameObject StoneLantern(
            Transform parent,
            Vector3 position,
            XianNiArtKit.ArtMats mats,
            Color lightColor,
            bool withLight,
            float scale = 1f)
        {
            GameObject root = new GameObject("StoneLantern");
            root.transform.SetParent(parent, false);
            root.transform.localPosition = position;
            root.transform.localScale = Vector3.one * scale;

            Cube("Base", new Vector3(0f, 0.09f, 0f), new Vector3(0.62f, 0.18f, 0.62f), mats.Rock, root.transform);
            Cylinder("Shaft", new Vector3(0f, 0.55f, 0f), new Vector3(0.30f, 0.38f, 0.30f), mats.Rock, root.transform);
            Cylinder("Middle", new Vector3(0f, 0.95f, 0f), new Vector3(0.66f, 0.06f, 0.66f), mats.Rock, root.transform);
            Cube("FireBox", new Vector3(0f, 1.20f, 0f), new Vector3(0.44f, 0.40f, 0.44f), mats.Paper, root.transform);

            // 火袋四角立柱，让自发光只从缝里透出来
            for (int i = 0; i < 4; i++)
            {
                float angle = i * 90f;
                Vector3 offset = Quaternion.Euler(0f, angle, 0f) * new Vector3(0.235f, 0f, 0f);
                Cube("Post", new Vector3(offset.x, 1.20f, offset.z), new Vector3(0.07f, 0.42f, 0.07f), mats.Rock, root.transform);
            }

            Cube("Roof", new Vector3(0f, 1.46f, 0f), new Vector3(0.86f, 0.10f, 0.86f), mats.RoofTile, root.transform);
            Cube("RoofTop", new Vector3(0f, 1.54f, 0f), new Vector3(0.56f, 0.08f, 0.56f), mats.RoofTile, root.transform);
            Sphere("Finial", new Vector3(0f, 1.64f, 0f), 0.14f, mats.Rock, root.transform);

            if (withLight)
            {
                GameObject lightGo = new GameObject("Light");
                lightGo.transform.SetParent(root.transform, false);
                lightGo.transform.localPosition = new Vector3(0f, 1.22f, 0f);

                Light light = lightGo.AddComponent<Light>();
                light.type = LightType.Point;
                light.color = lightColor;
                light.intensity = 2.4f;
                light.range = 11f;
                light.shadows = LightShadows.None;

                lightGo.AddComponent<XianNiLightFlicker>();
            }

            return root;
        }

        // ────────────────────────────────────────────── 石栏

        /// <summary>石栏杆：沿线均布望柱，柱间两道横栏。</summary>
        public static void Railing(Transform parent, Vector3 from, Vector3 to, XianNiArtKit.ArtMats mats, float postSpacing = 2.2f)
        {
            Vector3 delta = to - from;
            float length = delta.magnitude;
            if (length < 0.1f)
            {
                return;
            }

            Vector3 direction = delta / length;
            int posts = Mathf.Max(2, Mathf.RoundToInt(length / postSpacing) + 1);

            for (int i = 0; i < posts; i++)
            {
                Vector3 position = from + direction * (length * i / (posts - 1f));
                Cube($"Post_{i:00}", position + Vector3.up * 0.52f, new Vector3(0.16f, 1.04f, 0.16f), mats.Rock, parent);
                Cube($"PostCap_{i:00}", position + Vector3.up * 1.08f, new Vector3(0.24f, 0.10f, 0.24f), mats.Rock, parent);
            }

            Vector3 middle = (from + to) * 0.5f;
            float yaw = Mathf.Atan2(direction.x, direction.z) * Mathf.Rad2Deg;

            for (int level = 0; level < 2; level++)
            {
                float height = level == 0 ? 0.72f : 0.40f;
                GameObject rail = Cube(
                    $"Rail_{level}",
                    middle + Vector3.up * height,
                    new Vector3(0.09f, 0.08f, length),
                    mats.Rock,
                    parent);
                rail.transform.localRotation = Quaternion.Euler(0f, yaw, 0f);
            }
        }

        // ────────────────────────────────────────────── 幡旗

        public static GameObject Banner(Transform parent, Vector3 position, XianNiArtKit.ArtMats mats, bool red)
        {
            GameObject root = new GameObject("Banner");
            root.transform.SetParent(parent, false);
            root.transform.localPosition = position;

            Cylinder("Pole", new Vector3(0f, 1.9f, 0f), new Vector3(0.09f, 1.9f, 0.09f), mats.WoodDark, root.transform);
            Cube("CrossBar", new Vector3(0.55f, 3.62f, 0f), new Vector3(1.25f, 0.07f, 0.07f), mats.WoodDark, root.transform);
            Cube("Finial", new Vector3(0f, 3.86f, 0f), new Vector3(0.16f, 0.22f, 0.16f), mats.Bronze, root.transform);

            Material cloth = red ? mats.ClothRed : mats.ClothGold;
            GameObject flag = Cube("Cloth", new Vector3(0.62f, 2.86f, 0f), new Vector3(0.9f, 1.55f, 0.03f), cloth, root.transform);
            flag.transform.localRotation = Quaternion.Euler(0f, 0f, 6f);

            Cube("Tassel", new Vector3(1.08f, 2.02f, 0f), new Vector3(0.10f, 0.26f, 0.10f), mats.Bronze, root.transform);
            return root;
        }

        // ────────────────────────────────────────────── 飞檐

        /// <summary>
        /// 屋顶/飞檐：主坡面 + 瓦垄 + 檐口 + 两端起翘 + 斗拱。
        /// 用几块斜置立方体做翘角，是低多边形中最省面数又能读出中式屋顶的做法。
        /// </summary>
        public static GameObject Eave(
            Transform parent,
            string name,
            Vector3 center,
            float width,
            float depth,
            XianNiArtKit.ArtMats mats,
            float pitch = -16f)
        {
            GameObject root = new GameObject(name);
            root.transform.SetParent(parent, false);
            root.transform.localPosition = center;

            GameObject slope = Cube("Slope", Vector3.zero, new Vector3(width, 0.16f, depth), mats.RoofTile, root.transform);
            slope.transform.localRotation = Quaternion.Euler(pitch, 0f, 0f);

            // 瓦垄
            int ridges = Mathf.Max(3, Mathf.RoundToInt(width / 0.42f));
            for (int i = 0; i < ridges; i++)
            {
                float x = -width * 0.5f + width * (i + 0.5f) / ridges;
                GameObject ridge = Cube(
                    $"Tile_{i:00}",
                    new Vector3(x, 0.11f, 0f),
                    new Vector3(0.09f, 0.09f, depth * 0.99f),
                    mats.RoofTile,
                    root.transform);
                ridge.transform.localRotation = Quaternion.Euler(pitch, 0f, 0f);
            }

            // 檐口（前端加厚）
            GameObject fascia = Cube(
                "Fascia",
                new Vector3(0f, -0.10f, depth * 0.5f),
                new Vector3(width * 1.04f, 0.14f, 0.20f),
                mats.WoodDark,
                root.transform);
            fascia.transform.localRotation = Quaternion.Euler(pitch, 0f, 0f);

            // 两端起翘
            for (int side = -1; side <= 1; side += 2)
            {
                GameObject tip = Cube(
                    "Tip",
                    new Vector3(side * width * 0.52f, 0.16f, depth * 0.42f),
                    new Vector3(0.70f, 0.13f, 0.90f),
                    mats.RoofTile,
                    root.transform);
                tip.transform.localRotation = Quaternion.Euler(pitch - 6f, side * 16f, side * -26f);

                Sphere("TipOrnament", new Vector3(side * width * 0.56f, 0.34f, depth * 0.50f), 0.13f, mats.Bronze, root.transform);
            }

            // 斗拱：一排小方块，撑起"层层出挑"的错觉
            int brackets = Mathf.Max(3, Mathf.RoundToInt(width / 0.55f));
            for (int i = 0; i < brackets; i++)
            {
                float x = -width * 0.5f + width * (i + 0.5f) / brackets;
                Cube("Dougong", new Vector3(x, -0.26f, 0f), new Vector3(0.26f, 0.20f, 0.42f), mats.Wood, root.transform);
                Cube("Dougong", new Vector3(x, -0.38f, 0f), new Vector3(0.40f, 0.10f, 0.30f), mats.WoodDark, root.transform);
            }

            GameObject beam = Cube("Beam", new Vector3(0f, -0.46f, 0f), new Vector3(width * 1.02f, 0.14f, 0.22f), mats.Wood, root.transform);
            NoCollider(beam);
            return root;
        }

        // ────────────────────────────────────────────── 石板路

        public static void StonePath(
            Transform parent,
            float fromZ,
            float toZ,
            float width,
            XianNiArtKit.ArtMats mats,
            Material slabA,
            Material slabB,
            float startY = 0.02f)
        {
            float step = 1.15f;
            int rows = Mathf.Max(1, Mathf.RoundToInt(Mathf.Abs(toZ - fromZ) / step));
            int columns = Mathf.Max(1, Mathf.RoundToInt(width / 1.55f));
            float dir = Mathf.Sign(toZ - fromZ);

            for (int row = 0; row < rows; row++)
            {
                for (int column = 0; column < columns; column++)
                {
                    if (Random.value < 0.06f)
                    {
                        continue;
                    }

                    float z = fromZ + dir * (row + 0.5f) * step + Random.Range(-0.06f, 0.06f);
                    float x = (column - (columns - 1) * 0.5f) * 1.55f + Random.Range(-0.04f, 0.04f);

                    // 石板做薄并压进地面，太厚会读成"铺在地上的木板"
                    GameObject slab = Cube(
                        $"Slab_{row:00}_{column:00}",
                        new Vector3(x, startY + Random.Range(-0.008f, 0.008f), z),
                        new Vector3(1.46f, 0.09f, 1.04f),
                        Random.value < 0.5f ? slabA : slabB,
                        parent);
                    slab.transform.localRotation = Quaternion.Euler(0f, Random.Range(-2f, 2f), 0f);
                    NoCollider(slab);
                }
            }
        }

        // ────────────────────────────────────────────── 植被

        /// <summary>
        /// 岩石体块：主块 + 若干错位小块堆叠并各自旋转，
        /// 单个不旋转的立方体看起来就是"纸箱"，堆叠+旋转才有石头感。
        /// </summary>
        public static GameObject RockCluster(Transform parent, Vector3 position, float size, Material material, int blocks = 3)
        {
            GameObject root = new GameObject("RockCluster");
            root.transform.SetParent(parent, false);
            root.transform.localPosition = position;

            GameObject baseBlock = Cube(
                "Rock_Base",
                Vector3.zero,
                new Vector3(size, size * Random.Range(0.55f, 0.85f), size * Random.Range(0.8f, 1.15f)),
                material,
                root.transform);
            baseBlock.transform.localRotation = Quaternion.Euler(
                Random.Range(-6f, 6f),
                Random.Range(0f, 360f),
                Random.Range(-6f, 6f));

            for (int i = 0; i < blocks; i++)
            {
                float scale = size * Random.Range(0.35f, 0.62f);
                GameObject block = Cube(
                    "Rock_Chip",
                    new Vector3(
                        Random.Range(-size * 0.35f, size * 0.35f),
                        size * Random.Range(0.18f, 0.42f),
                        Random.Range(-size * 0.32f, size * 0.32f)),
                    new Vector3(scale, scale * Random.Range(0.7f, 1.1f), scale * Random.Range(0.7f, 1.2f)),
                    material,
                    root.transform);
                block.transform.localRotation = Quaternion.Euler(
                    Random.Range(-24f, 24f),
                    Random.Range(0f, 360f),
                    Random.Range(-24f, 24f));
            }

            return root;
        }

        /// <summary>地面斑块：不规则边缘的贴地圆斑，用不同色压出苔痕/土色，破开单一大平面。</summary>
        public static void GroundPatch(Transform parent, Vector3 position, float radius, Material material)
        {
            int variant = Mathf.Abs(Mathf.RoundToInt(position.x * 7f + position.z * 13f)) % 8;

            Mesh mesh = XianNiMeshKit.GetOrCreate(
                "Patch_" + variant,
                () => XianNiMeshKit.Patch(variant * 53 + 3, 1f, 14));

            GameObject patch = MeshObject("GroundPatch", new Vector3(position.x, 0.014f, position.z), mesh, material, parent);
            patch.transform.localRotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 0f);
            // 横向拉扁一点，避免每块都是正圆
            patch.transform.localScale = new Vector3(radius, 1f, radius * Random.Range(0.66f, 0.96f));
            NoCollider(patch);
        }

        /// <summary>
        /// 竹竿：带节的分段竹身，整体向前微弯。
        /// 原来是一根直圆柱，加上顶端几片叶子就成了"电线杆插了几块木板"。
        /// </summary>
        public static void BambooStalk(
            Transform parent,
            Vector3 basePosition,
            float height,
            Material material,
            int seed)
        {
            Mesh mesh = XianNiMeshKit.GetOrCreate(
                "Stalk_" + (seed % 4),
                () => XianNiMeshKit.Stalk(seed % 4 * 61 + 5, 1f, 0.016f, 0.055f, 6, 8));

            GameObject stalk = MeshObject("Bamboo", basePosition, mesh, material, parent);
            stalk.transform.localRotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 0f);
            stalk.transform.localScale = new Vector3(height, height, height);
            NoCollider(stalk);
        }

        public static void BambooLeaves(Transform parent, Vector3 position, float height, Material leaf, int count)
        {
            // 竹叶是细长下垂的，不是平铺的方片：
            // 长度收到 0.2 左右、厚度压到 6 毫米，并统一向下倾斜 25~50 度。
            // 全挤在顶端会让竹子像个扫帚，所以簇心沿上部 45% 分布。
            for (int i = 0; i < count; i++)
            {
                float clusterT = Random.Range(0.55f, 1f);
                Vector3 clusterCenter = position + new Vector3(
                    Random.Range(-0.42f, 0.42f),
                    height * 2f * clusterT,
                    Random.Range(-0.42f, 0.42f));

                int blades = Random.Range(9, 14);
                for (int b = 0; b < blades; b++)
                {
                    Vector3 offset = clusterCenter + new Vector3(
                        Random.Range(-0.26f, 0.26f),
                        Random.Range(-0.16f, 0.10f),
                        Random.Range(-0.26f, 0.26f));

                    GameObject blade = Cube(
                        "Leaf",
                        offset,
                        new Vector3(Random.Range(0.22f, 0.40f), 0.007f, Random.Range(0.040f, 0.072f)),
                        leaf,
                        parent);

                    // X 轴负角 = 叶尖下垂，这是竹叶和"木片"最直观的区别
                    blade.transform.localRotation = Quaternion.Euler(
                        Random.Range(-52f, -22f),
                        Random.Range(0f, 360f),
                        Random.Range(-18f, 18f));
                    NoCollider(blade);
                }
            }
        }

        /// <summary>
        /// 草丛：几片向外弯出去的窄叶。
        /// 原来用细长 Cube，是竖着的小棍子，远看只有亮绿色噪点；
        /// 草的关键是"弯"和"收尖"，直立方块做不出来。
        /// </summary>
        public static void GrassTuft(Transform parent, Vector3 position, Material grass, int blades = 5)
        {
            int seed = Mathf.Abs(Mathf.RoundToInt(position.x * 31f + position.z * 17f));

            for (int i = 0; i < blades; i++)
            {
                float height = Random.Range(0.32f, 0.66f);
                float width = Random.Range(0.055f, 0.090f);
                float bend = Random.Range(0.12f, 0.32f);

                Mesh mesh = XianNiMeshKit.GetOrCreate(
                    "Blade_" + (seed % 5),
                    () => XianNiMeshKit.GrassBlade(1f, 0.09f, 0.32f, 4));

                GameObject blade = MeshObject(
                    "Grass",
                    position + new Vector3(Random.Range(-0.13f, 0.13f), 0f, Random.Range(-0.13f, 0.13f)),
                    mesh,
                    grass,
                    parent);

                blade.transform.localRotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 0f);
                // 网格高 1，靠缩放给出实际叶高与叶宽
                blade.transform.localScale = new Vector3(width / 0.09f, height, height);
                NoCollider(blade);
            }
        }

        /// <summary>
        /// 远景山峦：一圈真正有起伏的低模山体，填住地平线。
        ///
        /// 原来用 Cube 叠，从任何角度看都是长方体，配合雾就成了一排灰色集装箱——
        /// 这是整个场景最刺眼的一处。现在换成程序化山体网格：底宽顶尖、
        /// 环间半径随机、峰顶偏移，轮廓不规则，越远越高，被雾吞成青灰色剪影。
        /// </summary>
        public static void DistantHills(
            Transform parent,
            Material material,
            int count,
            float radiusMin,
            float radiusMax,
            float heightMin,
            float heightMax,
            float centerZ = 0f)
        {
            for (int i = 0; i < count; i++)
            {
                float angle = i * Mathf.PI * 2f / count + Random.Range(-0.16f, 0.16f);
                float radius = Random.Range(radiusMin, radiusMax);
                float height = Random.Range(heightMin, heightMax);

                // 山脚半径压着高度走，避免又宽又矮的"土坡"和又细又高的"柱子"
                float foot = Mathf.Min(height * Random.Range(0.95f, 1.7f), radius * 0.40f);

                Vector3 position = new Vector3(
                    Mathf.Sin(angle) * radius,
                    -1.6f,
                    Mathf.Cos(angle) * radius + centerZ);

                int variant = i % 6;
                Mesh mesh = XianNiMeshKit.GetOrCreate(
                    "Hill_" + variant,
                    () => XianNiMeshKit.Ridge(variant * 37 + 11, 1f, 1f, 11, 5));

                GameObject hill = MeshObject("Hill", position, mesh, material, parent);
                hill.transform.localRotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 0f);
                // 网格是单位尺寸，用缩放出实际的脚宽与峰高
                hill.transform.localScale = new Vector3(foot, height, foot * Random.Range(0.85f, 1.2f));
                NoCollider(hill);
            }
        }

        // ────────────────────────────────────────────── 粒子

        public static Material EnsureParticleMaterial()
        {
            string path = XianNiArtKit.MaterialFolder + "/M_ParticleSoft.mat";
            Material existing = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (existing != null)
            {
                return existing;
            }

            Shader shader = Shader.Find("Sprites/Default") ?? Shader.Find("Universal Render Pipeline/Unlit");
            Material material = new Material(shader) { name = "M_ParticleSoft" };
            material.SetTexture("_MainTex", XianNiArtKit.SoftCircle());
            material.SetColor("_Color", Color.white);
            AssetDatabase.CreateAsset(material, path);
            return material;
        }

        /// <summary>贴地雾团：慢速漂移，生命周期内淡入淡出。</summary>
        public static void Mist(Transform parent, Vector3 center, Vector3 size, Color color, int maxParticles = 40)
        {
            GameObject go = new GameObject("Mist");
            go.transform.SetParent(parent, false);
            go.transform.localPosition = center;

            ParticleSystem system = go.AddComponent<ParticleSystem>();

            ParticleSystem.MainModule main = system.main;
            main.loop = true;
            main.prewarm = true;
            main.simulationSpace = ParticleSystemSimulationSpace.World;
            main.maxParticles = maxParticles;
            main.startLifetime = new ParticleSystem.MinMaxCurve(14f, 22f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(0.06f, 0.22f);
            main.startSize = new ParticleSystem.MinMaxCurve(7f, 16f);
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            main.startColor = color;

            ParticleSystem.EmissionModule emission = system.emission;
            emission.rateOverTime = maxParticles / 16f;

            ParticleSystem.ShapeModule shape = system.shape;
            shape.shapeType = ParticleSystemShapeType.Box;
            shape.scale = size;

            ParticleSystem.VelocityOverLifetimeModule velocity = system.velocityOverLifetime;
            velocity.enabled = true;
            velocity.space = ParticleSystemSimulationSpace.World;
            velocity.x = new ParticleSystem.MinMaxCurve(-0.18f, 0.18f);
            velocity.y = new ParticleSystem.MinMaxCurve(-0.02f, 0.05f);
            velocity.z = new ParticleSystem.MinMaxCurve(-0.18f, 0.18f);

            ParticleSystem.ColorOverLifetimeModule fade = system.colorOverLifetime;
            fade.enabled = true;
            Gradient gradient = new Gradient();
            gradient.SetKeys(
                new[]
                {
                    new GradientColorKey(Color.white, 0f),
                    new GradientColorKey(Color.white, 1f)
                },
                new[]
                {
                    new GradientAlphaKey(0f, 0f),
                    new GradientAlphaKey(1f, 0.25f),
                    new GradientAlphaKey(1f, 0.7f),
                    new GradientAlphaKey(0f, 1f)
                });
            fade.color = new ParticleSystem.MinMaxGradient(gradient);

            ParticleSystem.SizeOverLifetimeModule sizeOverLifetime = system.sizeOverLifetime;
            sizeOverLifetime.enabled = true;
            sizeOverLifetime.size = new ParticleSystem.MinMaxCurve(
                1f,
                new AnimationCurve(
                    new Keyframe(0f, 0.6f),
                    new Keyframe(0.5f, 1f),
                    new Keyframe(1f, 0.8f)));

            ParticleSystemRenderer renderer = go.GetComponent<ParticleSystemRenderer>();
            renderer.renderMode = ParticleSystemRenderMode.Billboard;
            renderer.sharedMaterial = EnsureParticleMaterial();
            renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            renderer.receiveShadows = false;
        }

        /// <summary>
        /// 环状阵纹：在 XY 平面生成一圈小段，调用方按需旋转（放平就是地面阵纹，
        /// 竖直就是传送门门框）。返回根节点，方便调用方再调姿态。
        /// </summary>
        public static GameObject Clear(
            Transform parent,
            string name,
            Vector3 position,
            Vector3 scale,
            Material material,
            int segments = 40)
        {
            GameObject root = new GameObject(name);
            root.transform.SetParent(parent, false);
            root.transform.localPosition = position;

            const float radius = 2.6f;
            float segmentLength = 2f * Mathf.PI * radius / segments * 0.9f;

            for (int i = 0; i < segments; i++)
            {
                float angle = i * Mathf.PI * 2f / segments;
                GameObject segment = Cube(
                    $"Seg_{i:00}",
                    new Vector3(Mathf.Sin(angle) * radius, Mathf.Cos(angle) * radius, 0f),
                    new Vector3(0.14f, segmentLength, 0.14f),
                    material,
                    root.transform);
                segment.transform.localRotation = Quaternion.Euler(0f, 0f, -angle * Mathf.Rad2Deg);
                NoCollider(segment);
            }

            root.transform.localScale = scale;
            return root;
        }
    }
}
