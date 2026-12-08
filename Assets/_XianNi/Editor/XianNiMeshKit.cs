using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

namespace XianNi.EditorTools
{
    /// <summary>
    /// 程序化低模网格库：山体、草叶、苔痕、竹竿。
    ///
    /// 为什么必须生成网格而不是继续拼方盒：
    /// 远景用 Cube 堆出来的"山"从任何角度看都是长方体，配合雾就成了一排灰色集装箱；
    /// 苔痕用扁 Cube 是硬边矩形，草用细 Cube 是竖直小棍。这三类形体是方盒拼不出来的，
    /// 只能真的造顶点。
    ///
    /// 全部 flat shading（每个三角形独立顶点），刻意保留低多边形硬边，配合国风体块感。
    /// 生成结果保存成 .asset，否则场景保存后会丢失网格引用。
    /// </summary>
    public static class XianNiMeshKit
    {
        private const string MeshFolder = "Assets/_XianNi/Art/Generated/Meshes";

        // ────────────────────────────────────────────── 山体

        /// <summary>
        /// 低模山峦：底宽顶尖，环与环之间半径随机收放，峰顶偏移，轮廓不规则。
        /// radius 是山脚半径，height 是峰高；segments 越少越硬朗（9~13 合适）。
        /// </summary>
        public static Mesh Ridge(int seed, float radius, float height, int segments = 11, int rings = 5)
        {
            var rand = new System.Random(seed);
            var verts = new List<Vector3>();
            var tris = new List<int>();
            var uvs = new List<Vector2>();

            // 每一环：半径按幂次收缩，高度按更陡的幂次上升，形成陡峭山腰
            var ringRadius = new float[rings];
            var ringY = new float[rings];
            for (int r = 0; r < rings; r++)
            {
                float t = r / (float)(rings - 1);
                ringRadius[r] = radius * Mathf.Pow(1f - t, 0.8f);
                ringY[r] = height * Mathf.Pow(t, 1.3f);
            }

            // 每环的角度扰动相位固定下来，避免同一座山各环错开成麻花
            float[] phase = new float[segments];
            for (int s = 0; s < segments; s++)
            {
                phase[s] = (float)rand.NextDouble() * 0.5f;
            }

            var ringPoints = new List<Vector3[]>();
            for (int r = 0; r < rings - 1; r++)
            {
                var pts = new Vector3[segments];
                for (int s = 0; s < segments; s++)
                {
                    float ang = s * Mathf.PI * 2f / segments + phase[s];
                    float jitter = 1f + (float)rand.NextDouble() * 0.34f - 0.17f;
                    float rr = ringRadius[r] * jitter;
                    float yy = ringY[r] + ((float)rand.NextDouble() - 0.5f) * height * 0.05f;
                    pts[s] = new Vector3(Mathf.Cos(ang) * rr, yy, Mathf.Sin(ang) * rr);
                }
                ringPoints.Add(pts);
            }

            Vector3 apex = new Vector3(
                ((float)rand.NextDouble() - 0.5f) * radius * 0.36f,
                height,
                ((float)rand.NextDouble() - 0.5f) * radius * 0.36f);

            // 侧面：环与环之间的四边形拆成两个三角形，各自独立顶点（硬边）
            for (int r = 0; r < rings - 2; r++)
            {
                for (int s = 0; s < segments; s++)
                {
                    int s2 = (s + 1) % segments;
                    Vector3 a = ringPoints[r][s];
                    Vector3 b = ringPoints[r][s2];
                    Vector3 c = ringPoints[r + 1][s];
                    Vector3 d = ringPoints[r + 1][s2];

                    float v0 = r / (float)(rings - 1);
                    float v1 = (r + 1) / (float)(rings - 1);
                    float u0 = s / (float)segments;
                    float u1 = (s + 1) / (float)segments;

                    // (a,c,b) 与 (b,c,d)：法线朝外
                    AddTri(verts, tris, uvs, a, c, b, new Vector2(u0, v0), new Vector2(u0, v1), new Vector2(u1, v0));
                    AddTri(verts, tris, uvs, b, c, d, new Vector2(u1, v0), new Vector2(u0, v1), new Vector2(u1, v1));
                }
            }

            // 顶部收成尖顶
            Vector3[] top = ringPoints[rings - 2];
            for (int s = 0; s < segments; s++)
            {
                int s2 = (s + 1) % segments;
                AddTri(verts, tris, uvs,
                    top[s], apex, top[s2],
                    new Vector2(s / (float)segments, 0.85f), new Vector2(0.5f, 1f), new Vector2((s + 1) / (float)segments, 0.85f));
            }

            Mesh mesh = Build("Hill", verts, tris, uvs);
            return mesh;
        }

