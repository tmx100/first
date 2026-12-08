using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 垂直切片中的三个场景 + 后续血星主题。
    /// 场景名必须与 Build Settings 中的文件名一致。
    /// </summary>
    public static class XianNiScenes
    {
        public const string MountainGate = "01_MountainGate";
        public const string SwordTomb = "02_SwordTomb";
        public const string DevilSea = "03_DevilSea";
    }

    public enum XianNiTheme
    {
        MountainGate,
        SwordTomb,
        DevilSea,
        BloodStar
    }

    public static class XianNiThemeColors
    {
        public static Color Fog(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return new Color(0.62f, 0.72f, 0.68f);
                case XianNiTheme.SwordTomb: return new Color(0.18f, 0.28f, 0.42f);
                case XianNiTheme.DevilSea: return new Color(0.30f, 0.08f, 0.09f);
                case XianNiTheme.BloodStar: return new Color(0.16f, 0.03f, 0.04f);
                default: return Color.gray;
            }
        }

        public static float FogDensity(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return 0.0042f;
                case XianNiTheme.SwordTomb: return 0.012f;
                case XianNiTheme.DevilSea: return 0.018f;
                case XianNiTheme.BloodStar: return 0.026f;
                default: return 0.01f;
            }
        }

        public static Color Ambient(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return new Color(0.55f, 0.62f, 0.58f);
                case XianNiTheme.SwordTomb: return new Color(0.20f, 0.28f, 0.40f);
                case XianNiTheme.DevilSea: return new Color(0.35f, 0.12f, 0.12f);
                case XianNiTheme.BloodStar: return new Color(0.22f, 0.05f, 0.06f);
                default: return Color.gray;
            }
        }

        /// <summary>天顶色（高空）。</summary>
        public static Color SkyTop(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return new Color(0.30f, 0.47f, 0.62f);
                case XianNiTheme.SwordTomb: return new Color(0.05f, 0.09f, 0.18f);
                case XianNiTheme.DevilSea: return new Color(0.14f, 0.02f, 0.03f);
                case XianNiTheme.BloodStar: return new Color(0.08f, 0.01f, 0.02f);
                default: return new Color(0.3f, 0.4f, 0.5f);
            }
        }

        /// <summary>地平线色（贴近雾色，保证远景和天空接得住）。</summary>
        public static Color SkyHorizon(XianNiTheme theme)
        {
            Color fog = Fog(theme);
            return new Color(fog.r * 1.06f, fog.g * 1.02f, fog.b * 0.98f);
        }

        /// <summary>主光（日/月）颜色。</summary>
        public static Color SunColor(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return new Color(1f, 0.93f, 0.80f);
                case XianNiTheme.SwordTomb: return new Color(0.70f, 0.82f, 1f);
                case XianNiTheme.DevilSea: return new Color(1f, 0.48f, 0.38f);
                case XianNiTheme.BloodStar: return new Color(1f, 0.30f, 0.22f);
                default: return Color.white;
            }
        }

        /// <summary>主光强度。夜/异境压暗，靠点光源和自发光撑起层次。</summary>
        public static float SunIntensity(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return 1.5f;
                case XianNiTheme.SwordTomb: return 0.5f;
                case XianNiTheme.DevilSea: return 0.65f;
                case XianNiTheme.BloodStar: return 0.45f;
                default: return 1f;
            }
        }

        /// <summary>主光朝向（欧拉角）。</summary>
        public static Vector3 SunEuler(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return new Vector3(38f, -34f, 0f);
                case XianNiTheme.SwordTomb: return new Vector3(58f, 24f, 0f);
                case XianNiTheme.DevilSea: return new Vector3(12f, -8f, 0f);
                case XianNiTheme.BloodStar: return new Vector3(8f, 16f, 0f);
                default: return new Vector3(45f, -30f, 0f);
            }
        }

        /// <summary>氛围灯（点光源）颜色，用于石灯笼/阵纹。</summary>
        public static Color LanternColor(XianNiTheme theme)
        {
            switch (theme)
            {
                case XianNiTheme.MountainGate: return new Color(1f, 0.72f, 0.38f);
                case XianNiTheme.SwordTomb: return new Color(0.45f, 0.85f, 1f);
                case XianNiTheme.DevilSea: return new Color(1f, 0.42f, 0.28f);
                case XianNiTheme.BloodStar: return new Color(1f, 0.25f, 0.20f);
                default: return new Color(1f, 0.7f, 0.4f);
            }
        }
    }
}
