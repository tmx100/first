using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 网文式的「系统提示」面板：半透明玄底、双描边、四角刻线、标题居中、
    /// 正文逐字显形、底部一行进度。伴生兽开口时，走的就是这个框。
    ///
    /// 为什么用 IMGUI 而不是 Canvas + TMP：
    /// 项目里只有 LiberationSans 和 Inter，都没有中文字形，TMP 会整篇显示成方框。
    /// IMGUI 吃的是 Unity 内置动态字体，缺字形时会回退到系统字体，中文能出。
    /// 等真机阶段换成带 CJK 的 TMP 字体资产时，只需要替换 DrawPanel 这一处。
    ///
    /// 静态入口 + DontDestroyOnLoad：过传送阵时场景里的对象全清，
    /// 提示框必须自己活着，否则每次切场景都要重新找引用。
    /// </summary>
    [DefaultExecutionOrder(200)]
    public class XianNiSystemNotice : MonoBehaviour
    {
        private const float PanelWidth = 560f;
        private const float AppearSeconds = 0.18f;
        private const float FadeSeconds = 0.45f;
        private const float CharSeconds = 0.026f;

        private static XianNiSystemNotice instance;

        private static string title = "天机";
        private static string body = string.Empty;
        private static string footer = string.Empty;
        private static float holdSeconds = 6f;

        private float age;
        private float bodyAge;
        private int revealed;

        // 折行结果跟 title/body/footer 一样是"这一条提示的内容"，所以是静态的
        private static string bodyWrapped;

        private GUIStyle panelStyle;
        private GUIStyle titleStyle;
        private GUIStyle bodyStyle;
        private GUIStyle footerStyle;
        private Texture2D panelTexture;
        private bool stylesReady;

        public static bool IsShowing => instance != null && instance.age < instance.TotalSeconds;

        /// <summary>当前这条已经显示了多久。AI 回来的答案靠它判断还值不值得替换。</summary>
        public static float Age => instance == null ? float.MaxValue : instance.age;

        private float TotalSeconds => AppearSeconds + body.Length * CharSeconds + holdSeconds;

        /// <summary>弹一条系统提示。重复调用会直接顶掉上一条，不排队——
        /// 玩家已经走到下一步了，还把上一条念完只会让人等。</summary>
        public static void Show(string noticeTitle, string noticeBody, string noticeFooter = null, float hold = 6f)
        {
            Ensure();
            title = string.IsNullOrEmpty(noticeTitle) ? "天机" : noticeTitle;
            body = noticeBody ?? string.Empty;
            footer = noticeFooter ?? string.Empty;
            holdSeconds = hold;
            bodyWrapped = null;
            instance.age = 0f;
            instance.bodyAge = 0f;
            instance.revealed = 0;
            instance.enabled = true;
        }

        public static void Hide()
        {
            if (instance != null)
            {
                instance.age = instance.TotalSeconds;
            }
        }

        /// <summary>
        /// 只换字，不重新淡入。
        ///
        /// Show 会把 age 归零，于是整块面板从透明重新浮上来一次——
        /// 用在"改口"上就是闪一下，玩家会以为出了个新提示。
        /// 这里把已有的可见进度留着，只替换文字内容。
        /// </summary>
        public static void Replace(string noticeTitle, string noticeBody, string noticeFooter = null, float hold = 8f)
        {
            Ensure();

            float keep = Mathf.Max(instance.age, AppearSeconds);

            title = string.IsNullOrEmpty(noticeTitle) ? "天机" : noticeTitle;
            body = noticeBody ?? string.Empty;
            holdSeconds = hold;
            bodyWrapped = null;

            // footer 传 null 是"沿用现在这条"，不是"清空"。
            // 改口时那行方位（"正南 · 约 8 米"）是从上一句带过来的，
            // 换掉就等于玩家问完"在哪"，答案的最后半句消失了。
            if (noticeFooter != null)
            {
                footer = noticeFooter;
            }

            instance.age = keep;
            instance.bodyAge = body.Length * CharSeconds + 1f;
            instance.revealed = int.MaxValue;
            instance.enabled = true;
        }

        private static void Ensure()
        {
            if (instance != null)
            {
                return;
            }

            GameObject host = new GameObject("XianNiSystemNotice");
            DontDestroyOnLoad(host);
            instance = host.AddComponent<XianNiSystemNotice>();
        }

        private void Awake()
        {
            if (instance != null && instance != this)
            {
                Destroy(gameObject);
                return;
            }

            instance = this;
            enabled = false;
        }

        private void Update()
        {
            age += Time.unscaledDeltaTime;
            bodyAge += Time.unscaledDeltaTime;

            // 不给上限：正文折行后长度和原文对不上，截断交给 OnGUI 那边做
            revealed = Mathf.Max(0, Mathf.FloorToInt(bodyAge / CharSeconds));

            if (age >= TotalSeconds)
            {
                enabled = false;
            }
        }

        private void OnGUI()
        {
            if (age >= TotalSeconds)
            {
                return;
            }

            EnsureStyles();

            float alpha = Fade();
            if (alpha <= 0.001f)
            {
                return;
            }

            // 出现时从下方 14px 滑入，配合透明度，读起来像"浮上来"而不是"闪现"
            float slide = Mathf.Lerp(14f, 0f, Mathf.Clamp01(age / AppearSeconds));
            float pad = 22f;
            float textWidth = PanelWidth - pad * 2f;

            // 折行只算一次。每帧对每个字调用一次 CalcSize 太浪费，
            // 而正文在这条提示的生命周期里不会变。
            if (bodyWrapped == null)
            {
                bodyWrapped = WrapForWidth(bodyStyle, body, textWidth);
            }

            float bodyHeight = bodyStyle.CalcHeight(new GUIContent(bodyWrapped), textWidth);
            float panelHeight = 56f + bodyHeight + (string.IsNullOrEmpty(footer) ? 16f : 40f);

            Rect panel = new Rect(
                (Screen.width - PanelWidth) * 0.5f,
                Screen.height * 0.30f + slide,
                PanelWidth,
                panelHeight);

            Color accent = new Color(0.55f, 0.86f, 0.95f, alpha);

            DrawGlowBorder(panel, accent, alpha);

            GUI.color = new Color(1f, 1f, 1f, alpha);
            GUI.DrawTexture(panel, panelTexture);
            GUI.color = Color.white;

            // 双描边：外圈亮、内圈暗，中间留 3px 空隙，低多边形场景里也有"法器边框"的味道
            DrawHollowRect(Outset(panel, 1f), new Color(accent.r, accent.g, accent.b, alpha * 0.95f), 1.2f);
            DrawHollowRect(Inset(panel, 3f), new Color(accent.r, accent.g, accent.b, alpha * 0.35f), 1f);
            DrawCornerTicks(panel, accent, alpha);

            // 标题
            GUI.Label(new Rect(panel.x, panel.y + 10f, PanelWidth, 26f), "◈  " + title + "  ◈", titleStyle);

            // 标题下的分隔线，两端收细，模仿卷轴的上下轴
            float ruleY = panel.y + 42f;
            DrawHollowRect(new Rect(panel.x + 40f, ruleY, PanelWidth - 80f, 1f),
                new Color(accent.r, accent.g, accent.b, alpha * 0.45f), 1f);

            // 正文：只画已显形的部分，未显形的用同宽空格占位，避免逐字时行数跳动
            int shownCount = Mathf.Clamp(revealed, 0, bodyWrapped.Length);
            string shown = bodyWrapped.Substring(0, shownCount)
                + new string(' ', Mathf.Max(0, bodyWrapped.Length - shownCount) / 3);
            GUI.Label(new Rect(panel.x + pad, panel.y + 56f, textWidth, bodyHeight), shown, bodyStyle);

            if (!string.IsNullOrEmpty(footer))
            {
                GUI.Label(new Rect(panel.x, panel.yMax - 34f, PanelWidth, 24f), footer, footerStyle);
            }
        }

        /// <summary>
        /// 按像素宽度折行，并且不让标点落在行首。
        ///
        /// IMGUI 自带的 wordWrap 对中文是按字硬断的：断在"灵脉"和"如今"之间时，
        /// 那个逗号就被甩到下一行开头——中文排版里最扎眼的一种错。
        /// 这里自己量一遍宽度，该折的时候先看下一个字是不是标点，
        /// 是就把上一个字一起挪下去，让它俩作伴。
        /// </summary>
        private static string WrapForWidth(GUIStyle style, string text, float width)
        {
            if (string.IsNullOrEmpty(text) || width <= 0f)
            {
                return text ?? string.Empty;
            }

            var sb = new System.Text.StringBuilder(text.Length + 8);
            float lineWidth = 0f;

            for (int i = 0; i < text.Length; i++)
            {
                char c = text[i];

                if (c == '\n')
                {
                    sb.Append(c);
                    lineWidth = 0f;
                    continue;
                }

                float w = style.CalcSize(new GUIContent(c.ToString())).x;

                if (lineWidth + w > width && lineWidth > 0f)
                {
                    if (IsTrailingPunct(c) && sb.Length > 0 && sb[sb.Length - 1] != '\n')
                    {
                        // 避头：把上一字连同标点一起挪到下一行
                        char prev = sb[sb.Length - 1];
                        sb.Length--;
                        sb.Append('\n').Append(prev);
                        lineWidth = style.CalcSize(new GUIContent(prev.ToString())).x;
                    }
                    else
                    {
                        sb.Append('\n');
                        lineWidth = 0f;
                    }
                }

                sb.Append(c);
                lineWidth += w;
            }

            return sb.ToString();
        }

        /// <summary>不能出现在行首的标点。</summary>
        private static bool IsTrailingPunct(char c)
        {
            switch (c)
            {
                case '，':
                case '。':
                case '、':
                case '；':
                case '：':
                case '？':
                case '！':
                case '）':
                case '」':
                case '』':
                case ',':
                case '.':
                case ';':
                case ':':
                case '?':
                case '!':
                    return true;
                default:
                    return false;
            }
        }

        private float Fade()
        {
            float appear = Mathf.Clamp01(age / AppearSeconds);
            float remaining = TotalSeconds - age;
            float disappear = Mathf.Clamp01(remaining / FadeSeconds);
            return Mathf.Min(appear, disappear);
        }

        private void DrawGlowBorder(Rect rect, Color accent, float alpha)
        {
            // 三层递减透明度的描边，模拟外发光；真辉光要靠后处理，这里够读
            for (int i = 3; i >= 1; i--)
            {
                float spread = i * 3f;
                DrawHollowRect(
                    Outset(rect, spread),
                    new Color(accent.r, accent.g, accent.b, alpha * 0.07f * (4 - i)),
                    spread);
            }
        }

        private void DrawCornerTicks(Rect rect, Color accent, float alpha)
        {
            const float length = 15f;
            const float thickness = 2f;
            Color color = new Color(accent.r, accent.g, accent.b, alpha);

            Rect[] ticks =
            {
                new Rect(rect.x - 3f, rect.y - 3f, length, thickness),
                new Rect(rect.x - 3f, rect.y - 3f, thickness, length),
                new Rect(rect.xMax - length + 3f, rect.y - 3f, length, thickness),
                new Rect(rect.xMax + 3f - thickness, rect.y - 3f, thickness, length),
                new Rect(rect.x - 3f, rect.yMax - thickness + 3f, length, thickness),
                new Rect(rect.x - 3f, rect.yMax - length + 3f, thickness, length),
                new Rect(rect.xMax - length + 3f, rect.yMax - thickness + 3f, length, thickness),
                new Rect(rect.xMax + 3f - thickness, rect.yMax - length + 3f, thickness, length),
            };

            foreach (Rect tick in ticks)
            {
                DrawHollowRect(tick, color, 0f);
            }
        }

        private static void DrawHollowRect(Rect rect, Color color, float thickness)
        {
            Color previous = GUI.color;
            GUI.color = color;
            if (thickness <= 0f)
            {
                GUI.DrawTexture(rect, Texture2D.whiteTexture);
                GUI.color = previous;
                return;
            }

            GUI.DrawTexture(new Rect(rect.x, rect.y, rect.width, thickness), Texture2D.whiteTexture);
            GUI.DrawTexture(new Rect(rect.x, rect.yMax - thickness, rect.width, thickness), Texture2D.whiteTexture);
            GUI.DrawTexture(new Rect(rect.x, rect.y, thickness, rect.height), Texture2D.whiteTexture);
            GUI.DrawTexture(new Rect(rect.xMax - thickness, rect.y, thickness, rect.height), Texture2D.whiteTexture);
            GUI.color = previous;
        }

        private static Rect Outset(Rect rect, float amount)
        {
            return new Rect(rect.x - amount, rect.y - amount, rect.width + amount * 2f, rect.height + amount * 2f);
        }

        private static Rect Inset(Rect rect, float amount)
        {
            return new Rect(rect.x + amount, rect.y + amount, rect.width - amount * 2f, rect.height - amount * 2f);
        }

        private void EnsureStyles()
        {
            if (stylesReady)
            {
                return;
            }

            stylesReady = true;

            panelTexture = new Texture2D(1, 1, TextureFormat.RGBA32, false);
            panelTexture.SetPixel(0, 0, new Color(0.035f, 0.055f, 0.07f, 0.88f));
            panelTexture.Apply();

            panelStyle = new GUIStyle();

            // 优先楷体，读起来才有古意；取不到就顺序回退到黑体/思源，
            // 都取不到时 CreateDynamicFontFromOSFont 会返回内置字体，中文仍可显示。
            Font font = null;
            try
            {
                font = Font.CreateDynamicFontFromOSFont(
                    new[] { "KaiTi", "STKaiti", "Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Droid Sans Fallback" },
                    20);
            }
            catch (System.Exception)
            {
                font = null;
            }

            titleStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 19,
                alignment = TextAnchor.MiddleCenter,
                richText = false,
            };
            titleStyle.normal.textColor = new Color(0.62f, 0.90f, 0.98f);

            bodyStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 17,
                wordWrap = true,
                richText = false,
                alignment = TextAnchor.UpperLeft,
            };
            bodyStyle.normal.textColor = new Color(0.95f, 0.97f, 0.96f);
            bodyStyle.padding = new RectOffset(0, 0, 0, 0);

            footerStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 14,
                alignment = TextAnchor.MiddleCenter,
            };
            footerStyle.normal.textColor = new Color(0.55f, 0.80f, 0.88f, 0.85f);

            if (font != null)
            {
                titleStyle.font = font;
                bodyStyle.font = font;
                footerStyle.font = font;
            }
        }
    }
}
