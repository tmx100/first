using UnityEngine;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace XianNi
{
    /// <summary>
    /// 向伴生兽提问的输入框。按 T 打开，回车送出，Esc 收起。
    ///
    /// 为什么是输入框而不是"预设问题菜单"：
    /// 预设菜单会把"问答"退化成"选单"，玩家问两次就发现只有那几个答案。
    /// 真要能问答，就得让它接得住自由输入——接不住的那部分，
    /// 由资料库诚实地回答"不知道"，而不是把玩家塞进几个按钮里。
    ///
    /// 打字期间 XianNiXRInput.Suspend 置位，否则 T/W/A/S/D 会同时驱动角色。
    /// </summary>
    [DefaultExecutionOrder(210)]
    public class XianNiAskBox : MonoBehaviour
    {
        private const string FieldName = "XianNiAskField";
        private const float PanelWidth = 620f;
        private const float PanelHeight = 108f;

        private static XianNiAskBox instance;

        private bool open;
        private bool needsFocus;
        private string draft = string.Empty;

        private GUIStyle hintStyle;
        private GUIStyle fieldStyle;
        private GUIStyle buttonLabelStyle;
        private Texture2D panelTexture;
        private bool stylesReady;

        public static bool IsOpen => instance != null && instance.open;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Bootstrap()
        {
            Ensure();
        }

        private static void Ensure()
        {
            if (instance != null)
            {
                return;
            }

            GameObject host = new GameObject("XianNiAskBox");
            DontDestroyOnLoad(host);
            instance = host.AddComponent<XianNiAskBox>();
        }

        private void Awake()
        {
            if (instance != null && instance != this)
            {
                Destroy(gameObject);
                return;
            }

            instance = this;
        }

        private void Update()
        {
#if ENABLE_INPUT_SYSTEM
            Keyboard keyboard = Keyboard.current;
            if (keyboard == null)
            {
                return;
            }

            if (!open && keyboard.tKey.wasPressedThisFrame)
            {
                Open();
                return;
            }

            if (open && keyboard.escapeKey.wasPressedThisFrame)
            {
                Close();
            }
#endif
        }

        /// <summary>
        /// 打开问答框。灵兽被点中时从这里进——
        /// 玩家点的是那个东西，不是键盘上的某个键，所以入口必须能被外部调用。
        /// </summary>
        public static void Open()
        {
            Ensure();
            if (instance == null || instance.open)
            {
                return;
            }

            instance.open = true;
            instance.draft = string.Empty;
            instance.needsFocus = true;
            XianNiXRInput.Suspend = true;

            // 系统框还挂着的话先收掉，两个框叠在一起没法读
            XianNiSystemNotice.Hide();
        }

        public static void Close()
        {
            if (instance == null)
            {
                return;
            }

            instance.open = false;
            instance.draft = string.Empty;
            XianNiXRInput.Suspend = false;

            // 不在这里调 GUI.FocusControl：它只能在 OnGUI 里用，
            // 从 Update 或外部调用会刷一条 "can only be called from inside OnGUI"。
            // 关闭后 OnGUI 直接 return，控件不再绘制，焦点自然就没了。
        }

        private void Submit()
        {
            string question = draft == null ? string.Empty : draft.Trim();
            if (question.Length == 0)
            {
                // 空着按回车就把框关掉，玩家只会觉得"按了没反应"。
                // 留着框，让它继续等输入。
                Debug.Log("[仙逆] 问答框：内容为空，未提交");
                return;
            }

            Debug.Log("[仙逆] 问答框送出：" + question);
            Close();

            XianNiCodexEntry entry = XianNiCompanionVoice.Answer(question);

            // 命中的条目若挂着场景对象，顺手让伴生兽指过去。
            // 玩家问"灵石在哪"，答案里本来就该带着方向。
            if (entry != null && !string.IsNullOrEmpty(entry.TargetName))
            {
                Transform target = GameObject.Find(entry.TargetName)?.transform;
                XianNiCompanionGuide.PointAt(target);
            }
        }

        private void OnGUI()
        {
            if (!open)
            {
                return;
            }

            EnsureStyles();

            // 回车必须**先于** TextField 处理。
            // 单行 GUI.TextField 在按下 Return 时会自己吃掉这个事件（用于结束编辑），
            // 把它放在 TextField 之后检查，Event.current 早就不是 KeyDown 了——
            // 表现就是"打了字、按回车、什么都没发生"。
            Event e = Event.current;
            if (e != null && e.type == EventType.KeyDown && IsSubmitKey(e))
            {
                Debug.Log("[仙逆] 问答框收到回车，提交「" + (draft ?? string.Empty) + "」");
                e.Use();
                Submit();
                return;
            }

            Rect panel = new Rect(
                (Screen.width - PanelWidth) * 0.5f,
                Screen.height - PanelHeight - 56f,
                PanelWidth,
                PanelHeight);

            Color accent = new Color(0.55f, 0.86f, 0.95f, 1f);

            // 外发光 + 玄底，和系统框同一套视觉，免得像两个不同的产品
            for (int i = 3; i >= 1; i--)
            {
                float spread = i * 3f;
                DrawHollowRect(
                    new Rect(panel.x - spread, panel.y - spread, panel.width + spread * 2f, panel.height + spread * 2f),
                    new Color(accent.r, accent.g, accent.b, 0.07f * (4 - i)),
                    spread);
            }

            GUI.DrawTexture(panel, panelTexture);
            DrawHollowRect(panel, new Color(accent.r, accent.g, accent.b, 0.95f), 1.2f);
            DrawHollowRect(new Rect(panel.x + 3f, panel.y + 3f, panel.width - 6f, panel.height - 6f),
                new Color(accent.r, accent.g, accent.b, 0.30f), 1f);

            GUI.Label(new Rect(panel.x, panel.y + 10f, panel.width, 22f),
                "问它一句　·　回车送出　·　Esc 收起", hintStyle);

            const float buttonWidth = 76f;
            const float gap = 12f;

            Rect field = new Rect(
                panel.x + 22f,
                panel.y + 38f,
                panel.width - 44f - buttonWidth - gap,
                44f);

            GUI.SetNextControlName(FieldName);
            draft = GUI.TextField(field, draft ?? string.Empty, 120, fieldStyle);

            // 焦点必须在本帧画完控件之后设置，否则下一次重绘会被清掉
            if (needsFocus)
            {
                GUI.FocusControl(FieldName);
                needsFocus = false;
            }

            // 送出一个可见按钮。回车是主路径，但中文输入法会把第一下回车
            // 用来上屏候选词——那一下被 IME 拿走，玩家就会觉得"按了没反应"。
            // 有个能点的按钮，至少不会卡死在这。
            //
            // 这里不用 GUI.Button：它要走 ControlID 的状态机，和同一帧里
            // TextField 的焦点打架，稳定地抛 NullReferenceException
            // （GUI.DoControl 里，堆栈干净得看不出是自己写的）。自绘反而更稳。
            Rect button = new Rect(
                panel.x + panel.width - 22f - buttonWidth,
                panel.y + 38f,
                buttonWidth,
                44f);

            bool overButton = button.Contains(Event.current.mousePosition);

            GUI.color = overButton
                ? new Color(0.18f, 0.34f, 0.40f, 1f)
                : new Color(0.09f, 0.17f, 0.21f, 1f);
            GUI.DrawTexture(button, panelTexture);
            GUI.color = Color.white;

            DrawHollowRect(button, new Color(accent.r, accent.g, accent.b, overButton ? 0.95f : 0.55f), 1.2f);
            GUI.Label(button, "送出", buttonLabelStyle);

            if (Event.current.type == EventType.MouseUp && overButton)
            {
                Event.current.Use();
                Submit();
                return;
            }

            // 点按钮会让输入框失焦，下一帧再抢回来
            if (Event.current.type == EventType.MouseUp && field.Contains(Event.current.mousePosition))
            {
                needsFocus = true;
            }
        }

        /// <summary>
        /// 判定这一下键盘事件是不是"送出"。
        /// 除 keyCode 还要看 character：部分键盘布局与输入法把回车只送成字符。
        /// </summary>
        private static bool IsSubmitKey(Event e)
        {
            if (e.keyCode == KeyCode.Return || e.keyCode == KeyCode.KeypadEnter)
            {
                return true;
            }

            return e.character == '\n' || e.character == '\r';
        }

        private void EnsureStyles()
        {
            if (stylesReady)
            {
                return;
            }

            stylesReady = true;

            panelTexture = new Texture2D(1, 1, TextureFormat.RGBA32, false);
            panelTexture.SetPixel(0, 0, new Color(0.035f, 0.055f, 0.07f, 0.92f));
            panelTexture.Apply();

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

            hintStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 14,
                alignment = TextAnchor.MiddleCenter,
            };
            hintStyle.normal.textColor = new Color(0.55f, 0.80f, 0.88f, 0.85f);

            fieldStyle = new GUIStyle(GUI.skin.textField)
            {
                fontSize = 19,
                alignment = TextAnchor.MiddleLeft,
                padding = new RectOffset(12, 12, 8, 8),
            };
            fieldStyle.normal.textColor = new Color(0.95f, 0.97f, 0.96f);
            fieldStyle.focused.textColor = new Color(1f, 1f, 1f);

            // 基于 hintStyle 派生而不是基于 GUI.skin.label：
            // skin 的默认字体没有中文字形，用动态字体回退也不稳，
            // 而 hintStyle 已经挂上了确认能出中文的那个字体。
            buttonLabelStyle = new GUIStyle(hintStyle)
            {
                fontSize = 17,
                alignment = TextAnchor.MiddleCenter,
            };
            buttonLabelStyle.normal.textColor = new Color(0.72f, 0.94f, 1f);

            if (font != null)
            {
                hintStyle.font = font;
                fieldStyle.font = font;
                buttonLabelStyle.font = font;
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
    }
}