        // ────────────────────────────────────────────── 草叶

        /// <summary>
        /// 一簇草叶：从根部向前上方弯出去、逐渐收窄的双面薄带。
        /// 比竖直小方块自然得多——草的关键是"弯"，直立的是棍子。
        /// </summary>
        public static Mesh GrassBlade(float height, float width, float bend, int segments = 4)
        {
            var verts = new List<Vector3>();
            var tris = new List<int>();
            var uvs = new List<Vector2>();

            var left = new Vector3[segments + 1];
            var right = new Vector3[segments + 1];

            for (int i = 0; i <= segments; i++)
            {
                float t = i / (float)segments;
                float y = height * t;
                float z = bend * t * t;                 // 二次曲线向前倾
                float w = Mathf.Lerp(width, width * 0.06f, t);
                left[i] = new Vector3(-w, y, z);
                right[i] = new Vector3(w, y, z);
            }

            for (int i = 0; i < segments; i++)
            {
                float v0 = i / (float)segments;
                float v1 = (i + 1) / (float)segments;

                // 正面
                AddQuad(verts, tris, uvs, left[i], right[i], left[i + 1], right[i + 1], v0, v1);
                // 背面（翻转绕序），免得材质必须双面
                AddQuad(verts, tris, uvs, right[i], left[i], right[i + 1], left[i + 1], v0, v1);
            }

            return Build("GrassBlade", verts, tris, uvs);
        }

        // ────────────────────────────────────────────── 苔痕

        /// <summary>
        /// 不规则圆斑：边缘半径随机起伏的多边形扇面，用来铺苔痕/土色。
        /// 硬边矩形的违和感全在直角上，改成不规则曲线就融进地面了。
        /// </summary>
        public static Mesh Patch(int seed, float radius, int sides = 14)
        {
            var rand = new System.Random(seed);
            var verts = new List<Vector3>();
            var tris = new List<int>();
            var uvs = new List<Vector2>();

            verts.Add(Vector3.zero);
            uvs.Add(new Vector2(0.5f, 0.5f));

            for (int i = 0; i < sides; i++)
            {
                float ang = i * Mathf.PI * 2f / sides;
                float rr = radius * (0.72f + (float)rand.NextDouble() * 0.5f);
                verts.Add(new Vector3(Mathf.Cos(ang) * rr, 0f, Mathf.Sin(ang) * rr));
                uvs.Add(new Vector2(0.5f + Mathf.Cos(ang) * 0.5f, 0.5f + Mathf.Sin(ang) * 0.5f));
            }

            for (int i = 0; i < sides; i++)
            {
                int a = 1 + i;
                int b = 1 + (i + 1) % sides;
                // 朝上：逆时针
                tris.Add(0);
                tris.Add(a);
                tris.Add(b);
            }

            return Build("GroundPatch", verts, tris, uvs);
        }

        // ────────────────────────────────────────────── 竹竿

