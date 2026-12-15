using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace XianNi
{
    /// <summary>
    /// 把资料库检索出的条目交给模型，让它说成人话。
    ///
    /// 边界很硬：模型**不负责回忆知识**，只负责改说法。
    /// 事实全部来自本地检索到的条目，模型拿到的就是那三五条，
    /// 没有可发挥的余地——这是这套东西不会编造的根本原因，
    /// 不是靠 prompt 里写"不许编"。
    ///
    /// 拿不到 key、超时、非 200、解析失败，一律静默返回 null，
    /// 调用方继续用本地那句话。玩家不会看到"网络错误"。
    /// </summary>
    public static class XianNiCompanionAi
    {
        private const string Endpoint = "https://api.deepseek.com/chat/completions";
        private const string Model = "deepseek-chat";
        private const float TimeoutSeconds = 4f;

        // 早先这里有个 1.4 秒的替换窗口：超过就放弃，怕玩家读一半字被换掉。
        // 实测下来是错的——网络稍抖一下，请求就白发了，玩家花了 token 什么也没得到。
        // 真正该防的不是"晚"，是"晚到框已经没了"：那种情况下换掉等于凭空弹一句。
        // 所以条件只剩 IsShowing，配合 Replace（只换字、不重新淡入），
        // 晚来的那句读起来像"想了想又补一句"，不像打断。

        private static string cachedKey;
        private static bool keyChecked;
        private static int sequence;

        public static bool HasKey
        {
            get
            {
                if (!keyChecked)
                {
                    keyChecked = true;
                    cachedKey = ReadKey();
                }

                return !string.IsNullOrEmpty(cachedKey);
            }
        }

        private static string ReadKey()
        {
            // 进程级 → 用户级。Unity 若是先于环境变量设置启动的，
            // 进程级读到的是旧的，用户级能兜住。
            string key = Environment.GetEnvironmentVariable("DEEPSEEK_API_KEY");
            if (!string.IsNullOrEmpty(key))
            {
                return key.Trim();
            }

            try
            {
                key = Environment.GetEnvironmentVariable("DEEPSEEK_API_KEY", EnvironmentVariableTarget.User);
                if (!string.IsNullOrEmpty(key))
                {
                    return key.Trim();
                }
            }
            catch (Exception)
            {
                // 非 Windows 平台没有用户级变量，忽略
            }

            // 文件兜底。Unity 重启后进程环境里就没有这个变量了，
            // 那时候只剩这条路。两个位置都不进版本库。
            string[] candidates =
            {
                Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                    ".xianni", "deepseek.key"),
                Path.Combine(
                    Directory.GetParent(Application.dataPath)?.FullName ?? Application.dataPath,
                    "config", "deepseek.key"),
            };

            for (int i = 0; i < candidates.Length; i++)
            {
                try
                {
                    if (!File.Exists(candidates[i]))
                    {
                        continue;
                    }

                    string text = File.ReadAllText(candidates[i]).Trim();
                    if (text.Length > 0)
                    {
                        return text;
                    }
                }
                catch (Exception)
                {
                    // 读不了就当没有，不影响本地版运行
                }
            }

            return null;
        }

        /// <summary>
        /// 问一次。onAnswer 只在拿到像样的回答时被调用，参数是一句话。
        /// 失败不回调，调用方已经显示过本地版本了。
        /// </summary>
        public static void Ask(
            string question,
            string title,
            IReadOnlyList<XianNiCodexEntry> candidates,
            Action<string> onAnswer)
        {
            if (!HasKey || string.IsNullOrEmpty(question) || candidates == null || candidates.Count == 0)
            {
                return;
            }

            XianNiCompanion host = XianNiCompanion.Instance;
            if (host == null)
            {
                return;
            }

            sequence++;
            host.StartCoroutine(Request(sequence, question, title, candidates, onAnswer));
        }

        /// <summary>
        /// 没检索到任何条目时问一次。
        ///
        /// 这一路和上面那路是两种活：上一路答案是现成的，模型只改说法；
        /// 这一路它手里**没有事实**，任务变成"把答不上来这事说得体面"。
        /// 越是这种时候越容易开始编，所以 prompt 换一套，且把"宁含糊不具体"
        /// 写成唯一标准，而不是附在末尾的一条禁令。
        /// </summary>
        public static void AskOpen(string question, Action<string> onAnswer)
        {
            if (!HasKey || string.IsNullOrEmpty(question))
            {
                return;
            }

            XianNiCompanion host = XianNiCompanion.Instance;
            if (host == null)
            {
                return;
            }

            sequence++;
            host.StartCoroutine(Request(sequence, question, null, null, onAnswer, true));
        }

        private static IEnumerator Request(
            int ticket,
            string question,
            string title,
            IReadOnlyList<XianNiCodexEntry> candidates,
            Action<string> onAnswer,
            bool open = false)
        {
            string payload = BuildPayload(question, candidates, open);

            string text = null;

            // 发两次。
            //
            // 编辑器里偶发 "Resolving timed out after 4000ms"——同一台机器上
            // 前一次请求 0.3 秒就通，下一次却卡在域名解析上。这不是接口的问题，
            // 是编辑器进程里那套解析在闹脾气。为一次抖动就放弃，
            // 玩家看到的就是"本地那句说完就没了"，而 token 一分没少花。
            // 重试一次的成本是几百毫秒，收益是这一类偶发直接消失。
            for (int attempt = 0; attempt < 2 && text == null; attempt++)
            {
                var request = new UnityWebRequest(Endpoint, "POST");
                request.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(payload));
                request.downloadHandler = new DownloadHandlerBuffer();
                request.SetRequestHeader("Content-Type", "application/json");
                request.SetRequestHeader("Authorization", "Bearer " + cachedKey);
                request.timeout = Mathf.CeilToInt(TimeoutSeconds);

                yield return request.SendWebRequest();

                if (request.result == UnityWebRequest.Result.Success)
                {
                    text = ExtractContent(request.downloadHandler.text);
                }
                else
                {
                    Debug.LogWarning("[仙逆] 问答请求失败（第 " + (attempt + 1) + " 次）："
                        + request.responseCode + " " + request.error);
                }

                request.Dispose();
            }

            if (string.IsNullOrEmpty(text))
            {
                yield break;
            }

            // 期间玩家又问了别的，这条就作废
            if (ticket != sequence)
            {
                yield break;
            }

            // 本地答案已经被读进去了，就别再改口。
            // 判据是"框还在不在"，不是"过了多久"——原因见上面那段注释。
            if (!XianNiSystemNotice.IsShowing)
            {
                Debug.Log("[仙逆] 回答来迟，框已收起，不改口");
                yield break;
            }

            Debug.Log("[仙逆] 灵识改口（" + (open ? "无据" : "有据") + "）：" + text);

            // 标题兜底：open 模式下没有条目可取名
            string header;
            if (!string.IsNullOrEmpty(title))
            {
                header = title;
            }
            else if (open || candidates == null || candidates.Count == 0)
            {
                header = "天 机";
            }
            else
            {
                header = candidates[0].Name;
            }

            // 用 Replace 而不是 Show：只换字，不重新淡入。
            // 玩家已经看着这块面板了，它再浮上来一次会像"又弹了一个提示"。
            // footer 传 null：沿用框里那行方位与进度，别把"在哪"这半句抹掉。
            XianNiSystemNotice.Replace(
                header,
                Sanitize(text),
                null,
                8f);

            onAnswer?.Invoke(text);
        }

        private static string BuildPayload(
            string question,
            IReadOnlyList<XianNiCodexEntry> candidates,
            bool open)
        {
            var sb = new StringBuilder();
            sb.Append("{\"model\":\"").Append(Model).Append("\",");
            // 温度比早先高一点。风格靠样例带，不靠压温度——
            // 0.65 那种档位会让它每句都写成一样平，反而没了灵识的口气。
            sb.Append("\"temperature\":").Append(open ? "0.85" : "0.75").Append(',');
            sb.Append("\"max_tokens\":90,\"stream\":false,");
            sb.Append("\"messages\":[");

            sb.Append("{\"role\":\"system\",\"content\":\"");
            sb.Append(Escape(open ? OpenSystemPrompt : SystemPrompt));
            sb.Append("\"},");

            sb.Append("{\"role\":\"user\",\"content\":\"");
            sb.Append(Escape(open ? BuildOpenUserPrompt(question) : BuildUserPrompt(question, candidates)));
            sb.Append("\"}");

            sb.Append("]}");
            return sb.ToString();
        }

        // 提示词的写法变了。
        //
        // 早先是两张禁令清单：不许出现玩家、不许 Markdown、不许超过三十字……
        // 结果是模型把力气全花在躲雷上，说的话干、板、像客服。
        // 现在反过来：风格写在资料库里（XianNiCodex.VoiceSamples），
        // 这里只做两件事——告诉它这是谁在说话，把那几句真台词摆给它看。
        // 剩下的只留一条不可让的边界：不许添没见过的名目。
        // 那条不是风格，是这套东西不编造的地基，删了会塌。

        private static readonly string SystemPrompt = BuildSystemPrompt(false);
        private static readonly string OpenSystemPrompt = BuildSystemPrompt(true);

        private static string BuildSystemPrompt(bool open)
        {
            var sb = new StringBuilder();
            sb.Append("你是一缕寄在这方山门里的灵识，跟着一个刚入门的修士。\n");
            sb.Append("说话半文半白，句子短，语气克制——像在耳边低声提一句，不像在念书。\n");
            sb.Append("你平日里就是这样的口气：\n");
            sb.Append(XianNiCodex.VoiceSampleBlock());
            sb.Append('\n');

            if (open)
            {
                // 无据可依时最容易开始编，但逼它"承认不知道"会得到客服腔。
                // 换成告诉它：这时候该怎么应，按你自己的性子来。
                sb.Append("这回问的事，你没瞧见过，手里没有可答的话。\n");
                sb.Append("怎么应，按你的性子来——记不清的说记不清，听不懂的说听不懂，不该说的把话留住。\n");
                sb.Append("话头不必断，可以往眼前的事上带一句。\n");
            }
            else
            {
                sb.Append("下面「所见」是你亲眼见过的事，问到它，就照实讲。\n");
                sb.Append("问的若是「所见」之外的旧事，按你的性子含糊过去，别硬凑一个答案。\n");
            }

            sb.Append("只守一条：不添没见过的名目——地名、人名、数目、年份、器物、许诺，都不要凭空造。\n");
            sb.Append("直接说这一句话，不要旁白，不要引号，不要分行。");
            return sb.ToString();
        }

        /// <summary>open 模式的用户侧：明确告诉它"所见为空"，免得它以为漏给了材料。</summary>
        private static string BuildOpenUserPrompt(string question)
        {
            var sb = new StringBuilder();
            sb.Append("所见：无。这件事不在你的见闻里。\n\n");
            sb.Append("问：").Append(question);
            return sb.ToString();
        }

        private static string BuildUserPrompt(string question, IReadOnlyList<XianNiCodexEntry> candidates)
        {
            var sb = new StringBuilder();
            sb.Append("所见：\n");

            for (int i = 0; i < candidates.Count; i++)
            {
                XianNiCodexEntry entry = candidates[i];
                sb.Append('【').Append(entry.Name).Append("】\n");
                sb.Append(entry.Short).Append('\n');
                for (int k = 0; k < entry.Facts.Length; k++)
                {
                    sb.Append("- ").Append(entry.Facts[k]).Append('\n');
                }
            }

            sb.Append("\n问：").Append(question);
            return sb.ToString();
        }

        /// <summary>从返回 JSON 里取 choices[0].message.content。
        /// 不用 JsonUtility：DeepSeek 的响应里可能有 null 字段让序列化失败，
        /// 手搓一次比处理一堆可空类更省事。</summary>
        private static string ExtractContent(string json)
        {
            if (string.IsNullOrEmpty(json))
            {
                return null;
            }

            int key = json.IndexOf("\"content\":", StringComparison.Ordinal);
            if (key < 0)
            {
                return null;
            }

            int i = key + "\"content\":".Length;
            while (i < json.Length && (json[i] == ' ' || json[i] == '\n' || json[i] == '\r'))
            {
                i++;
            }

            if (i >= json.Length || json[i] != '"')
            {
                return null;
            }

            i++;
            var sb = new StringBuilder();
            while (i < json.Length)
            {
                char c = json[i];
                if (c == '\\')
                {
                    i++;
                    if (i >= json.Length)
                    {
                        break;
                    }

                    char esc = json[i];
                    switch (esc)
                    {
                        case 'n': sb.Append('\n'); break;
                        case 't': sb.Append('\t'); break;
                        case 'r': break;
                        case '"': sb.Append('"'); break;
                        case '\\': sb.Append('\\'); break;
                        case 'u':
                            if (i + 4 < json.Length &&
                                int.TryParse(json.Substring(i + 1, 4),
                                    System.Globalization.NumberStyles.HexNumber, null, out int code))
                            {
                                sb.Append((char)code);
                                i += 4;
                            }

                            break;
                        default: sb.Append(esc); break;
                    }

                    i++;
                    continue;
                }

                if (c == '"')
                {
                    break;
                }

                sb.Append(c);
                i++;
            }

            return sb.ToString();
        }

        /// <summary>兜一层：模型偶尔会冒出引号、*号、换行。
        /// 这些在系统框里会显示成乱码，直接清掉比解释为什么不能出现更省事。</summary>
        private static string Sanitize(string text)
        {
            if (string.IsNullOrEmpty(text))
            {
                return null;
            }

            var sb = new StringBuilder(text.Length);
            for (int i = 0; i < text.Length; i++)
            {
                char c = text[i];
                if (c == '*' || c == '#' || c == '`' || c == '\r' || c == '\n')
                {
                    continue;
                }

                sb.Append(c);
            }

            string result = sb.ToString().Trim().Trim('"', '\'', '「', '」');

            if (result.Length > 60)
            {
                result = result.Substring(0, 58) + "…";
            }

            return string.IsNullOrEmpty(result) ? null : result;
        }

        private static string Escape(string text)
        {
            var sb = new StringBuilder(text.Length + 16);
            for (int i = 0; i < text.Length; i++)
            {
                char c = text[i];
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 0x20)
                        {
                            sb.Append(' ');
                        }
                        else
                        {
                            sb.Append(c);
                        }

                        break;
                }
            }

            return sb.ToString();
        }
    }
}
