#if UNITY_EDITOR
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;

namespace XianNi
{
    /// <summary>
    /// 在 PC 模拟器启用期间，持续摘掉 PICO Live Preview 注册的伪头显/伪手柄。
    ///
    /// 为什么不能在 XianNiSimulatorBootstrap 里一次性摘完：那会儿刚 Instantiate，
    /// 模拟器自己的设备还在注册，而 PICO 插件也会在随后的帧把伪设备加回来。
    /// 实测一次性摘除会被"反弹"，所以这里等几帧后再摘，并且常驻监听设备变化。
    ///
    /// 伪设备占着 LeftHand / RightHand 两个 usage，会让
    /// InputSystem.GetDevice&lt;XRController&gt;(LeftHand) 和 XRI 的
    /// &lt;XRController&gt;{LeftHand} 绑定都落到它身上——位姿恒为零、摇杆恒为零，
    /// 表现为"手柄模型在动，但摇杆推不动人"。
    /// </summary>
    [DefaultExecutionOrder(1000)]
    public class XianNiSimulatorDeviceCleaner : MonoBehaviour
    {
        private const string StalePrefix = "PICO Live Preview";

        private readonly List<InputDevice> stale = new List<InputDevice>();
        private int settleFrames;
        private bool hooked;

        private void OnEnable()
        {
            InputSystem.onDeviceChange += OnDeviceChange;
            hooked = true;
            settleFrames = 0;
        }

        private void OnDisable()
        {
            if (hooked)
            {
                InputSystem.onDeviceChange -= OnDeviceChange;
                hooked = false;
            }
        }

        private void Update()
        {
            // 前几帧让模拟器把自己的设备注册完，之后再开始摘。
            if (settleFrames < 3)
            {
                settleFrames++;
                return;
            }

            Sweep();
        }

        private void OnDeviceChange(InputDevice device, InputDeviceChange change)
        {
            if (change == InputDeviceChange.Added && IsStale(device))
            {
                // 插件刚加回来，下一帧 Update 收掉即可，避免在回调里改设备列表。
                settleFrames = Mathf.Max(settleFrames, 2);
            }
        }

        private void Sweep()
        {
            stale.Clear();
            foreach (InputDevice device in InputSystem.devices)
            {
                if (IsStale(device))
                {
                    stale.Add(device);
                }
            }

            foreach (InputDevice device in stale)
            {
                Debug.Log("[XianNi] 移除抢占设备：" + device.displayName);
                InputSystem.RemoveDevice(device);
            }
        }

        private static bool IsStale(InputDevice device)
        {
            return device != null &&
                   device.displayName != null &&
                   device.displayName.StartsWith(StalePrefix);
        }
    }
}
#endif