        /// <summary>
        /// 竹竿：分段圆柱，每段交界处略微鼓出一圈（竹节），整体向前微弯。
        /// 竹子最认得出的特征就是"节"和"细长略带弧度"，直圆柱只会像电线杆。
        /// </summary>
        public static Mesh Stalk(int seed, float height, float radius, float bend, int segments = 6, int nodes = 7)
        {
            var rand = new System.Random(seed);
            var verts = new List<Vector3>();
            var tris = new List<int>();
            var uvs = new List<Vector2>();

            // 节点处的半径：普通处 1.0，节点处 1.22，做出竹节鼓包
            var ringY = new float[nodes + 1];
            var ringR = new float[nodes + 1];
            for (int i = 0; i <= nodes; i++)
            {
                float t = i / (float)nodes;
                ringY[i] = height * t;
                bool atNode = i > 0 && i < nodes;
                ringR[i] = radius * (atNode ? 1.22f : 0.92f) * (1f - t * 0.35f);
            }

            for (int i = 0; i <= nodes; i++)
            {
                float t = i / (float)nodes;
                float cx = bend * t * t;                 // 向前弯曲
                for (int s = 0; s < segments; s++)
                {
                    float ang = s * Mathf.PI * 2f / segments;
                    verts.Add(new Vector3(
                        cx + Mathf.Cos(ang) * ringR[i],
                        ringY[i],
                        Mathf.Sin(ang) * ringR[i]));
                    uvs.Add(new Vector2(s / (float)segments, t));
                }
            }

            for (int i = 0; i < nodes; i++)
            {
                for (int s = 0; s < segments; s++)
                {
                    int s2 = (s + 1) % segments;
                    int a = i * segments + s;
                    int b = i * segments + s2;
                    int c = (i + 1) * segments + s;
                    int d = (i + 1) * segments + s2;

                    tris.Add(a); tris.Add(c); tris.Add(b);
                    tris.Add(b); tris.Add(c); tris.Add(d);
                }
            }

            return Build("BambooStalk", verts, tris, uvs);
        }

        // ────────────────────────────────────────────── 工具

        private static void AddTri(
            List<Vector3> verts, List<int> tris, List<Vector2> uvs,
            Vector3 a, Vector3 b, Vector3 c,
            Vector2 ua, Vector2 ub, Vector2 uc)
        {
            int i = verts.Count;
            verts.Add(a); verts.Add(b); verts.Add(c);
            uvs.Add(ua); uvs.Add(ub); uvs.Add(uc);
            tris.Add(i); tris.Add(i + 1); tris.Add(i + 2);
        }

        private static void AddQuad(
            List<Vector3> verts, List<int> tris, List<Vector2> uvs,
            Vector3 a, Vector3 b, Vector3 c, Vector3 d,
            float v0, float v1)
        {
            int i = verts.Count;
            verts.Add(a); verts.Add(b); verts.Add(c); verts.Add(d);
            uvs.Add(new Vector2(0f, v0));
            uvs.Add(new Vector2(1f, v0));
            uvs.Add(new Vector2(0f, v1));
            uvs.Add(new Vector2(1f, v1));
            tris.Add(i); tris.Add(i + 1); tris.Add(i + 2);
            tris.Add(i + 1); tris.Add(i + 3); tris.Add(i + 2);
        }

        private static Mesh Build(string name, List<Vector3> verts, List<int> tris, List<Vector2> uvs)
        {
            Mesh mesh = new Mesh { name = name };
            mesh.SetVertices(verts);
            mesh.SetTriangles(tris, 0);
            mesh.SetUVs(0, uvs);
            mesh.RecalculateNormals();
            mesh.RecalculateBounds();
            return mesh;
        }

        /// <summary>
        /// 取缓存网格；不存在就生成并写成 .asset。
        /// 名字带上形状参数，改了参数就会生成新资源，不会复用旧网格。
        /// </summary>
        public static Mesh GetOrCreate(string key, System.Func<Mesh> factory)
        {
            EnsureFolder();

            string path = MeshFolder + "/" + key + ".asset";
            Mesh existing = AssetDatabase.LoadAssetAtPath<Mesh>(path);
            if (existing != null)
            {
                return existing;
            }

            Mesh mesh = factory();
            mesh.name = key;
            AssetDatabase.CreateAsset(mesh, path);
            return mesh;
        }

        private static void EnsureFolder()
        {
            if (AssetDatabase.IsValidFolder(MeshFolder))
            {
                return;
            }

            string[] parts = MeshFolder.Split('/');
            string current = parts[0];
            for (int i = 1; i < parts.Length; i++)
            {
                string next = current + "/" + parts[i];
                if (!AssetDatabase.IsValidFolder(next))
                {
                    AssetDatabase.CreateFolder(current, parts[i]);
                }
                current = next;
            }
        }
    }
}
