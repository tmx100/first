using System.Collections.Generic;
using UnityEngine;
using UnityEngine.XR;
using XRInputDevice = UnityEngine.XR.InputDevice;
using XRCommonUsages = UnityEngine.XR.CommonUsages;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using ISXRController = UnityEngine.InputSystem.XR.XRController;
using ISCommonUsages = UnityEngine.InputSystem.CommonUsages;
#endif

namespace XianNi
{
    /// <summary>
    /// 极简 XR 输入读取，三条来源按优先级串联：
    ///   1. UnityEngine.XR.InputDevices —— PICO 真机 / OpenXR 运行时
    ///   2. Input System 的 XRController —— PC 端 XR Interaction Simulator
    ///   3. 键盘回退 —— 只在前两者都拿不到设备时启用
    ///
    /// 为什么必须分两条读设备的路：模拟器不经过 XR 输入子系统，
    /// 它往 Input System 里注入 XRSimulatedController。用 InputDevices.GetDevicesAtXRNode
    /// 读它永远是空的，这是 XR Interaction Toolkit 明确写过的限制。
    /// </summary>
    public static class XianNiXRInput
    {
        private static readonly List<XRInputDevice> Devices = new List<XRInputDevice>();

        /// <summary>
        /// 强制走键盘。由 XianNiEditorDrive 在编辑器里按开关设置，真机构建恒为 false。
        ///
        /// 为什么需要这个开关，而不是靠"检测不到设备就回退"：
        /// 编辑器里装了 PICO Live Preview 插件时，它会注册
        /// "PICO Live Preview Controller-Left/Right" 两个伪手柄，isValid 恒为 true、
        /// 摇杆恒为零。只要它们还在，ReadFromLegacyXr / ReadFromInputSystem 都会
        /// 抢先返回 true，后面的键盘分支永远执行不到——表现出来就是按 WASD 毫无反应。
        /// 伪设备与真设备在 API 层无法区分，所以只能显式声明"我现在要用键盘"。
        /// </summary>
        public static bool ForceKeyboard;

        /// <summary>
        /// 挂起所有输入。打字时 T/W/A/S/D 是字母，不是移动指令。
        /// 只挂输入、不停帧——问答框开着时世界还得继续渲染。
        /// </summary>
        public static bool Suspend;

        public static void Read(
            out Vector2 leftAxis,
            out Vector2 rightAxis,
            out bool leftPrimary,
            out bool rightPrimary,
            out float rightTrigger)
        {            leftAxis = Vector2.zero;
            rightAxis = Vector2.zero;
            leftPrimary = false;
            rightPrimary = false;
            rightTrigger = 0f;

            // 打开问答输入框时整体挂起：打字时的字母键不该同时驱动角色移动。
            if (Suspend)
            {
                return;
            }

#if ENABLE_INPUT_SYSTEM
            // 显式声明用键盘时，必须先于一切设备读取返回。
            // 编辑器里的 PICO Live Preview 伪手柄会让下面两条设备路径恒为 true，
            // 把键盘回退彻底挡住。
            if (ForceKeyboard)
            {
                ReadKeyboard(out leftAxis, out rightAxis, out leftPrimary, out rightPrimary, out rightTrigger);
                return;
            }
#endif

#if ENABLE_INPUT_SYSTEM
            // 模拟器开着时必须先走 Input System：PICO Live Preview 会注册一个位姿钉在原点的
            // 伪 HMD，isValid 恒为 true，先读 legacy 会把它当成有效设备，读出一片零。
            if (XianNiSimulatorState.Active &&
                ReadFromInputSystem(out leftAxis, out rightAxis, out leftPrimary, out rightPrimary, out rightTrigger))
            {
                return;
            }
#endif

            if (ReadFromLegacyXr(out leftAxis, out rightAxis, out leftPrimary, out rightPrimary, out rightTrigger))
            {
                return;
            }

#if ENABLE_INPUT_SYSTEM
            if (ReadFromInputSystem(out leftAxis, out rightAxis, out leftPrimary, out rightPrimary, out rightTrigger))
            {
                return;
            }

            // 模拟器接管时键盘是它自己的输入源（WASD 推头显），这里再叠一层会让位移翻倍。
            if (XianNiSimulatorState.Active)
            {
                return;
            }

            ReadKeyboard(out leftAxis, out rightAxis, out leftPrimary, out rightPrimary, out rightTrigger);
#endif
        }

