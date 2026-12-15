#if UNITY_EDITOR
using UnityEditor;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.XR.Interaction.Toolkit.Inputs.Simulation;

namespace XianNi
{
    /// <summary>
    /// 编辑器 Play 时注入 XR Interaction Simulator，用键鼠模拟 PICO 头显与双手柄。
    ///
    /// 背景：之前只有 XianNiEditorDrive 那套"键盘直接改 transform"的回退。
    /// 它能走能转，但走的是旁路，绕开了 XRI 的 Locomotion 与交互层，
    /// 所以抓取、射线、扳机这些真机行为一条都验证不到。
    ///
    /// 模拟器走的是正路：往 Input System 里注入 XRSimulatedHMD 和两个
    /// XRSimulatedController，XRI 的 TrackedPoseDriver / ActionBasedController
    /// 照常读它们，等于在 PC 上跑通了整条 VR 输入链路。
    ///
    /// 注意：它不能替代真机验收。手柄位姿是键盘编出来的，手势精度、
    /// 追踪抖动、性能预算仍然只能在 PICO 上测。
    /// </summary>
    public static class XianNiSimulatorBootstrap
    {
        /// <summary>EditorPrefs 开关，菜单「仙逆/PC 模拟器/启用」可切换，不必改场景。</summary>
        public const string PrefKey = "XianNi.UseInteractionSimulator";

        private const string PrefabPath =
            "Assets/Samples/XR Interaction Toolkit/3.2.2-t2/XR Interaction Simulator/XR Interaction Simulator.prefab";

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Boot()
        {
            XianNiSimulatorState.Active = false;

            // 默认关闭：日常在 PC 上验内容用键盘驾驶（WASD 直接走）更顺手。
            // 需要验证 XRI 交互链路时，从菜单「仙逆/PC 模拟器/启用键鼠模拟 VR」打开。
            if (!EditorPrefs.GetBool(PrefKey, false))
            {
                Debug.Log("[XianNi] PC 模拟器未启用，走键盘驾驶（WASD 移动 / QE 转向 / 空格 Ctrl 升降）。");
                return;
            }

            // 场景里已经手动放过一个就不再重复注入，避免两个模拟器抢同一批设备。
            if (XRInteractionSimulator.instance != null)
            {
                XianNiSimulatorState.Active = true;
                return;
            }

            GameObject prefab = AssetDatabase.LoadAssetAtPath<GameObject>(PrefabPath);
            if (prefab == null)
            {
                Debug.LogWarning(
                    "[XianNi] 找不到 XR Interaction Simulator 预制体，回退到键盘驾驶。\n" +
                    "修复：Package Manager > XR Interaction Toolkit > Samples > XR Interaction Simulator > Import。\n" +
                    "期望路径：" + PrefabPath);
                return;
            }

            GameObject instance = Object.Instantiate(prefab);
            instance.name = "XR Interaction Simulator";
            Object.DontDestroyOnLoad(instance);

            // 一次性摘除会被 PICO 插件反弹，交给常驻清理组件持续收。
            if (instance.GetComponent<XianNiSimulatorDeviceCleaner>() == null)
            {
                instance.AddComponent<XianNiSimulatorDeviceCleaner>();
            }

            DisableXrDisplay();

            XianNiSimulatorState.Active = true;
            Debug.Log("[XianNi] PC 模拟器已启用：WASD 移动头显，鼠标右键拖拽转头，Tab 切换左右手。");
        }

        /// <summary>
        /// 关掉 XR 显示子系统，只留 Input System 层的模拟设备。
        ///
        /// PC 上的 loader（OpenXR 没有 runtime、PICO Live Preview 只有半个实现）
        /// 会建出 XRDisplaySubsystem，但 GetRenderPassCount 和 GetRenderPass 对不上，
        /// URP 的 XRSystem.CreateDefaultLayout 每帧抛 IndexOutOfRangeException，
        /// 日志刷屏且相机渲染不可信。
        ///
        /// 模拟器并不需要这个子系统：它注入的是 XRSimulatedHMD / XRSimulatedController
        /// 两个 Input System 设备，TrackedPoseDriver 和 ActionBasedController 读的是
        /// InputAction，与 XR 显示无关。关掉之后 URP 走普通渲染，反而干净。
        ///
        /// 需要 PC 串流（PICO 互联 / SteamVR）时，把菜单「仙逆/PC 模拟器/关闭」打开，
        /// 这条路径不执行，XR 显示照常由 loader 提供。
        /// </summary>
        private static void DisableXrDisplay()
        {
            if (!UnityEngine.XR.XRSettings.enabled)
            {
                return;
            }

            UnityEngine.XR.XRSettings.enabled = false;
            Debug.Log("[XianNi] 已关闭 XR 显示子系统（PC 模拟只需要 Input System 设备）。");
        }
    }

    /// <summary>菜单入口：一键开关 PC 模拟器，下次 Play 生效。</summary>
    /// <remarks>
    /// 菜单名里必须写清"用键鼠假扮手柄"，不能只写"键鼠模拟"。
    /// 后者会被理解成"用键盘走路"，一旦误开，相机就交给模拟 HMD，
    /// 位姿被推离角色（实测偏 0.35~2.4 米），画面看起来像浮在空中。
    /// </remarks>
    public static class XianNiSimulatorMenu
    {
        [MenuItem("仙逆/PC 模拟器/启用 XR 手柄模拟（用键鼠假扮手柄 · 会接管相机）")]
        private static void Enable()
        {
            EditorPrefs.SetBool(XianNiSimulatorBootstrap.PrefKey, true);
            Debug.Log("[XianNi] 已启用 XR 手柄模拟（演示用）。注意：相机会交给模拟 HMD，不再跟随角色，按 WASD 只平移虚拟头显。");
        }

        [MenuItem("仙逆/PC 模拟器/启用 XR 手柄模拟（用键鼠假扮手柄 · 会接管相机）", true)]
        private static bool EnableValidate()
        {
            return !EditorPrefs.GetBool(XianNiSimulatorBootstrap.PrefKey, false);
        }

        [MenuItem("仙逆/PC 模拟器/关闭，回到键盘驾驶（正常走路）")]
        private static void Disable()
        {
            EditorPrefs.SetBool(XianNiSimulatorBootstrap.PrefKey, false);
            Debug.Log("[XianNi] 已关闭 XR 手柄模拟，改走 XianNiEditorDrive 键盘驾驶，下次 Play 生效。");
        }

        [MenuItem("仙逆/PC 模拟器/关闭，回到键盘驾驶（正常走路）", true)]
        private static bool DisableValidate()
        {
            return EditorPrefs.GetBool(XianNiSimulatorBootstrap.PrefKey, false);
        }
    }
}
#endif
