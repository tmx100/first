using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using XianNi;

namespace XianNi.EditorTools
{
    /// <summary>
    /// 美术强化工具箱：程序化贴图、国风材质、天空盒、后处理。
    /// 全部走程序化生成，不依赖外部美术资源，保证工程 clone 下来就能一键重建。
    /// </summary>
    public static class XianNiArtKit
    {
        public const string ArtRoot = "Assets/_XianNi/Art";
        public const string TextureFolder = ArtRoot + "/Textures";
        public const string MaterialFolder = ArtRoot + "/Materials";
        public const string SkyFolder = ArtRoot + "/Sky";
        public const string PostFolder = ArtRoot + "/PostFx";

        public class ArtMats
        {
            public Material Wood;
            public Material WoodDark;
            public Material RoofTile;
            public Material Paper;
            public Material ClothRed;
            public Material ClothGold;
            public Material Jade;
            public Material Rock;
            public Material Moss;
            public Material Steel;
            public Material Bronze;
            public Material Rune;
            public Material Bricks;
            public Material Leaf;
            public Material Hill;
            public Material Paving;
            public Material PavingDark;
        }

        // ────────────────────────────────────────────── 贴图

        /// <summary>水面波纹法线图：几组不同方向的正弦叠加，避免出现明显重复条纹。</summary>
        public static Texture2D RippleNormal()
        {
            const string path = TextureFolder + "/T_RippleNormal.asset";
            EnsureFolder(TextureFolder);

            Texture2D existing = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            if (existing != null)
            {
                return existing;
            }

            const int size = 256;
            float[,] height = new float[size, size];

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float u = x / (float)size;
                    float v = y / (float)size;

                    float h = 0f;
                    h += Mathf.Sin((u * 6.0f + v * 2.0f) * Mathf.PI * 2f) * 0.50f;
                    h += Mathf.Sin((u * -3.0f + v * 5.0f) * Mathf.PI * 2f) * 0.32f;
                    h += Mathf.Sin((u * 9.0f - v * 7.0f) * Mathf.PI * 2f) * 0.18f;
                    h += Mathf.PerlinNoise(u * 4f, v * 4f) * 0.22f;

                    height[x, y] = h;
                }
            }

