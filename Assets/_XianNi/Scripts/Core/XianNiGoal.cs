using System.Collections.Generic;
using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 一条目标。targetName 是场景里用来指路的对象名，
    /// 伴生兽和地面光带都靠它知道"该往哪指"——AI 只能在这份白名单里挑，
    /// 挑不到就退化成纯台词，绝不会把玩家引到不存在的地方。
    /// </summary>
    public sealed class XianNiGoalStep
    {
        public readonly string Id;
        public readonly string Text;
        public readonly string TargetName;

        public XianNiGoalStep(string id, string text, string targetName = null)
        {
            Id = id;
            Text = text;
            TargetName = targetName;
        }
    }

    /// <summary>
    /// 当前目标。按场景取一张有序的表，第一个没完成的步骤就是当前目标。
    /// 判定全部从 <see cref="XianNiProgress"/> 推导，不额外存状态——
    /// 存了就要处理场景重建后的失效问题，纯推导不会错位。
    /// </summary>
    public static class XianNiGoal
    {
        private static readonly Dictionary<string, XianNiGoalStep[]> Table = new Dictionary<string, XianNiGoalStep[]>
        {
            {
                XianNiScenes.MountainGate, new[]
                {
                    new XianNiGoalStep("find_stones", "山门里散着三枚灵石，把它们拾回来", "SpiritStones"),
                    new XianNiGoalStep("socket_stones", "把灵石嵌进剑台上空缺的石位", "SwordMount"),
                    new XianNiGoalStep("reach_portal", "阵纹已醒，踏入传送阵前往剑冢", "Portal_To_SwordTomb"),
                }
            },
            {
                XianNiScenes.SwordTomb, new[]
                {
                    new XianNiGoalStep("cross_tomb", "御剑越过剑冢，去往修魔海", "Portal_To_DevilSea"),
                }
            },
            {
                XianNiScenes.DevilSea, new[]
                {
                    new XianNiGoalStep("scout", "走到前哨尽头，看清这片海", "Portal_Back_SwordTomb"),
                }
            },
        };

        private static XianNiGoalStep[] steps = Table[XianNiScenes.MountainGate];

        public static string SceneId { get; private set; } = XianNiScenes.MountainGate;

        public static void EnterScene(string sceneId)
        {
            SceneId = string.IsNullOrEmpty(sceneId) ? XianNiScenes.MountainGate : sceneId;
            steps = Table.TryGetValue(SceneId, out XianNiGoalStep[] found)
                ? found
                : Table[XianNiScenes.MountainGate];
        }

        /// <summary>当前目标。每次读取重新判定，所以进度一变立刻生效。</summary>
        public static XianNiGoalStep Current
        {
            get
            {
                for (int i = 0; i < steps.Length - 1; i++)
                {
                    if (!IsDone(steps[i].Id))
                    {
                        return steps[i];
                    }
                }

                return steps[steps.Length - 1];
            }
        }

        /// <summary>给伴生兽和光带用的指路目标；找不到就返回 null（只说话，不指路）。</summary>
        public static Transform ResolveTarget()
        {
            string name = Current.TargetName;
            if (string.IsNullOrEmpty(name))
            {
                return null;
            }

            GameObject found = GameObject.Find(name);
            return found != null ? found.transform : null;
        }

        public static bool IsDone(string id)
        {
            switch (id)
            {
                case "find_stones":
                    return XianNiProgress.StonesCollected >= XianNiProgress.RequiredStones;
                case "socket_stones":
                    return XianNiProgress.MountAwakened;
                default:
                    // reach_portal / cross_tomb / scout 都是"走到某处"，
                    // 只有真的切了场景才算完成，这里永远返回 false。
                    return false;
            }
        }

        /// <summary>调试与 HUD 用的一句话摘要。</summary>
        public static string Summary()
        {
            if (SceneId != XianNiScenes.MountainGate)
            {
                return Current.Text;
            }

            if (XianNiProgress.StonesSocketed < XianNiProgress.RequiredStones)
            {
                if (XianNiProgress.HasStoneInHand)
                {
                    return Current.Text + "（手里还有 " + (XianNiProgress.StonesCollected - XianNiProgress.StonesSocketed) + " 枚）";
                }

                return Current.Text + "（已拾 " + XianNiProgress.StonesCollected + "/" + XianNiProgress.RequiredStones + "）";
            }

            return Current.Text;
        }
    }
}
