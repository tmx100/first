#if UNITY_EDITOR
using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 编辑器调试 HUD：显示当前场景、驾驶模式、御剑状态、速度，
    /// 以及最近可交互目标的距离与操作提示。
    /// 只在编辑器下存在，真机构建不参与编译。
    /// </summary>
    [DefaultExecutionOrder(60)]
    public class XianNiDebugHud : MonoBehaviour
    {
        public bool visible = true;

        private XianNiPlayerRig rig;
        private SwordFlightController flight;
        private XianNiEditorDrive drive;
        private XianNiSceneBootstrap bootstrap;

        private XianNiPortal[] portals;
        private XianNiSpiritStone[] stones;
        private Transform swordMount;
        private GUIStyle panelStyle;
        private GUIStyle textStyle;
        private Texture2D panelTexture;

        private void Start()
        {
            rig = GetComponent<XianNiPlayerRig>();
            flight = GetComponent<SwordFlightController>();
            drive = GetComponent<XianNiEditorDrive>();
        }

        private void Update()
        {
            if (portals == null || portals.Length == 0)
            {
                portals = FindObjectsOfType<XianNiPortal>();
            }

            if (swordMount == null && flight != null)
            {
                swordMount = flight.swordMount;
            }

            if (bootstrap == null)
            {
                bootstrap = FindObjectOfType<XianNiSceneBootstrap>();
            }
        }

        private void OnGUI()
        {
            if (!visible)
            {
                return;
            }

            EnsureStyles();

            float width = 336f;
            GUILayout.BeginArea(new Rect(12f, 12f, width, 322f), panelStyle);

            string sceneName = bootstrap != null && !string.IsNullOrEmpty(bootstrap.displayName)
                ? bootstrap.displayName
                : "未加载引导";

            GUILayout.Label("仙逆 · 垂直切片调试", textStyle);
            GUILayout.Label("场景：" + sceneName, textStyle);
            GUILayout.Label("目标：" + XianNiGoal.Summary(), textStyle);
            GUILayout.Label("驾驶：" + (drive != null && drive.KeyboardMode ? "键盘（无 XR 设备）" : "XR 手柄"), textStyle);

            if (flight != null && flight.IsFlying)
            {
                GUILayout.Label(
                    "状态：御剑飞行   速度 " + flight.CurrentSpeed.ToString("0.0") + " m/s",
                    textStyle);
            }
            else
            {
                GUILayout.Label("状态：地面行走", textStyle);
            }

            GUILayout.Label("上剑：" + BuildMountStatus(), textStyle);

            GUILayout.Label("", textStyle);
            GUILayout.Label(BuildHint(), textStyle);
            GUILayout.Label("", textStyle);
            GUILayout.Label("WASD 移动   QE 转向   空格 跳/升   Ctrl 降", textStyle);
            GUILayout.Label("F 上剑   R 交互·下剑   Shift 加速", textStyle);

            GUILayout.EndArea();
        }

        private string BuildMountStatus()
        {
            if (flight == null)
            {
                return "本场景无御剑控制器（F 不可用）";
            }

            if (flight.IsFlying)
            {
                return "已御剑，按 R 落地";
            }

            if (swordMount == null)
            {
                return "本场景无剑台（F 不可用）";
            }

            if (rig == null)
            {
                return "缺少 XianNiPlayerRig";
            }

            float distance = Vector3.Distance(rig.transform.position, swordMount.position);
            if (distance <= flight.mountRange)
            {
                return "按 F 上剑（剑台 " + distance.ToString("0.0") + " m）";
            }

            return "走到剑台旁按 F（" + distance.ToString("0.0") + " m，需 ≤ "
                + flight.mountRange.ToString("0.0") + " m）";
        }

        private string BuildHint()
        {
            if (rig == null)
            {
                return "提示：缺少 XianNiPlayerRig";
            }

            if (flight != null && flight.IsFlying)
            {
                return "提示：按 R 落地";
            }

            XianNiSpiritStone nearStone = NearestStone();
            if (nearStone != null)
            {
                return "提示：按 R 拾取灵石";
            }

            if (swordMount != null && flight != null)
            {
                float mountDistance = Vector3.Distance(rig.transform.position, swordMount.position);
                if (mountDistance <= flight.mountRange)
                {
                    return "提示：按 F 踏上飞剑";
                }
            }

            XianNiPortal nearest = null;
            float nearestDistance = float.MaxValue;

            if (portals != null)
            {
                foreach (XianNiPortal portal in portals)
                {
                    if (portal == null)
                    {
                        continue;
                    }

                    Vector3 delta = rig.transform.position - portal.transform.position;
                    delta.y = 0f;
                    float distance = delta.magnitude;

                    if (distance < nearestDistance)
                    {
                        nearestDistance = distance;
                        nearest = portal;
                    }
                }
            }

            if (nearest == null)
            {
                return "提示：本场景无传送阵";
            }

            if (nearest.IsActive)
            {
                return nearestDistance <= nearest.enterRange
                    ? "提示：正进入传送阵…"
                    : "提示：传送阵已激活，走入阵心（" + nearestDistance.ToString("0.0") + " m）";
            }

            if (nearestDistance <= nearest.activateRange)
            {
                return "提示：按 R 激活传送阵（" + nearestDistance.ToString("0.0") + " m）";
            }

            return "提示：靠近传送阵后按 R 激活（" + nearestDistance.ToString("0.0") + " m）";
        }

        private XianNiSpiritStone NearestStone()
        {
            if (rig == null)
            {
                return null;
            }

            if (stones == null || stones.Length == 0)
            {
                stones = FindObjectsOfType<XianNiSpiritStone>();
            }

            XianNiSpiritStone nearest = null;
            float best = float.MaxValue;

            foreach (XianNiSpiritStone stone in stones)
            {
                if (stone == null)
                {
                    continue;
                }

                Vector3 delta = rig.transform.position - stone.transform.position;
                delta.y = 0f;
                float distance = delta.magnitude;
                if (distance <= stone.pickupRange && distance < best)
                {
                    best = distance;
                    nearest = stone;
                }
            }

            return nearest;
        }

        private void EnsureStyles()
        {
            if (panelStyle != null)
            {
                return;
            }

            panelTexture = new Texture2D(1, 1);
            panelTexture.SetPixel(0, 0, new Color(0.05f, 0.07f, 0.09f, 0.78f));
            panelTexture.Apply();

            panelStyle = new GUIStyle(GUI.skin.box);
            panelStyle.normal.background = panelTexture;
            panelStyle.padding = new RectOffset(12, 12, 10, 10);

            textStyle = new GUIStyle(GUI.skin.label);
            textStyle.fontSize = 13;
            textStyle.normal.textColor = new Color(0.88f, 0.94f, 0.96f);
            textStyle.wordWrap = false;
        }
    }
}
#endif
