#if UNITY_EDITOR
using System.Collections;
using System.Text;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace XianNi
{
    /// <summary>
    /// 垂直切片链路冒烟测试（仅编辑器）。
    ///
    /// 通过 XianNiPlayerRig 的输入注入口驱动整条链路，逐段断言：
    /// 地面移动 → 激活传送阵 → 切到剑冢 → 上剑 → 飞行位移 → 转向 → 落地 → 再传送到修魔海。
    ///
    /// 用代码注入而不是模拟键盘，是因为 Input System 走 raw input，
    /// 通过窗口消息投递的按键不会被识别，无法自动化。
    /// </summary>
    public class XianNiSmokeTest : MonoBehaviour
    {
        public const string PrefKey = "XianNi.RunSmokeTest";
        private const string Prefix = "[SMOKE]";

        private int passed;
        private int failed;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void AutoStart()
        {
            if (UnityEditor.EditorPrefs.GetBool(PrefKey, false) == false)
            {
                return;
            }

            UnityEditor.EditorPrefs.SetBool(PrefKey, false);

            GameObject host = new GameObject("~XianNiSmokeTest");
            DontDestroyOnLoad(host);
            host.AddComponent<XianNiSmokeTest>();
        }

        private void Start()
        {
            StartCoroutine(Run());
        }

        private IEnumerator Run()
        {
            yield return new WaitForSeconds(1.5f);
            Log("=== 链路冒烟测试开始 ===");

            XianNiPlayerRig rig = FindObjectOfType<XianNiPlayerRig>();
            if (rig == null)
            {
                Fail("初始化", "场景中没有 XianNiPlayerRig");
                yield break;
            }

            Log("起始场景 " + SceneManager.GetActiveScene().name + "，玩家位置 " + V(rig.transform.position));

            yield return GroundMove(rig);
            yield return PortalTo(rig, XianNiScenes.SwordTomb, "FromMountainGate");
            yield return SwordFlight();
            yield return PortalToLast();

            Log("=== 结果：通过 " + passed + " / 失败 " + failed + " ===");
        }

        // ---------- 1. 地面移动 ----------

        private IEnumerator GroundMove(XianNiPlayerRig rig)
        {
            Vector3 start = rig.transform.position;

            rig.injectInput = true;
            rig.injectedMoveAxis = new Vector2(0f, 1f);
            yield return new WaitForSeconds(1.5f);
            rig.injectedMoveAxis = Vector2.zero;
            yield return null;

            float moved = Vector3.Distance(start, rig.transform.position);
            Check("地面移动", moved > 1f, "位移 " + moved.ToString("0.00") + " m（期望 > 1）");

            // 转向
            Quaternion before = rig.transform.rotation;
            rig.injectedTurnAxis = new Vector2(1f, 0f);
            yield return new WaitForSeconds(0.8f);
            rig.injectedTurnAxis = Vector2.zero;
            yield return null;

            float yaw = Mathf.Abs(Mathf.DeltaAngle(before.eulerAngles.y, rig.transform.rotation.eulerAngles.y));
            Check("转向", yaw > 15f, "偏航 " + yaw.ToString("0.0") + "°（期望 > 15）");
        }

        // ---------- 2. 传送阵 ----------

        private IEnumerator PortalTo(XianNiPlayerRig rig, string targetScene, string targetSpawn)
        {
            XianNiPortal portal = FindPortalFor(targetScene);
            if (portal == null)
            {
                Fail("传送阵", "找不到指向 " + targetScene + " 的传送阵");
                yield break;
            }

            // 站到激活范围内
            Vector3 approach = portal.transform.position;
            approach.y = 0f;
            Vector3 from = portal.transform.position + (Vector3.back * 3f);
            from.y = 0.05f;
            rig.TeleportTo(from, Quaternion.LookRotation(Vector3.forward));
            yield return new WaitForSeconds(0.4f);

            Check("传送阵可激活", !portal.IsActive, "初始应为未激活");

            rig.injectedInteractHeld = true;
            yield return null;
            yield return null;
            rig.injectedInteractHeld = false;
            yield return new WaitForSeconds(0.2f);

            Check("激活传送阵", portal.IsActive, "按交互后 IsActive");

            // 等冷却结束再走入阵心
            yield return new WaitForSeconds(1.6f);

            Vector3 center = portal.transform.position;
            center.y = 0.05f;
            rig.TeleportTo(center, Quaternion.LookRotation(Vector3.forward));

            float waited = 0f;
            while (SceneManager.GetActiveScene().name != targetScene && waited < 10f)
            {
                waited += Time.deltaTime;
                yield return null;
            }

            bool switched = SceneManager.GetActiveScene().name == targetScene;
            Check("切入 " + targetScene, switched, switched ? "耗时 " + waited.ToString("0.0") + " s" : "超时未切换");

            if (!switched)
            {
                yield break;
            }

            // 等出生点定位完成
            yield return new WaitForSeconds(1.5f);

            XianNiPlayerRig fresh = FindObjectOfType<XianNiPlayerRig>();
            Vector3 spawn = fresh != null ? fresh.transform.position : Vector3.zero;
            Log("出生点落位 " + V(spawn) + "（期望 " + targetSpawn + "）");
            Check("出生点有效", fresh != null && Mathf.Abs(spawn.y) < 3f, "垂直偏移 " + spawn.y.ToString("0.00"));

            if (fresh != null)
            {
                fresh.injectInput = true;
                fresh.injectedMoveAxis = Vector2.zero;
                fresh.injectedTurnAxis = Vector2.zero;
            }
        }

        // ---------- 3. 御剑飞行 ----------

        private IEnumerator SwordFlight()
        {
            XianNiPlayerRig rig = FindObjectOfType<XianNiPlayerRig>();
            SwordFlightController flight = rig != null ? rig.GetComponent<SwordFlightController>() : null;

            if (rig == null || flight == null)
            {
                Fail("御剑", "剑冢场景缺少 SwordFlightController");
                yield break;
            }

            if (flight.swordMount == null)
            {
                Fail("剑台引用", "swordMount 为空，无法上剑");
                yield break;
            }

            // 站到剑台附近
            Vector3 mountPos = flight.swordMount.position;
            Vector3 stand = mountPos + Vector3.back * 2.2f;
            stand.y = 0.05f;
            rig.TeleportTo(stand, Quaternion.LookRotation(Vector3.forward));
            rig.injectInput = true;
            yield return new WaitForSeconds(0.4f);

            rig.injectedMountHeld = true;
            yield return null;
            yield return null;
            rig.injectedMountHeld = false;
            yield return new WaitForSeconds(0.2f);

            Check("上剑", flight.IsFlying, "按上剑后 IsFlying");
            Check("上剑后禁用角色控制器", !rig.controller.enabled, "controller.enabled 应为 false");

            // 前飞
            Vector3 airStart = rig.transform.position;
            rig.injectedMoveAxis = new Vector2(0f, 1f);
            yield return new WaitForSeconds(1.5f);
            rig.injectedMoveAxis = Vector2.zero;

            float flown = Vector3.Distance(airStart, rig.transform.position);
            Check("飞行位移", flown > 2f, "位移 " + flown.ToString("0.00") + " m（期望 > 2）");
            Check("飞行速度", flight.CurrentSpeed > 1f, flight.CurrentSpeed.ToString("0.0") + " m/s");

            // 爬升
            float yBefore = rig.transform.position.y;
            rig.injectedTurnAxis = new Vector2(0f, 1f);
            yield return new WaitForSeconds(1.0f);
            rig.injectedTurnAxis = Vector2.zero;
            float climbed = rig.transform.position.y - yBefore;
            Check("飞行爬升", climbed > 1f, "升高 " + climbed.ToString("0.00") + " m（期望 > 1）");

            // 转向
            Quaternion before = rig.transform.rotation;
            rig.injectedTurnAxis = new Vector2(1f, 0f);
            yield return new WaitForSeconds(0.8f);
            rig.injectedTurnAxis = Vector2.zero;
            yield return null;
            float yaw = Mathf.Abs(Mathf.DeltaAngle(before.eulerAngles.y, rig.transform.rotation.eulerAngles.y));
            Check("飞行转向", yaw > 15f, "偏航 " + yaw.ToString("0.0") + "°");

            // 落地
            rig.injectedInteractHeld = true;
            yield return null;
            yield return null;
            rig.injectedInteractHeld = false;
            yield return new WaitForSeconds(0.3f);

            Check("落地", !flight.IsFlying, "IsFlying 应为 false");
            Check("落地后恢复角色控制器", rig.controller.enabled, "controller.enabled 应为 true");
            Check("落地贴地", Mathf.Abs(rig.controller.velocity.y) < 6f, "垂直速度 " + rig.controller.velocity.y.ToString("0.0"));
        }

        // ---------- 4. 再传送到修魔海 ----------

        private IEnumerator PortalToLast()
        {
            XianNiPlayerRig rig = FindObjectOfType<XianNiPlayerRig>();
            if (rig == null)
            {
                yield break;
            }

            XianNiPortal portal = FindPortalFor(XianNiScenes.DevilSea);
            if (portal == null)
            {
                Fail("修魔海传送阵", "剑冢中找不到指向修魔海的传送阵");
                yield break;
            }

            rig.injectInput = true;
            Vector3 from = portal.transform.position + Vector3.back * 3f;
            from.y = 0.05f;
            rig.TeleportTo(from, Quaternion.LookRotation(Vector3.forward));
            yield return new WaitForSeconds(0.4f);

            rig.injectedInteractHeld = true;
            yield return null;
            yield return null;
            rig.injectedInteractHeld = false;
            yield return new WaitForSeconds(1.8f);

            Vector3 center = portal.transform.position;
            center.y = 0.05f;
            rig.TeleportTo(center, Quaternion.LookRotation(Vector3.forward));

            float waited = 0f;
            while (SceneManager.GetActiveScene().name != XianNiScenes.DevilSea && waited < 10f)
            {
                waited += Time.deltaTime;
                yield return null;
            }

            bool ok = SceneManager.GetActiveScene().name == XianNiScenes.DevilSea;
            Check("切入 " + XianNiScenes.DevilSea, ok, ok ? "耗时 " + waited.ToString("0.0") + " s" : "超时未切换");
        }

        // ---------- 工具 ----------

        private static XianNiPortal FindPortalFor(string sceneName)
        {
            XianNiPortal[] all = FindObjectsOfType<XianNiPortal>();
            foreach (XianNiPortal portal in all)
            {
                if (portal != null && portal.targetSceneName == sceneName)
                {
                    return portal;
                }
            }

            return null;
        }

        private void Check(string name, bool ok, string detail)
        {
            if (ok)
            {
                passed++;
                Log("[通过] " + name + " — " + detail);
            }
            else
            {
                failed++;
                Log("[失败] " + name + " — " + detail);
            }
        }

        private void Pass(string name, string detail)
        {
            Check(name, true, detail);
        }

        private void Fail(string name, string detail)
        {
            failed++;
            Log("[失败] " + name + " — " + detail);
        }

        private static void Log(string message)
        {
            Debug.Log(Prefix + " " + message);
        }

        private static string V(Vector3 p)
        {
            return "(" + p.x.ToString("0.0") + ", " + p.y.ToString("0.0") + ", " + p.z.ToString("0.0") + ")";
        }
    }
}
#endif
