using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 指路的唯一入口。灵兽飞过去、地面亮光带、答案里那句"在东南方"，
    /// 全部从这里出——三个地方各算一次方位，迟早会算得不一致。
    ///
    /// 当前落地的是"说方向"：不依赖任何美术资源，纯计算，
    /// 而且对 VR 里的人来说，一句"东南方约十二米"比头顶飞个东西更好用——
    /// 头显里视野只有 100 度出头，飞出去的东西经常根本不在视锥里。
    /// </summary>
    public static class XianNiCompanionGuide
    {
        private static readonly string[] Compass =
        {
            "正北", "东北", "正东", "东南", "正南", "西南", "正西", "西北",
        };

        /// <summary>最近一次被指过的目标，灵兽本体做出来之后从这里读。</summary>
        public static Transform Current { get; private set; }

        public static void PointAt(Transform target)
        {
            Current = target;
            if (target != null)
            {
                Debug.Log("[仙逆] 指路 → " + target.name);
            }
        }

        public static void Clear()
        {
            Current = null;
        }

        /// <summary>
        /// 按对象名找到"真正该指的那个点"。
        ///
        /// 资料库里的 targetName 常常是个分组（SpiritStones 底下挂着三枚灵石），
        /// 直接指分组会把玩家引到三枚石头的正中间——那片往往是空气。
        /// 所以：自身没有渲染物的纯容器，改成指它离玩家最近的子物体。
        /// </summary>
        public static Transform ResolveTarget(string objectName)
        {
            if (string.IsNullOrEmpty(objectName))
            {
                return null;
            }

            GameObject root = GameObject.Find(objectName);
            if (root == null)
            {
                return null;
            }

            if (root.GetComponent<Renderer>() != null || root.transform.childCount == 0)
            {
                return root.transform;
            }

            XianNiPlayerRig rig = Object.FindObjectOfType<XianNiPlayerRig>();
            Transform best = null;
            float bestDistance = float.MaxValue;

            Renderer[] children = root.GetComponentsInChildren<Renderer>();
            for (int i = 0; i < children.Length; i++)
            {
                // 只认直接挂在分组下的那一层，避免把石座上的小配件也当成候选
                if (children[i].transform.parent != root.transform)
                {
                    continue;
                }

                float d = rig != null
                    ? Vector3.Distance(rig.transform.position, children[i].transform.position)
                    : 0f;

                if (d < bestDistance)
                {
                    bestDistance = d;
                    best = children[i].transform;
                }
            }

            return best != null ? best : root.transform;
        }

        /// <summary>
        /// 目标相对玩家的方位与距离。取不到玩家或目标返回 null，
        /// 调用方据此决定是只说话还是连方向一起说。
        /// </summary>
        public static string Describe(Transform target)
        {
            if (target == null)
            {
                return null;
            }

            XianNiPlayerRig rig = Object.FindObjectOfType<XianNiPlayerRig>();
            if (rig == null)
            {
                return null;
            }

            Vector3 delta = target.position - rig.transform.position;
            delta.y = 0f;

            float distance = delta.magnitude;
            if (distance < 2.5f)
            {
                return "就在近旁";
            }

            // atan2(x, z)：+Z 为 0 度、+X 为 90 度，正好对上八方位表的排法
            float angle = Mathf.Atan2(delta.x, delta.z) * Mathf.Rad2Deg;
            if (angle < 0f)
            {
                angle += 360f;
            }

            int index = Mathf.RoundToInt(angle / 45f) % 8;
            return Compass[index] + " · 约 " + Mathf.RoundToInt(distance) + " 米";
        }
    }
}
