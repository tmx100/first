using UnityEngine;
using UnityEngine.Rendering;

namespace XianNi
{
    /// <summary>
    /// 每个场景的入口配置：场景 ID、显示名、环境主题。
    /// 第三个场景后续改成“血星”时，只需要把 theme 改成 BloodStar 并替换环境资产。
    /// 天空盒 / 主光 / 环境光都按主题统一驱动，换主题不用逐个物体调。
    /// </summary>
    public class XianNiSceneBootstrap : MonoBehaviour
    {
        public string sceneId = XianNiScenes.MountainGate;
        public string displayName = "恒岳派山门";
        public XianNiTheme theme = XianNiTheme.MountainGate;

        [Header("可选覆盖")]
        public Material skyboxOverride;

        private void Start()
        {
            ApplyTheme();

            if (XianNiGameManager.Instance != null)
            {
                XianNiGameManager.Instance.SetCurrentScene(sceneId);
            }

            // 目标表按场景切换。必须在进场时切，晚了第一帧的 HUD 会显示上一个场景的目标。
            XianNiGoal.EnterScene(sceneId);

            // 开场由伴生兽报一句。山门有专门的引子文案，其余场景直接念当前目标。
            if (sceneId == XianNiScenes.MountainGate)
            {
                XianNiCompanionVoice.Emit("guide.enter_scene");
            }
            else
            {
                XianNiSystemNotice.Show("天 机", XianNiGoal.Current.Text, displayName, 5f);
            }
        }

        [ContextMenu("应用主题")]
        public void ApplyTheme()
        {
            // 雾：远景靠雾收边，避免看到地图边界
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogColor = XianNiThemeColors.Fog(theme);
            RenderSettings.fogDensity = XianNiThemeColors.FogDensity(theme);

            // 天空
            if (skyboxOverride != null)
            {
                RenderSettings.skybox = skyboxOverride;
            }

            // 环境光用三色（天顶/地平线/地面），比单色 Flat 有体积感。
            // 环境光压暗一点、地面反弹色降低，避免整场发灰发绿、失去主光的明暗关系。
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = XianNiThemeColors.SkyTop(theme) * 0.85f;
            RenderSettings.ambientEquatorColor = Color.Lerp(
                XianNiThemeColors.SkyHorizon(theme),
                XianNiThemeColors.SkyTop(theme),
                0.35f) * 0.55f;
            RenderSettings.ambientGroundColor = XianNiThemeColors.Fog(theme) * 0.22f;
            RenderSettings.ambientIntensity = 0.95f;

            // 主光按主题走
            Light sun = RenderSettings.sun;
            if (sun == null)
            {
                Light[] lights = FindObjectsOfType<Light>();
                foreach (Light candidate in lights)
                {
                    if (candidate.type == LightType.Directional)
                    {
                        sun = candidate;
                        break;
                    }
                }

                RenderSettings.sun = sun;
            }

            if (sun != null)
            {
                sun.color = XianNiThemeColors.SunColor(theme);
                sun.intensity = XianNiThemeColors.SunIntensity(theme);
                sun.transform.rotation = Quaternion.Euler(XianNiThemeColors.SunEuler(theme));
            }

            Camera cam = Camera.main;
            if (cam != null)
            {
                cam.clearFlags = skyboxOverride != null ? CameraClearFlags.Skybox : CameraClearFlags.SolidColor;
                cam.backgroundColor = XianNiThemeColors.Fog(theme);
            }

            DynamicGI.UpdateEnvironment();
        }

        private void OnValidate()
        {
            if (string.IsNullOrEmpty(sceneId))
            {
                sceneId = gameObject.scene.name;
            }
        }
    }
}
