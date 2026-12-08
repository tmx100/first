using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 伴生兽的"嘴"——第一阶段是本地文案表。
    ///
    /// 所有提示都从这里出去，接上后端之后只需要把 Pick() 换成一次请求，
    /// 调用方（拾取、剑台、传送阵）一行都不用改。
    ///
    /// 每条意图备了三句，靠轮换避免同一句话连着说三遍。
    /// 原文案刻意不超过 24 字：VR 里一行字太长，玩家的眼睛会自己跑掉。
    /// </summary>
    public static class XianNiCompanionVoice
    {
        private static readonly System.Collections.Generic.Dictionary<string, string[]> Lines =
            new System.Collections.Generic.Dictionary<string, string[]>
            {
                {
                    "guide.enter_scene", new[]
                    {
                        "三枚灵石散在山门各处，替我寻回来。不明白就点我。",
                        "阵纹枯了，得先找回三枚灵石。",
                        "山门还在，阵纹已冷。灵石散落，去拾。",
                    }
                },
                {
                    "guide.stone_found", new[]
                    {
                        "这一枚归位了。",
                        "灵石认主。还差几枚。",
                        "好，收着。",
                    }
                },
                {
                    "guide.all_stones", new[]
                    {
                        "三枚齐了。去剑台，把它们嵌进去。",
                        "够数了。剑台在神道右侧，去补它的空位。",
                    }
                },
                {
                    "guide.mount_ready", new[]
                    {
                        "剑台上的石位还空着。",
                        "站近些，把灵石按进去。",
                    }
                },
                {
                    "guide.mount_awake", new[]
                    {
                        "剑台醒了。阵纹已亮，随我入阵。",
                        "四石归位，阵纹重开。",
                    }
                },
                {
                    "guide.portal_locked", new[]
                    {
                        "阵纹还没亮。剑台缺灵石。",
                        "这么进去只会送命。先去剑台。",
                    }
                },
                {
                    "guide.stuck", new[]
                    {
                        "往北走，台阶尽头是牌坊。",
                        "别在这耗着。目标还没动。",
                    }
                },
            };

        private static readonly System.Collections.Generic.Dictionary<string, int> Cursor =
            new System.Collections.Generic.Dictionary<string, int>();

        // ── 答不上来时的说法 ─────────────────────────────────────────
        //
        // 早先这里只有一句"这个我不知道"。改掉的理由不是难听，是它会**杀掉提问**：
        // 玩家连问三句撞两次墙，就不会再问了，这个模块也就废了。
        //
        // 现在按"问题离得多远"分三档，语气不同，但都守住同一条底线：
        // 不编具体的地名、数字、人名、器物、承诺。含糊可以，具体不行。
        // 一个只记得模糊影子的灵识，说"记不真切"是诚实的；说"往东三里有个洞府"才是骗人。

        /// <summary>问的是方外之物——它本来就不该懂，坦言听不懂，比装懂好。</summary>
        private static readonly string[] OutOfWorldLines =
        {
            "你说的这些，我瞧不见，也摸不着。",
            "方外的话，灵识听不懂。",
            "这词我不认得。山里的旧事我倒记得些。",
            "我不通那个。你若问这山门，我还能说两句。",
            "你说的不在我能瞧的地方。",
        };

        /// <summary>世界之内、但册子上没有——年头久了，只剩影子。</summary>
        private static readonly string[] TooFarLines =
        {
            "年头太久了，我记不真切。",
            "这一段我糊着，说不准。",
            "只听人提过一嘴，不敢乱讲。",
            "册子上缺了这一页。",
            "我记得个影子，细节早散了。",
            "先把手头的事做完，往后再问。",
        };

        /// <summary>涉及天机、他人命数——知道，但不能说透。</summary>
        private static readonly string[] SensitiveLines =
        {
            "有些事说不得。说了，你这一趟就白走了。",
            "这一层我瞧见了，却不能讲。",
            "天机这东西，不是我不肯说。",
            "再往下问，我也只能含糊。",
            "该你知道的时候，自然知道。",
        };

        private static int outOfWorldCursor;
        private static int tooFarCursor;
        private static int sensitiveCursor;

        /// <summary>打招呼、道谢、骂人这类不算"问题"，不该得到"记不真切"。</summary>
        private static readonly string[] GreetingLines =
        {
            "我在。你问便是。",
            "灵识一直在，只是你没瞧见。",
            "不必客套，问正事。",
        };

        /// <summary>连中文都没有的输入——它不是问句，是误触或乱敲。</summary>
        private static readonly string[] JabberLines =
        {
            "这串符号我一个也不认得。",
            "你说的这是哪一门的字？",
        };

        /// <summary>
        /// 打招呼的词。刻意不收"嗯""哦""啊"这类单字语气词——
        /// 收了之后"这地方好大啊"也会被判成寒暄，答一句"我在。你问便是。"，
        /// 玩家会觉得这灵识根本没在听。宁可漏判，不要错判。
        /// </summary>
        private static readonly string[] GreetingWords =
        {
            "你好", "您好", "在吗", "在不在", "谢谢", "多谢", "辛苦了",
            "再见", "拜拜", "嗨", "哈喽",
        };

        private static int greetingCursor;
        private static int jabberCursor;

        /// <summary>方外的词。命中说明玩家问的根本不是这个世界的东西。</summary>
        private static readonly string[] OutOfWorldWords =
        {
            "模型", "AI", "ai", "人工智能", "程序", "代码", "电脑", "手机", "网络", "联网",
            "多少钱", "价格", "收费", "免费", "开发", "公司", "服务器", "接口", "引擎",
            "天气", "几点", "日期", "新闻", "股票", "现实", "版本", "更新",
        };

        /// <summary>
        /// 指向真相与命数的词。这一档要留住话头，不能顺口答。
        ///
        /// 原先收了"会死"，结果连"这地方会不会死"也被判成问天机，
        /// 而那句其实只是想问安不安全，本该由凶险那条直答。
        /// 收窄成"我会死"这类真在问命的说法。
        /// </summary>
        private static readonly string[] SensitiveWords =
        {
            "真相", "秘密", "结局", "最后会", "我会死", "死期", "谁杀", "凶手", "身份",
            "前世", "命运", "预言", "天机", "阴谋", "幕后", "我是谁", "为什么是我",
        };

        /// <summary>
        /// 回答玩家的一句话。命中资料库就说话，没命中就直说不知道。
        ///
        /// 返回命中的条目，调用方据此决定要不要顺手指路——
        /// 玩家问"灵石在哪"，答案里本来就该带着方向，而不是等他自己再问一遍。
        /// 返回 null 表示没答上。
        /// </summary>
        public static XianNiCodexEntry Answer(string question)
        {
            if (string.IsNullOrWhiteSpace(question))
            {
                return null;
            }

            // 先判"这压根不是在问这方天地的事"，再进检索。
            //
            // 顺序很要紧。早先这一步放在检索失败之后，于是"今天天气怎么样"
            // 因为沾了个"气"字被灵气那条捞走，"会不会死"被丹药那条捞走——
            // 检索一旦有分就不会再走模糊档，方外的话就答得一本正经。
            // 方外的话不该进检索，这是漏斗的第一道，不是兜底。
            string gateKind = KindOf(question);
            if (gateKind == KindJabber || gateKind == KindOutOfWorld || gateKind == KindGreeting)
            {
                string gateLine = PickVague(question, out string gate);
                XianNiSystemNotice.Show("天 机", gateLine, null, 6f);
                Debug.Log("[仙逆] 问：" + question + " → 不经检索 · " + gate);

                if (WorthAsking(gate) && XianNiCompanionAi.HasKey)
                {
                    XianNiCompanionAi.AskOpen(question, null);
                }

                return null;
            }

            XianNiCodexEntry entry = XianNiCodex.Search(question, out float score);
            if (entry == null)
            {
                // 差一点也算有线索。先给一次"约莫"，别让玩家连撞两次墙就再不开口。
                XianNiCodexEntry weak = XianNiCodex.SearchWeak(question, out float weakScore);
                if (weak != null)
                {
                    return AnswerWeak(question, weak, weakScore);
                }

                // 没检索到，不等于"不知道"。按问题离这方天地多远，换一种说法带过。
                string line = PickVague(question, out string kind);
                XianNiSystemNotice.Show("天 机", line, null, 6f);
                Debug.Log("[仙逆] 问：" + question + " → 未命中（最高分 " + score.ToString("F0")
                    + "），模糊作答 · " + kind);

                // 本地那句已经上屏，先保证有字可读。要更像人话，再让模型绕一层。
                // 这一路它手里没有事实，所以提示词比有据可依时写得更死——
                // 有据可依时它只需要改写，无据可依时它才有可能开始编。
                if (WorthAsking(kind) && XianNiCompanionAi.HasKey)
                {
                    XianNiCompanionAi.AskOpen(question, null);
                }

                return null;
            }

            Debug.Log("[仙逆] 问：" + question + " → " + entry.Id + "（" + score.ToString("F0") + " 分）");

            // 「眼下」这条答的是状态，不是典故。现取一遍目标，比任何措辞都准，
            // 也不必劳模型——它手里只有一句静态短答，说出来必然是"一步一步来"。
            if (entry.Id == "next_step")
            {
                XianNiSystemNotice.Show("眼下", XianNiGoal.Summary(), FooterLine(), 8f);
                return entry;
            }

            // 直接说条目里的事实，不让任何模型碰这一层。
            // 接后端时这里换成一个请求，但 hasAnswer 的判定仍然在本地——
            // 网络超时就退回这句，玩家不会对着空气等。
            string body = XianNiCodex.Compose(entry);

            // 答案里带上方向。玩家问"灵石在哪"，只给一句"散落在山门各处"
            // 等于没答——他下一秒还是会自己满地转。
            string footer = FooterLine();
            string where = XianNiCompanionGuide.Describe(XianNiCompanionGuide.ResolveTarget(entry.TargetName));
            if (!string.IsNullOrEmpty(where))
            {
                footer = where + "　·　" + footer;
            }

            XianNiSystemNotice.Show(entry.Name, body, footer, 8f);

            // 本地答案先落地。AI 只是把同一件事换个更自然的说法，
            // 万一超时或者没 key，玩家也不会对着空气等——
            // 他身上已经有一句能读的话了。
            if (XianNiCompanionAi.HasKey)
            {
                var candidates = XianNiCodex.SearchTop(question, 3);
                if (candidates.Count == 0)
                {
                    candidates.Add(entry);
                }

                XianNiCompanionAi.Ask(question, entry.Name, candidates, null);
            }

            return entry;
        }

        /// <summary>
        /// 弱命中：分数不够直答，但明显沾着边。
        ///
        /// 分寸在"给一句，不给一段"。这时算法自己也只有五六成把握，
        /// 说得越具体，错了越像真的；所以只摘 Short 那半句，明说细的记不清。
        /// 这一档存在的意义是别让玩家撞墙，不是多答对一题。
        /// </summary>
        private static XianNiCodexEntry AnswerWeak(string question, XianNiCodexEntry entry, float score)
        {
            Debug.Log("[仙逆] 问：" + question + " → ~" + entry.Id + "（" + score.ToString("F0")
                + " 分，弱命中）");

            if (entry.IsLocked)
            {
                XianNiSystemNotice.Show(entry.Name, entry.LockedLine, FooterLine(), 6f);
                return entry;
            }

            string body = "约莫是" + TrimDot(entry.Short) + "\n别的我说不真。";
            XianNiSystemNotice.Show(entry.Name, body, FooterLine(), 7f);

            if (XianNiCompanionAi.HasKey)
            {
                XianNiCompanionAi.Ask(question, entry.Name, new[] { entry }, null);
            }

            return entry;
        }

        private static string TrimDot(string text)
        {
            if (string.IsNullOrEmpty(text))
            {
                return string.Empty;
            }

            return text.TrimEnd('。', '.', '，', ',', '；', ';');
        }

        /// <summary>
        /// 未命中时挑一句。分三档不是为了变化，是为了让"答不上来"也像人话：
        /// 问方外之物该听不懂，问陈年旧事该记不真切，问天机该闭口——
        /// 三种回避混成一句"我不知道"，玩家一听就知道是个假人。
        /// </summary>
        // 分档名。这些字符串会被日志、Answer 里的判断共用，散着写迟早写错一个。
        private const string KindSensitive = "不可说";
        private const string KindOutOfWorld = "方外";
        private const string KindGreeting = "寒暄";
        private const string KindJabber = "听不懂";
        private const string KindDistant = "记不真切";

        private static string PickVague(string question, out string kind)
        {
            string text = question ?? string.Empty;
            kind = KindOf(text);

            switch (kind)
            {
                case KindSensitive:
                    return Rotate(SensitiveLines, ref sensitiveCursor);
                case KindOutOfWorld:
                    return Rotate(OutOfWorldLines, ref outOfWorldCursor);
                case KindGreeting:
                    return Rotate(GreetingLines, ref greetingCursor);
                case KindJabber:
                    return Rotate(JabberLines, ref jabberCursor);
                default:
                    return Rotate(TooFarLines, ref tooFarCursor);
            }
        }

        /// <summary>
        /// 这一档值不值得问一次模型。
        ///
        /// 寒暄和乱码不值得：模型对"你好"变不出比"我在。你问便是。"更好的一句，
        /// 但它一样算 token。玩家反复打招呼的时候，这笔钱花得毫无意义。
        /// 真正需要措辞的是另外三档——那三档每次说法都该不一样。
        /// </summary>
        private static bool WorthAsking(string kind)
        {
            return kind != KindGreeting && kind != KindJabber;
        }

        private static string KindOf(string text)
        {
            if (!HasChinese(text))
            {
                return KindJabber;
            }

            if (MentionsAny(text, GreetingWords))
            {
                return KindGreeting;
            }

            if (MentionsAny(text, SensitiveWords))
            {
                return KindSensitive;
            }

            return MentionsAny(text, OutOfWorldWords) ? KindOutOfWorld : KindDistant;
        }

        /// <summary>
        /// 一个汉字都没有，就不是问句。
        /// 放在最前面判：英文、拼音、乱敲都不该被当成"问了个久远的事"。
        /// </summary>
        private static bool HasChinese(string text)
        {
            for (int i = 0; i < text.Length; i++)
            {
                if (text[i] >= '\u4e00' && text[i] <= '\u9fff')
                {
                    return true;
                }
            }

            return false;
        }

        /// <summary>
        /// 给调试和日志用：只判档，不取词、不推进游标。
        /// 后端将来要复现同一套分档，判定函数就得是纯的。
        /// </summary>
        public static string VagueKindOf(string question)
        {
            return KindOf(question ?? string.Empty);
        }

        private static bool MentionsAny(string text, string[] words)
        {
            for (int i = 0; i < words.Length; i++)
            {
                if (text.IndexOf(words[i], System.StringComparison.Ordinal) >= 0)
                {
                    return true;
                }
            }

            return false;
        }

        private static string Rotate(string[] pool, ref int cursor)
        {
            string line = pool[cursor % pool.Length];
            cursor = (cursor + 1) % pool.Length;
            return line;
        }

        /// <summary>弹出一次系统提示。第二阶段的 AI 台词也从这里进。</summary>
        public static void Emit(string intent)
        {
            string line = Pick(intent);
            if (string.IsNullOrEmpty(line))
            {
                return;
            }

            XianNiSystemNotice.Show("天 机", line, FooterLine(), HoldSeconds(intent));
        }

        /// <summary>直接说一句指定的话，供后端返回的台词使用。</summary>
        public static void EmitLine(string line, string footer = null)
        {
            if (string.IsNullOrEmpty(line))
            {
                return;
            }

            XianNiSystemNotice.Show("天 机", line, footer ?? FooterLine(), 6f);
        }

        private static string Pick(string intent)
        {
            if (!Lines.TryGetValue(intent, out string[] pool) || pool.Length == 0)
            {
                return null;
            }

            Cursor.TryGetValue(intent, out int index);
            Cursor[intent] = (index + 1) % pool.Length;
            return pool[index % pool.Length];
        }

        /// <summary>底部进度行，读者一眼能看出还剩多少。</summary>
        public static string FooterLine()
        {
            if (XianNiProgress.MountAwakened)
            {
                return "传送阵 · 已开";
            }

            return "灵石 " + XianNiProgress.StonesSocketed + " / " + XianNiProgress.RequiredStones
                + "　（身上 " + (XianNiProgress.StonesCollected - XianNiProgress.StonesSocketed) + " 枚）";
        }

        private static float HoldSeconds(string intent)
        {
            switch (intent)
            {
                case "guide.stone_found":
                    return 3.5f;
                case "guide.portal_locked":
                    return 4f;
                default:
                    return 6f;
            }
        }
    }
}