        /// <summary>PICO 真机 / 系统 XR 运行时走这里。</summary>
        private static bool ReadFromLegacyXr(
            out Vector2 leftAxis,
            out Vector2 rightAxis,
            out bool leftPrimary,
            out bool rightPrimary,
            out float rightTrigger)
        {
            leftAxis = Vector2.zero;
            rightAxis = Vector2.zero;
            leftPrimary = false;
            rightPrimary = false;
            rightTrigger = 0f;

            XRInputDevice left = GetDevice(XRNode.LeftHand);
            XRInputDevice right = GetDevice(XRNode.RightHand);

            if (!left.isValid && !right.isValid)
            {
                return false;
            }

            if (left.isValid)
            {
                left.TryGetFeatureValue(XRCommonUsages.primary2DAxis, out leftAxis);
                left.TryGetFeatureValue(XRCommonUsages.primaryButton, out leftPrimary);
            }

            if (right.isValid)
            {
                right.TryGetFeatureValue(XRCommonUsages.primary2DAxis, out rightAxis);
                right.TryGetFeatureValue(XRCommonUsages.primaryButton, out rightPrimary);
                right.TryGetFeatureValue(XRCommonUsages.trigger, out rightTrigger);
            }

            return true;
        }

#if ENABLE_INPUT_SYSTEM
        /// <summary>PC 端 XR Interaction Simulator 走这里：设备只存在于 Input System。</summary>
        private static bool ReadFromInputSystem(
            out Vector2 leftAxis,
            out Vector2 rightAxis,
            out bool leftPrimary,
            out bool rightPrimary,
            out float rightTrigger)
        {
            leftAxis = Vector2.zero;
            rightAxis = Vector2.zero;
            leftPrimary = false;
            rightPrimary = false;
            rightTrigger = 0f;

            ISXRController left = InputSystem.GetDevice<ISXRController>(ISCommonUsages.LeftHand);
            ISXRController right = InputSystem.GetDevice<ISXRController>(ISCommonUsages.RightHand);

            if (left == null && right == null)
            {
                return false;
            }

            if (left != null)
            {
                leftAxis = ReadAxis(left, "primary2DAxis");
                leftPrimary = ReadButton(left, "primaryButton");
            }

            if (right != null)
            {
                rightAxis = ReadAxis(right, "primary2DAxis");
                rightPrimary = ReadButton(right, "primaryButton");
                rightTrigger = ReadAxis1D(right, "trigger");
            }

            return true;
        }

        private static Vector2 ReadAxis(UnityEngine.InputSystem.InputDevice device, string control)
        {
            Vector2Control axis = device.TryGetChildControl<Vector2Control>(control);
            return axis != null ? axis.ReadValue() : Vector2.zero;
        }

        private static float ReadAxis1D(UnityEngine.InputSystem.InputDevice device, string control)
        {
            AxisControl axis = device.TryGetChildControl<AxisControl>(control);
            return axis != null ? axis.ReadValue() : 0f;
        }

        private static bool ReadButton(UnityEngine.InputSystem.InputDevice device, string control)
        {
            ButtonControl button = device.TryGetChildControl<ButtonControl>(control);
            return button != null && button.isPressed;
        }

        /// <summary>没有 XR 设备时的编辑器键盘回退（仅在模拟器关闭时使用）。</summary>
        private static void ReadKeyboard(
            out Vector2 leftAxis,
            out Vector2 rightAxis,
            out bool leftPrimary,
            out bool rightPrimary,
            out float rightTrigger)
        {
            leftAxis = Vector2.zero;
            rightAxis = Vector2.zero;
            leftPrimary = false;
            rightPrimary = false;
            rightTrigger = 0f;

            Keyboard keyboard = Keyboard.current;
            if (keyboard == null)
            {
                return;
            }

            if (keyboard.wKey.isPressed) leftAxis.y += 1f;
            if (keyboard.sKey.isPressed) leftAxis.y -= 1f;
            if (keyboard.dKey.isPressed) leftAxis.x += 1f;
            if (keyboard.aKey.isPressed) leftAxis.x -= 1f;
            if (keyboard.eKey.isPressed) rightAxis.x += 1f;
            if (keyboard.qKey.isPressed) rightAxis.x -= 1f;

            // 升降：右摇杆 Y。缺这两个键位时御剑只能平飞，无法验证离地与落地。
            if (keyboard.spaceKey.isPressed) rightAxis.y += 1f;
            if (keyboard.leftCtrlKey.isPressed || keyboard.cKey.isPressed) rightAxis.y -= 1f;

            if (keyboard.rKey.isPressed) rightPrimary = true;
            if (keyboard.fKey.isPressed) leftPrimary = true;
            if (keyboard.leftShiftKey.isPressed) rightTrigger = 1f;

            leftAxis = Vector2.ClampMagnitude(leftAxis, 1f);
            rightAxis = Vector2.ClampMagnitude(rightAxis, 1f);
        }
#endif

        private static XRInputDevice GetDevice(XRNode node)
        {
            Devices.Clear();
            InputDevices.GetDevicesAtXRNode(node, Devices);
            return Devices.Count > 0 ? Devices[0] : default(XRInputDevice);
        }
    }
}