            Texture2D texture = HeightToNormal(height, size, 2.4f, "T_RippleNormal");
            AssetDatabase.CreateAsset(texture, path);
            return texture;
        }

        /// <summary>岩石/石板用的微凹凸法线图，把平涂块面打碎。</summary>
        public static Texture2D StoneNormal()
        {
            const string path = TextureFolder + "/T_StoneNormal.asset";
            EnsureFolder(TextureFolder);

            Texture2D existing = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            if (existing != null)
            {
                return existing;
            }

            const int size = 256;
            float[,] height = new float[size, size];

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float u = x / (float)size;
                    float v = y / (float)size;

                    float h = Mathf.PerlinNoise(u * 7f, v * 7f) * 0.6f;
                    h += Mathf.PerlinNoise(u * 19f + 3.7f, v * 19f + 1.3f) * 0.3f;
                    h += Mathf.PerlinNoise(u * 41f + 8.1f, v * 41f + 5.5f) * 0.1f;

                    height[x, y] = h;
                }
            }

            Texture2D texture = HeightToNormal(height, size, 1.1f, "T_StoneNormal");
            AssetDatabase.CreateAsset(texture, path);
            return texture;
        }

        /// <summary>粒子用的柔和圆点。</summary>
        public static Texture2D SoftCircle()
        {
            const string path = TextureFolder + "/T_SoftCircle.asset";
            EnsureFolder(TextureFolder);

            Texture2D existing = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            if (existing != null)
            {
                return existing;
            }

            const int size = 64;
            Texture2D texture = new Texture2D(size, size, TextureFormat.RGBA32, false);
            texture.name = "T_SoftCircle";

            float half = size * 0.5f;
            Color[] pixels = new Color[size * size];

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float dx = (x - half) / half;
                    float dy = (y - half) / half;
                    float distance = Mathf.Sqrt(dx * dx + dy * dy);
                    float alpha = Mathf.Clamp01(1f - distance);
                    alpha = alpha * alpha * (3f - 2f * alpha);
                    pixels[y * size + x] = new Color(1f, 1f, 1f, alpha);
                }
            }

            texture.SetPixels(pixels);
            texture.Apply();
            AssetDatabase.CreateAsset(texture, path);
            return texture;
        }

        private static Texture2D HeightToNormal(float[,] height, int size, float strength, string name)
        {
            Texture2D texture = new Texture2D(size, size, TextureFormat.RGBA32, true)
            {
                name = name,
                wrapMode = TextureWrapMode.Repeat,
                filterMode = FilterMode.Bilinear
            };

            Color[] pixels = new Color[size * size];

            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    int xl = (x - 1 + size) % size;
                    int xr = (x + 1) % size;
                    int yd = (y - 1 + size) % size;
                    int yu = (y + 1) % size;

                    float dx = (height[xr, y] - height[xl, y]) * strength;
                    float dy = (height[x, yu] - height[x, yd]) * strength;

                    Vector3 normal = new Vector3(-dx, -dy, 1f).normalized;
                    pixels[y * size + x] = new Color(
                        normal.x * 0.5f + 0.5f,
                        normal.y * 0.5f + 0.5f,
                        normal.z * 0.5f + 0.5f,
                        1f);
                }
            }

            texture.SetPixels(pixels);
            texture.Apply();
            return texture;
        }

        // ────────────────────────────────────────────── 材质

        public static ArtMats EnsureMaterials()
        {
            EnsureFolder(ArtRoot);
            EnsureFolder(MaterialFolder);

            Texture2D stoneNormal = StoneNormal();

            return new ArtMats
            {
                Wood = MakeMaterial("M_Wood", new Color(0.285f, 0.192f, 0.129f), Color.black, 0f, 0.22f, null, 1f),
                WoodDark = MakeMaterial("M_WoodDark", new Color(0.155f, 0.108f, 0.078f), Color.black, 0f, 0.18f, null, 1f),
                RoofTile = MakeMaterial("M_RoofTile", new Color(0.165f, 0.192f, 0.225f), Color.black, 0.1f, 0.38f, stoneNormal, 2f),
                Paper = MakeMaterial("M_LanternPaper", new Color(1f, 0.84f, 0.58f), new Color(1f, 0.55f, 0.20f) * 0.85f, 0f, 0.5f, null, 1f),
                ClothRed = MakeMaterial("M_ClothRed", new Color(0.52f, 0.11f, 0.10f), Color.black, 0f, 0.10f, null, 1f),
                ClothGold = MakeMaterial("M_ClothGold", new Color(0.76f, 0.60f, 0.26f), new Color(0.10f, 0.06f, 0.01f), 0.35f, 0.55f, null, 1f),
                Jade = MakeMaterial("M_Jade", new Color(0.28f, 0.62f, 0.52f), new Color(0.04f, 0.16f, 0.13f), 0f, 0.82f, null, 1f),
                Rock = MakeMaterial("M_Rock", new Color(0.255f, 0.265f, 0.255f), Color.black, 0f, 0.14f, stoneNormal, 3f),
                Moss = MakeMaterial("M_Moss", new Color(0.205f, 0.325f, 0.165f), Color.black, 0f, 0.08f, null, 1f),
                Steel = MakeMaterial("M_Steel", new Color(0.74f, 0.78f, 0.83f), Color.black, 0.92f, 0.82f, null, 1f),
                Bronze = MakeMaterial("M_Bronze", new Color(0.55f, 0.42f, 0.20f), new Color(0.04f, 0.03f, 0.01f), 0.82f, 0.62f, null, 1f),
                Rune = MakeMaterial("M_Rune", new Color(0.10f, 0.42f, 0.62f), new Color(0.30f, 0.85f, 1f) * 1.35f, 0f, 0.6f, null, 1f),
                Bricks = MakeMaterial("M_Bricks", new Color(0.34f, 0.335f, 0.305f), Color.black, 0f, 0.14f, stoneNormal, 4f),
                Leaf = MakeMaterial("M_Leaf", new Color(0.212f, 0.385f, 0.168f), Color.black, 0f, 0.24f, null, 1f),
                Hill = MakeMaterial("M_Hill", new Color(0.152f, 0.232f, 0.238f), Color.black, 0f, 0.06f, stoneNormal, 8f),
                Paving = MakeMaterial("M_Paving", new Color(0.505f, 0.495f, 0.458f), Color.black, 0f, 0.20f, stoneNormal, 2.2f),
                PavingDark = MakeMaterial("M_PavingDark", new Color(0.432f, 0.425f, 0.392f), Color.black, 0f, 0.18f, stoneNormal, 2.6f)
            };
        }

        public static Material MakeMaterial(
            string name,
            Color color,
            Color emission,
            float metallic,
            float smoothness,
            Texture2D normal,
            float normalTiling)
        {
            string path = $"{MaterialFolder}/{name}.mat";
            Shader shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");

            Material material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (material == null)
            {
                material = new Material(shader) { name = name };
                AssetDatabase.CreateAsset(material, path);
            }
            else
            {
                material.shader = shader;
            }

            if (material.HasProperty("_BaseColor"))
            {
                material.SetColor("_BaseColor", color);
            }
            else
            {
                material.color = color;
            }

            if (material.HasProperty("_Metallic"))
            {
                material.SetFloat("_Metallic", metallic);
            }

            if (material.HasProperty("_Smoothness"))
            {
                material.SetFloat("_Smoothness", smoothness);
            }

            if (normal != null && material.HasProperty("_BumpMap"))
            {
                material.SetTexture("_BumpMap", normal);
                material.SetFloat("_BumpScale", 1f);
                material.SetTextureScale("_BumpMap", new Vector2(normalTiling, normalTiling));
                material.EnableKeyword("_NORMALMAP");
            }

            if (emission.maxColorComponent > 0.001f)
            {
                material.EnableKeyword("_EMISSION");
                if (material.HasProperty("_EmissionColor"))
                {
                    material.SetColor("_EmissionColor", emission);
                }

                material.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
            }

            EditorUtility.SetDirty(material);
            return material;
        }

        // ────────────────────────────────────────────── 天空盒

        public static Material EnsureSkybox(XianNiTheme theme)
        {
            EnsureFolder(SkyFolder);

            string path = $"{SkyFolder}/SKY_{theme}.mat";
            Shader shader = Shader.Find("Skybox/Procedural");
            if (shader == null)
            {
                Debug.LogWarning("[XianNi] 找不到 Skybox/Procedural，跳过天空盒生成。");
                return null;
            }

            Material skybox = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (skybox == null)
            {
                skybox = new Material(shader) { name = $"SKY_{theme}" };
                AssetDatabase.CreateAsset(skybox, path);
            }
            else
            {
                skybox.shader = shader;
            }

            Color top = XianNiThemeColors.SkyTop(theme);
            Color horizon = XianNiThemeColors.SkyHorizon(theme);

            // Procedural 天空盒用 _SkyTint × 大气厚度来出颜色，这里反推一个接近天顶色的 tint。
            Color tint = Color.Lerp(horizon, top, 0.75f);
            skybox.SetColor("_SkyTint", tint);
            skybox.SetColor("_GroundColor", XianNiThemeColors.Fog(theme) * 0.55f);
            skybox.SetFloat("_Exposure", theme == XianNiTheme.MountainGate ? 1.15f : 0.75f);
            skybox.SetFloat("_AtmosphereThickness", theme == XianNiTheme.MountainGate ? 1.05f : 0.55f);
            skybox.SetFloat("_SunSize", 0.045f);
            skybox.SetFloat("_SunSizeConvergence", 4f);
            skybox.SetFloat("_SunDisk", 2f);

            EditorUtility.SetDirty(skybox);
            return skybox;
        }

        // ────────────────────────────────────────────── 后处理

        public static VolumeProfile EnsurePostProfile(XianNiTheme theme)
        {
            EnsureFolder(PostFolder);

            string path = $"{PostFolder}/PP_{theme}.asset";
            VolumeProfile existing = AssetDatabase.LoadAssetAtPath<VolumeProfile>(path);
            if (existing != null)
            {
                return existing;
            }

            VolumeProfile profile = ScriptableObject.CreateInstance<VolumeProfile>();
            profile.name = $"PP_{theme}";
            AssetDatabase.CreateAsset(profile, path);

            // ACES 色调映射：高光滚降更自然，国风偏灰的石头不会一片死白
            Tonemapping tonemapping = profile.Add<Tonemapping>(true);
            tonemapping.mode.Override(TonemappingMode.ACES);
            AssetDatabase.AddObjectToAsset(tonemapping, profile);

            ColorAdjustments color = profile.Add<ColorAdjustments>(true);
            color.postExposure.Override(theme == XianNiTheme.MountainGate ? 0.12f : 0.32f);
            color.contrast.Override(14f);
            color.saturation.Override(theme == XianNiTheme.MountainGate ? 6f : 2f);
            AssetDatabase.AddObjectToAsset(color, profile);

            WhiteBalance balance = profile.Add<WhiteBalance>(true);
            balance.temperature.Override(theme == XianNiTheme.MountainGate ? 6f : -12f);
            balance.tint.Override(theme == XianNiTheme.DevilSea ? 8f : 0f);
            AssetDatabase.AddObjectToAsset(balance, profile);

            // 移动端 Bloom 关掉高质量滤波，省一大截带宽
            Bloom bloom = profile.Add<Bloom>(true);
            bloom.threshold.Override(1.0f);
            bloom.intensity.Override(theme == XianNiTheme.MountainGate ? 0.45f : 0.9f);
            bloom.scatter.Override(0.72f);
            bloom.highQualityFiltering.Override(false);
            AssetDatabase.AddObjectToAsset(bloom, profile);

            // VR 里暗角要克制，否则边缘不舒服
            Vignette vignette = profile.Add<Vignette>(true);
            vignette.intensity.Override(0.22f);
            vignette.smoothness.Override(0.55f);
            AssetDatabase.AddObjectToAsset(vignette, profile);

            EditorUtility.SetDirty(profile);
            return profile;
        }

        public static void AddPostVolume(Transform parent, VolumeProfile profile, int priority = 0)
        {
            if (profile == null)
            {
                return;
            }

            GameObject go = new GameObject("PostFX_Volume");
            go.transform.SetParent(parent, false);

            Volume volume = go.AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = priority;
            volume.weight = 1f;
            volume.sharedProfile = profile;
        }

        /// <summary>把主相机切成后处理通路，并压一点 URP 的阴影预算，兼顾移动端。</summary>
        public static void ConfigureCameraAndQuality()
        {
            Camera cam = Camera.main;
            if (cam != null)
            {
                UniversalAdditionalCameraData data = cam.GetUniversalAdditionalCameraData();
                if (data != null)
                {
                    data.renderPostProcessing = true;
                    data.antialiasing = AntialiasingMode.None;
                }
            }

            UniversalRenderPipelineAsset urp = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            if (urp != null)
            {
                if (urp.shadowDistance < 40f)
                {
                    urp.shadowDistance = 42f;
                }

                if (urp.shadowCascadeCount > 2)
                {
                    urp.shadowCascadeCount = 2;
                }

                if (urp.supportsHDR == false)
                {
                    urp.supportsHDR = true;
                }

                EditorUtility.SetDirty(urp);
            }
        }

        // ────────────────────────────────────────────── 工具

        public static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path))
            {
                return;
            }

            string parent = System.IO.Path.GetDirectoryName(path)?.Replace('\\', '/');
            string leaf = System.IO.Path.GetFileName(path);

            if (!string.IsNullOrEmpty(parent))
            {
                EnsureFolder(parent);
            }

            AssetDatabase.CreateFolder(parent, leaf);
        }
    }
}
