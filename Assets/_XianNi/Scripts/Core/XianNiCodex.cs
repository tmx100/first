using System.Collections.Generic;
using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 资料库里的一条。刻意不是一段长文本，而是"一个实体"：
    /// 名字、别名、一句话短答、若干条硬事实。
    ///
    /// 为什么这么切：玩家问的是"剑台是干什么的"，不是"请介绍山门场景"。
    /// 按实体建条目，检索才能落在具体的锚点上，模型拿到的也就不是
    /// 一坨散文，而是三五行可以照说的事实——它没法发挥，也就不会编。
    /// </summary>
    public sealed class XianNiCodexEntry
    {
        /// <summary>唯一 id，同时是后端 target 白名单的键。</summary>
        public readonly string Id;

        /// <summary>正式名，回答时用它做主语。</summary>
        public readonly string Name;

        /// <summary>玩家可能用的各种叫法。检索主要靠这张表。</summary>
        public readonly string[] Aliases;

        /// <summary>一句话短答。VR 里超过 30 字就读不完了。</summary>
        public readonly string Short;

        /// <summary>硬事实。给模型当唯一事实来源，也用于拼长答。</summary>
        public readonly string[] Facts;

        /// <summary>检索兜底用的零散关键词。</summary>
        public readonly string[] Keywords;

        /// <summary>场景内的对象名。有它就能顺手指路，没有就只说话。</summary>
        public readonly string TargetName;

        /// <summary>未解锁时的说法。null 表示一开始就能问。</summary>
        public readonly string LockedLine;

        public XianNiCodexEntry(
            string id,
            string name,
            string[] aliases,
            string shortLine,
            string[] facts,
            string[] keywords = null,
            string targetName = null,
            string lockedLine = null)
        {
            Id = id;
            Name = name;
            Aliases = aliases ?? new string[0];
            Short = shortLine;
            Facts = facts ?? new string[0];
            Keywords = keywords ?? new string[0];
            TargetName = targetName;
            LockedLine = lockedLine;
        }

        public bool IsLocked
        {
            get
            {
                if (LockedLine == null)
                {
                    return false;
                }

                // 目前只有一种门禁：剑台没醒，后面的路都不通。
                return !XianNiProgress.MountAwakened;
            }
        }

        private string corpus;

        /// <summary>
        /// 这条条目全部的字的合集，供二元组覆盖打分用。懒加载，改一次算一次。
        ///
        /// 为什么不只搜别名：玩家问的是"这石头放上去有啥用"，
        /// 别名表里只有"灵石"，整串匹配必然落空；可"石头""放""用"
        /// 这些字在短答和事实里明明都有。把整条都当语料，
        /// 才谈得上"同一个意思换个说法也认得出"。
        /// </summary>
        public string Corpus
        {
            get
            {
                if (corpus != null)
                {
                    return corpus;
                }

                var sb = new System.Text.StringBuilder(256);
                sb.Append(Name);
                for (int i = 0; i < Aliases.Length; i++)
                {
                    sb.Append(Aliases[i]);
                }

                sb.Append(Short);
                for (int i = 0; i < Facts.Length; i++)
                {
                    sb.Append(Facts[i]);
                }

                for (int i = 0; i < Keywords.Length; i++)
                {
                    sb.Append(Keywords[i]);
                }

                corpus = XianNiCodex.Strip(sb.ToString());
                return corpus;
            }
        }
    }

    /// <summary>
    /// 伴生兽的"底稿"。
    ///
    /// 关键决定：检索放在客户端，不放在服务端。
    /// 条目本来就随游戏版本走，没必要在后端再建一份向量库；
    /// 本地先筛出 Top3，只把这三条的正文发给模型，token 少、往返快，
    /// 断网时本地检索照常工作，直接回短答，游戏不会卡。
    ///
    /// 检索不用向量：几十到几百条中文短问题，别名命中 + 关键词计分
    /// 就足够准，而且结果可解释——指错了能一眼看出是哪条别名惹的。
    /// </summary>
    public static class XianNiCodex
    {
        private static readonly XianNiCodexEntry[] Entries =
        {
            // ── 场景实物 ─────────────────────────────────────────────
            new XianNiCodexEntry(
                "spirit_stone",
                "灵石",
                new[] { "灵石", "晶石", "玉石头", "石头", "发光的石头", "青石", "石子", "几块石头" },
                "蕴含着灵气的石头，是阵纹与剑台的底气。",
                new[]
                {
                    "山门里散落着三枚，要自己去寻。",
                    "拾起后带在身上，走近剑台按交互键嵌入石位。",
                    "四石归位，剑台便会醒。",
                },
                new[]
                {
                    "拾", "捡", "找", "收集", "几枚", "多少", "有什么用", "干嘛", "干什么用",
                    "拿来", "在哪", "哪儿", "散落", "缺", "不够",
                },
                "SpiritStones"),

            new XianNiCodexEntry(
                "sword_mount",
                "剑台",
                new[] { "剑台", "石台", "剑座", "插剑的地方", "台子", "剑架子", "那座台" },
                "神道右侧的石台，四角各有一个石位，是御剑的凭依。",
                new[]
                {
                    "台面四角是空的石位，等灵石填进去。",
                    "四石归位后剑台才会醒，立起一道青光。",
                    "剑台一醒，传送阵的阵纹才会重燃。",
                },
                new[]
                {
                    "嵌", "插", "石位", "槽", "孔", "坑", "洞", "按进去", "放进去", "觉醒",
                    "亮了", "四角", "四个", "空着",
                },
                "SwordMount"),

            new XianNiCodexEntry(
                "portal",
                "传送阵",
                new[] { "传送阵", "传送门", "阵法", "阵纹", "阵", "圆环", "地上的圈", "那个圈" },
                "刻在石板上的阵纹，阵眼里能直通另一处地界。",
                new[]
                {
                    "阵纹现在冷着，剑台不醒就打不开。",
                    "走近按交互键便能激发。",
                    "踏进去就到了剑冢。",
                },
                new[] { "怎么去", "过去", "开不了", "没反应", "踩上去", "亮了", "下一站" },
                "Portal_To_SwordTomb",
                "阵纹还没亮。得先把剑台唤醒。"),

            new XianNiCodexEntry(
                "mountain_gate",
                "山门",
                new[] { "山门", "牌坊", "大门", "这地方", "这是哪", "什么地方" },
                "一座废弃的宗门山门，神道笔直穿过牌坊。",
                new[]
                {
                    "石阶八级，台阶尽头是牌坊。",
                    "两侧是竹林与石灯，再远是雾里的山。",
                    "这地方已经很久没人来了。",
                },
                // "宗门""哪里"早先是别名，各自出过事故：
                // "这宗门是谁的"被这里抢走，"妖在哪里"因为含"哪里"被指到山门。
                // 前一个降成关键词（只算弱信号），后一个直接删掉。
                new[] { "宗门", "介绍", "背景", "是哪", "来了", "第一章", "开局" },
                "MountainGate"),

            new XianNiCodexEntry(
                "plaque",
                "匾额",
                new[] { "匾额", "匾", "牌子", "上面的字", "门上的字", "题字" },
                "牌坊上的匾，字迹已被风雨磨平。",
                new[]
                {
                    "匾是空的，看不清原来写的是什么。",
                    "宗门覆灭那年，有人把字刮掉了。",
                },
                new[] { "字", "写了什么", "刻", "文", "看不清" }),

            new XianNiCodexEntry(
                "stairs",
                "石阶与月台",
                new[] { "台阶", "石阶", "楼梯", "月台", "台基", "上去", "怎么上去", "踩空" },
                "八级石阶通向一方月台，牌坊就立在台上。",
                new[]
                {
                    "台阶每级不高，直接走上去就是。",
                    "两侧的垂带是实心的，翻不过去。",
                    "月台后沿还有一段下行梯，接回神道。",
                },
                new[] { "高", "爬", "登", "上行", "摔", "上不去", "够不着" }),

            new XianNiCodexEntry(
                "lantern",
                "石灯",
                new[] { "石灯", "灯", "灯笼", "石灯笼", "照明" },
                "神道两侧的石灯笼，近处两盏还亮着。",
                new[]
                {
                    "灯里是长明之物，烧了很多年。",
                    "远处的几盏早就灭透了。",
                },
                new[] { "亮", "光", "火", "照", "谁点" }),

            new XianNiCodexEntry(
                "bamboo",
                "竹林",
                new[] { "竹林", "竹子", "竹", "树", "林子" },
                "神道外侧的竹林，夹着道走，也夹着人不能乱走。",
                new[]
                {
                    "林子很密，走不过去。",
                    "风过的时候整片都在响。",
                },
                new[] { "密", "走不过", "外面", "出去", "风声", "响" }),

            new XianNiCodexEntry(
                "sword_flight",
                "御剑",
                new[] { "御剑", "飞", "飞行", "怎么飞", "起飞", "踩剑", "能不能飞" },
                "剑台醒后便可御剑，踩在剑上走空。",
                new[]
                {
                    "走近剑台按住交互键即可上剑。",
                    "飞行中再按一次交互键落地。",
                    "剑走得不快，但比走踏实。",
                },
                new[] { "上天", "空中", "落地", "下来", "速度", "掉", "摔" },
                "SwordMount",
                "剑台还没醒，御不了剑。"),

            new XianNiCodexEntry(
                "sword_tomb",
                "剑冢",
                new[] { "剑冢", "剑墓", "下一个地方", "剑的坟", "断剑" },
                "剑冢在传送阵的另一头，满地是断剑。",
                new[]
                {
                    "那里浮着几座岛，岛与岛之间只能御剑过去。",
                    "断剑插了满地，没有人收。",
                },
                new[] { "后面", "下一关", "下一个场景", "岛", "浮岛", "远处" },
                // 剑冢本身不在这个场景里，指不了。能指的只有"通往它的阵"，
                // 这也正是玩家问完"剑冢在哪"之后下一步要做的事。
                "Portal_To_SwordTomb",
                "路还没通。先唤醒剑台。"),

            // ── 修行与这个世界的常识 ─────────────────────────────────
            new XianNiCodexEntry(
                "cultivation",
                "修行",
                new[] { "修行", "修为", "境界", "修炼", "筑基", "结丹", "元婴", "化神",
                        "变强", "变厉害", "怎么变强", "怎么变厉害", "提升" },
                "修行是把天地灵气纳进己身，一层一层往上走。",
                new[]
                {
                    "筑基是打底子，结丹才算真正入门。",
                    "再往上是元婴、化神。",
                    "路很长，急不得。",
                },
                new[] { "等级", "多少级", "提升", "几层", "厉害", "实力" }),

            new XianNiCodexEntry(
                "sect",
                "宗门旧事",
                new[] { "宗门故事", "宗门", "哪个宗", "哪个门派", "谁建的", "谁的", "这是谁的",
                        "为什么荒", "怎么荒废", "覆灭", "被灭", "旧事", "以前的事" },
                "这山门曾是一处剑宗的入口，如今只剩空壳。",
                new[]
                {
                    "人都散了，或是走了，或是没能走成。",
                    "匾上的字被人刮去了，名字也就跟着没了。",
                    "山门还立着，里头早空了。",
                },
                new[] { "来历", "故事", "过去", "历史", "为什么没人", "怎么没人" }),

            new XianNiCodexEntry(
                "qi",
                "灵气",
                new[] { "灵气", "灵脉", "天地之气", "灵力", "气" },
                "天地间游走的气，修行与阵法都靠它。",
                new[]
                {
                    "这山门底下原有一条灵脉，如今细得快断了。",
                    "灵石里存的就是这个，所以能撑起阵纹。",
                    "气浓的地方，草木都长得不一样。",
                },
                new[] { "为什么", "从哪来", "稀薄", "浓", "枯", "断了" }),

            new XianNiCodexEntry(
                "cultivator",
                "修士",
                new[] { "修士", "我是什么人", "我是谁", "凡人", "修仙的人", "谁在修" },
                "纳灵气入己身、求一条长路的人。",
                new[]
                {
                    "你也是其中一个，只是走得还不远。",
                    "修士与凡人隔着一道坎，迈过去才算入门。",
                },
                new[] { "身份", "出身", "来历", "我是干嘛" }),

            new XianNiCodexEntry(
                "sword_path",
                "剑修",
                new[] { "剑修", "练剑的", "用剑的", "剑道", "剑意" },
                "以剑证道的一路，剑在人在。",
                new[]
                {
                    "这处山门供的就是剑修。",
                    "剑断了还能再铸，剑意断了就没了。",
                },
                new[] { "为什么用剑", "为什么是剑" }),

            new XianNiCodexEntry(
                "artifact",
                "法宝",
                new[] { "法宝", "法器", "宝物", "宝贝", "宝", "神器", "好东西" },
                "修士随身的东西，各有各的用处。",
                new[]
                {
                    "剑台也算一件，只是残了。",
                    "好东西都在人手里，空山里剩不下。",
                },
                new[] { "捡到", "有什么", "装备", "能不能拿" }),

            new XianNiCodexEntry(
                "pill",
                "丹药",
                new[] { "丹药", "灵丹", "吃药", "疗伤", "伤药" },
                "把草木灵物炼成一粒，紧要时能救命。",
                new[]
                {
                    "这山里没有，早被人翻空了。",
                    "丹也分品级，好的能续命，差的只顶一口热气。",
                },
                new[] { "有没有", "在哪", "回血", "治伤", "能不能吃" }),

            new XianNiCodexEntry(
                "magic",
                "法术",
                new[] { "法术", "神通", "术法", "招式", "技能", "我会什么" },
                "以灵力催动手段，各门各派路数不同。",
                new[]
                {
                    "剑修的路数在剑上，不在口诀里。",
                    "你如今能使的还少，先把路走通。",
                },
                new[] { "怎么用", "怎么放", "打", "会几样" }),

            new XianNiCodexEntry(
                "divine_sense",
                "神识",
                new[] { "神识", "灵识", "神念", "感应" },
                "修士放出去的一缕知觉，能远远地探。",
                new[]
                {
                    "我这一缕就是灵识，只是寄在这山里。",
                    "神识放得越远，收回来时越乏。",
                },
                new[] { "能看多远", "探", "看得见" }),

            new XianNiCodexEntry(
                "devil_sea",
                "修魔海",
                new[] { "修魔海", "魔海", "鬼海", "那片海", "海上", "海" },
                "阵纹再往深处，是一片翻着黑浪的海。",
                new[]
                {
                    "海水不载舟，只载得住剑。",
                    "海上没有岸，能落脚的地方都在天上。",
                    "那地方不讲道理，只讲谁站得住。",
                },
                new[] { "远处", "过去", "危险", "有多远" },
                null,
                "路还没通。先把剑台唤醒。"),

            // ── 眼前的景与人 ─────────────────────────────────────────
            new XianNiCodexEntry(
                "fog",
                "雾与远山",
                new[] { "雾", "雾气", "远处的山", "山影", "看不远" },
                "山门外的雾常年不散，山影浮在里面。",
                new[]
                {
                    "雾里看着近，走起来远。",
                    "雾不是天生的，压着这地方很多年了。",
                },
                new[] { "白", "看不清", "挡住", "散不开" }),

            new XianNiCodexEntry(
                "no_one",
                "空山",
                new[] { "有没有人", "还有人吗", "别人", "人去哪了", "怎么没人", "都走了", "活人" },
                "这地方空了，除了你没有活人。",
                new[]
                {
                    "走了的没回来，没走的埋在这儿。",
                    "剩下的是石头、竹子，和几个不肯散的东西。",
                },
                new[] { "冷清", "荒", "寂寞", "一个人", "孤单" }),

            new XianNiCodexEntry(
                "danger",
                "凶险",
                new[] { "危险", "凶险", "会死吗", "会不会死", "安全吗", "安全么", "安全不",
                        "有没有怪", "有敌人吗", "妖兽", "妖怪", "妖", "怪", "怪物" },
                "这一处还算太平，往前走就不一定了。",
                new[]
                {
                    "剑冢的断剑不认人，走近要留神。",
                    "海上的东西不与你讲道理。",
                },
                new[] { "打", "杀", "小心", "怕", "会不会受伤", "能不能打" }),

            new XianNiCodexEntry(
                "path",
                "神道",
                new[] { "神道", "这条路", "石道", "路", "前面的路", "前面", "路上", "还有路",
                        "走到底", "能走吗", "走得过去吗", "怎么过去" },
                "从山门直贯到牌坊的一条石道。",
                new[]
                {
                    "道是直的，两旁是竹林，走不出岔去。",
                    "石阶在尽头，上去就是牌坊。",
                },
                new[] { "迷路", "找不到", "该往", "出去", "走到哪" }),

            new XianNiCodexEntry(
                "time",
                "年月",
                new[] { "多久", "多少年", "什么时候", "哪一年", "过了多久", "多久了", "几年" },
                "这山门空了有些年头，具体多少我说不准。",
                new[]
                {
                    "我在这里待得比记得的还久。",
                    "日子在这地方不作数，看影子比看日历准。",
                },
                new[] { "时间", "老", "旧", "朝代", "天黑", "天亮", "白天", "夜里", "时辰", "早晚" }),

            // ── 眼下这一步 ───────────────────────────────────────────
            // 单列一条的理由：这是玩家问得最多的一句，而且答案是**会变**的。
            // 短答写成死文就永远是错的，所以正文由 XianNiGoal 现取，见 Voice 里的特判。
            new XianNiCodexEntry(
                "next_step",
                "眼下",
                new[]
                {
                    "接下来", "下一步", "现在干什么", "该干什么", "干什么好", "干什么",
                    "做什么", "干啥", "怎么办", "怎么走", "往哪走", "往哪去", "去哪",
                    "迷路", "找不到路", "卡住", "怎么用", "有什么用",
                },
                "一步一步来，别急着望远处。",
                new[]
                {
                    "手头这一步做完，路自然会开。",
                },
                new[] { "目标", "任务", "提示", "然后呢", "有任务" }),

            new XianNiCodexEntry(
                "self",
                "伴生兽",
                new[]
                {
                    "你是谁", "你是什么", "伴生兽", "灵兽", "你叫什么", "你会什么",
                    "你能做什么", "你在哪", "你是什么东西",
                },
                "一缕跟着你的灵识，记性比你好些。",
                new[]
                {
                    "我记着这地方的旧事，你问便是。",
                    "我说不清的，就直说说不清，不诓你。",
                },
                new[] { "名字", "干什么用", "有什么用", "怎么用你", "骗我", "信你" }),
        };

        /// <summary>按 id 取，给后端与指路用。</summary>
        public static XianNiCodexEntry ById(string id)
        {
            for (int i = 0; i < Entries.Length; i++)
            {
                if (Entries[i].Id == id)
                {
                    return Entries[i];
                }
            }

            return null;
        }

        /// <summary>全部条目，供导出给后端建库。</summary>
        public static IReadOnlyList<XianNiCodexEntry> All => Entries;

        /// <summary>
        /// 语体示例——资料库的另一半，和条目同等重要。
        ///
        /// 这里刻意不写"禁止现代词""不许超过三十字"这类规矩。
        /// 模型对禁令的理解永远比对句子的模仿差一截：告诉它十件不能做的事，
        /// 它照样会写出"根据相关资料"；给它四句真台词，它自己就学会那种停顿。
        ///
        /// 这几句全是游戏里已经在用的文案，风格是统一的，
        /// 也正因为它们本来就短，模型照着写自然不会长。
        /// </summary>
        public static readonly string[] VoiceSamples =
        {
            "阵纹枯了，得先找回三枚灵石。",
            "剑台醒了。阵纹已亮，随我入阵。",
            "往北走，台阶尽头是牌坊。",
            "这一枚归位了。",
            "你说的这些，我瞧不见，也摸不着。",
            "这一段我糊着，说不准。",
            "天机这东西，不是我不肯说。",
        };

        /// <summary>
        /// 拼成给模型看的风格段。换行分隔，直接塞进 prompt。
        /// </summary>
        public static string VoiceSampleBlock()
        {
            var sb = new System.Text.StringBuilder();
            for (int i = 0; i < VoiceSamples.Length; i++)
            {
                sb.Append(VoiceSamples[i]).Append('\n');
            }

            return sb.ToString();
        }

        /// <summary>
        /// 检索。返回得分最高的一条，低于阈值返回 null——
        /// 宁可不答，也不要拿一条不相关的条目硬凑，那比沉默更像骗子。
        /// </summary>
        public static XianNiCodexEntry Search(string question, out float score)
        {
            return Search(question, MinScore, out score);
        }

        /// <summary>
        /// 换一个下限检索。给"弱命中"用：
        /// 分数够不上直答，但明显不是毫不相干，可以拿来当线索。
        /// </summary>
        public static XianNiCodexEntry Search(string question, float minScore, out float score)
        {
            score = 0f;
            if (string.IsNullOrEmpty(question))
            {
                return null;
            }

            string raw = question;
            string clean = Normalize(question);
            if (clean.Length == 0)
            {
                return null;
            }

            XianNiCodexEntry best = null;
            float bestScore = 0f;

            for (int i = 0; i < Entries.Length; i++)
            {
                XianNiCodexEntry entry = Entries[i];
                float s = ScoreOf(entry, raw, clean);
                if (s > bestScore)
                {
                    bestScore = s;
                    best = entry;
                }
            }

            score = bestScore;
            return bestScore >= minScore ? best : null;
        }

        /// <summary>
        /// 弱命中。够不上直答，但也不是毫不知情。
        ///
        /// 加这一档的理由：早先只有"命中/没命中"两态，问法稍偏一点就掉进
        /// "记不真切"，玩家连撞两次就不再开口了。差一点也是有线索，
        /// 该说"约莫是……"，而不是装作什么都没听见。
        /// </summary>
        public static XianNiCodexEntry SearchWeak(string question, out float score)
        {
            XianNiCodexEntry entry = Search(question, WeakScore, out score);
            if (entry != null && score >= MinScore)
            {
                // 够格直答的，不算弱命中，交给 Search 那条路
                return null;
            }

            return entry;
        }

        /// <summary>Top N，给后端做候选集。分数已经归一化到 0~100。</summary>
        public static List<XianNiCodexEntry> SearchTop(string question, int count)
        {
            var scored = new List<KeyValuePair<XianNiCodexEntry, float>>();
            string clean = Normalize(question ?? string.Empty);

            for (int i = 0; i < Entries.Length; i++)
            {
                float s = ScoreOf(Entries[i], question ?? string.Empty, clean);
                if (s >= MinScore)
                {
                    scored.Add(new KeyValuePair<XianNiCodexEntry, float>(Entries[i], s));
                }
            }

            scored.Sort((a, b) => b.Value.CompareTo(a.Value));

            var result = new List<XianNiCodexEntry>();
            for (int i = 0; i < scored.Count && i < count; i++)
            {
                result.Add(scored[i].Key);
            }

            return result;
        }

        /// <summary>够格直接答的下限。</summary>
        private const float MinScore = 20f;

        /// <summary>够格当线索用的下限。低于它才算真没见过。</summary>
        public const float WeakScore = 9f;

        private static float ScoreOf(XianNiCodexEntry entry, string raw, string clean)
        {
            float score = 0f;

            // 别名：越长越具体，命中了就是强信号。
            for (int i = 0; i < entry.Aliases.Length; i++)
            {
                string alias = Normalize(entry.Aliases[i]);
                if (alias.Length == 0)
                {
                    continue;
                }

                if (clean == alias)
                {
                    score = Mathf.Max(score, 100f);
                }
                else if (clean.Contains(alias))
                {
                    score = Mathf.Max(score, 55f + alias.Length * 2f);
                }
                else if (alias.Contains(clean) && clean.Length >= 2)
                {
                    // 玩家只说了半截："剑"、"灵石在"
                    score = Mathf.Max(score, 32f + clean.Length);
                }
            }

            // 二元组覆盖：这是整套检索里唯一"松"的一层。
            //
            // 别名匹配要求字面几乎一致，玩家换个说法就全落空——
            // "台子上那四个坑"和"剑台的石位"说的是同一件事，
            // 却没有一个别名对得上。二元组不管词序、不管虚词，
            // 只看"问题里的两字组合有几成在这条条目里出现过"，
            // 换个说法、调个语序、夹几个口头语，都还能认出来。
            float coverage = Coverage(clean, entry);
            if (coverage >= 0.34f)
            {
                // 三成以上的字面重合就当成相关，直接拉到能答的水平
                score += 20f + coverage * 40f;
            }
            else
            {
                // 零散重合只当微弱加分，不足以单独过线，防止"的""一"这类泛字凑分
                score += coverage * 16f;
            }

            // 关键词做补充，单项价值低，靠数量堆。
            for (int i = 0; i < entry.Keywords.Length; i++)
            {
                if (clean.Contains(Normalize(entry.Keywords[i])))
                {
                    score += 9f;
                }
            }

            // 当前场景的实体优先，避免问"剑台"答到别处的剑台。
            if (entry.TargetName != null && GameObject.Find(entry.TargetName) != null)
            {
                score += 8f;
            }

            return Mathf.Min(score, 100f);
        }

        /// <summary>
        /// 问题的二元组有多少落在条目语料里，0~1。
        ///
        /// 为什么是二元组而不是分词：中文没有空格，运行时切词要么带词典
        /// （几十兆的资源），要么用现成的分词库（不引第三方）。
        /// 二元组是最省事又最够用的近似——它天然容忍"剑台它"这种粘着的写法，
        /// 因为"剑台""台它"里的"剑台"照样命中。
        /// </summary>
        private static float Coverage(string clean, XianNiCodexEntry entry)
        {
            if (clean.Length < 2)
            {
                return 0f;
            }

            string corpus = entry.Corpus;
            if (corpus.Length < 2)
            {
                return 0f;
            }

            int total = clean.Length - 1;
            int hit = 0;
            for (int i = 0; i < total; i++)
            {
                if (corpus.IndexOf(clean.Substring(i, 2), System.StringComparison.Ordinal) >= 0)
                {
                    hit++;
                }
            }

            return (float)hit / total;
        }

        /// <summary>给条目语料用：与 Normalize 同一套规整，只是对同类可见。</summary>
        internal static string Strip(string text)
        {
            return Normalize(text);
        }

        /// <summary>
        /// 去掉标点与空白，只留字；全角字母数字折半角、拉丁字母转小写。
        /// 中文短问句这一步就能抹平大半差异——"剑台在哪？"和"剑台在哪"
        /// 不该因为一个问号被判成两回事。
        /// </summary>
        private static string Normalize(string text)
        {
            if (string.IsNullOrEmpty(text))
            {
                return string.Empty;
            }

            var sb = new System.Text.StringBuilder(text.Length);
            for (int i = 0; i < text.Length; i++)
            {
                char c = text[i];

                // 全角 ASCII（！到～）折成半角，不然"ＡＩ""１"这类输入对不上表
                if (c >= '\uff01' && c <= '\uff5e')
                {
                    c = (char)(c - 0xfee0);
                }
                else if (c == '\u3000')
                {
                    continue;
                }

                if (char.IsWhiteSpace(c) || char.IsPunctuation(c) || char.IsSymbol(c))
                {
                    continue;
                }

                if (c >= 'A' && c <= 'Z')
                {
                    c = (char)(c + 32);
                }

                sb.Append(c);
            }

            return sb.ToString();
        }

        /// <summary>
        /// 把条目拼成一段可以直说的话。本地模式下直接当答案，
        /// 接上后端时作为事实来源塞进 prompt——模型只能改说法，不能加内容。
        /// </summary>
        public static string Compose(XianNiCodexEntry entry, int maxFacts = 2)
        {
            if (entry == null)
            {
                return null;
            }

            if (entry.IsLocked)
            {
                return entry.LockedLine;
            }

            var sb = new System.Text.StringBuilder();
            sb.Append(entry.Short);

            int limit = Mathf.Min(maxFacts, entry.Facts.Length);
            for (int i = 0; i < limit; i++)
            {
                sb.Append('\n');
                sb.Append(entry.Facts[i]);
            }

            return sb.ToString();
        }

        /// <summary>
        /// 导出给后端建库用的纯文本。格式固定，方便直接喂给检索服务。
        ///
        /// 语体放在最前面：后端接过去的时候，风格和条目是一份东西，
        /// 不该只搬条目、把"这个灵识怎么说话"留在客户端。
        /// </summary>
        public static string ExportForBackend()
        {
            var sb = new System.Text.StringBuilder();

            sb.Append("# voice\n");
            for (int i = 0; i < VoiceSamples.Length; i++)
            {
                sb.Append("- ").Append(VoiceSamples[i]).Append('\n');
            }

            sb.Append('\n');

            for (int i = 0; i < Entries.Length; i++)
            {
                XianNiCodexEntry e = Entries[i];
                sb.Append("## ").Append(e.Id).Append(" | ").Append(e.Name).Append('\n');
                sb.Append("aliases: ").Append(string.Join("、", e.Aliases)).Append('\n');
                sb.Append("short: ").Append(e.Short).Append('\n');
                for (int k = 0; k < e.Facts.Length; k++)
                {
                    sb.Append("fact: ").Append(e.Facts[k]).Append('\n');
                }

                sb.Append('\n');
            }

            return sb.ToString();
        }
    }
}
