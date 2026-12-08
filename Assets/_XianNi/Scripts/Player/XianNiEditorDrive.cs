#if UNITY_EDITOR
using UnityEditor;
using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 编辑器键鼠调试驾驶层。
    ///
    /// 背景：地面移动原本完全依赖 XRI 的 Locomotion Provider（监听 Input Action），
    /// 键盘 WASD 不会触发那套 Action，所以在 PC 上按 Play 人站着不动，
    /// 「走到传送阵前」这个前置条件根本达不成，御剑 / 传送链路无法验证。
    ///
    /// 本组件在检测不到 XR 设备时接管地面移动与转向，并关闭 XRI Locomotion
    /// 避免两套位移叠加。真机构建时整个文件不参与编译（XianNiPlayerRig 仅在
    /// 编辑器下挂载它）。
    /// </summary>
    [DefaultExecutionOrder(50)]
    public class XianNiEditorDrive : MonoBehaviour
    {
        [Header("Keyboard Drive")]
        [Tooltip("开启后由键盘接管地面移动与转向；接真/串流头显时应关闭")]
        public bool keyboardDrive = true;

        public float walkSpeed = 3.4f;
        public float turnSpeed = 90f;
        public float gravity = -20f;

        [Tooltip("键盘模式下模拟的站立眼高")]
        public float eyeHeight = 1.65f;

        public bool KeyboardMode { get; private set; }

        private XianNiPlayerRig rig;
        private CharacterController controller;
        private SwordFlightController flight;
        private float verticalVelocity;
        private bool xrDisplayReported;
        private bool jumpHeld;

        /// <summary>
        /// 全局开关（编辑器偏好），优先于组件字段，方便菜单一键切换而不用重建场景。
        ///
        /// 为什么不做自动探测：PICO Live Preview 插件会注册一个名为
        /// "PICO Live Preview HMD" 的伪设备，isTracked 恒为 true、位姿钉在原点，
        /// 与真串流头显无法区分。XRSettings.isDeviceActive 也只能说明 Loader 挂上了。
        /// 与其猜，不如显式声明。
        /// </summary>
        public const string PrefKey = "XianNi.KeyboardDrive";

        private void Start()
        {
            rig = GetComponent<XianNiPlayerRig>();
            controller = GetComponent<CharacterController>();
            flight = GetComponent<SwordFlightController>();

            // 模拟器接管时让位：它是往 Input System 注入真实 XR 设备，
            // XRI 的 Locomotion 会照常响应。这里再抢位移就是两套一起推。
            KeyboardMode = !XianNiSimulatorState.Active && EditorPrefs.GetBool(PrefKey, keyboardDrive);

            // 键盘模式下必须显式声明，否则会被 PICO Live Preview 的伪手柄抢先返回，
            // 键盘分支永远轮不到（表现为按 WASD 毫无反应）。
            XianNiXRInput.ForceKeyboard = KeyboardMode;

            if (KeyboardMode)
            {
                DisableHeadTracking();
                EnsureXrDisplayOff();
            }

            GameObject locomotion = rig != null ? rig.locomotionRoot : null;
            if (locomotion == null)
            {
                Transform found = XianNiPlayerRig.FindDeep(transform, "Locomotion");
                if (found != null)
                {
                    locomotion = found.gameObject;
                }
            }

            if (locomotion != null)
            {
                // 键盘模式下关掉 XRI Locomotion，避免两套位移叠加；
                // 交给 XRI 时必须确保它是激活的（可能被上一次键盘模式关掉了）。
                locomotion.SetActive(!KeyboardMode);
            }

            Debug.Log(KeyboardMode
                ? "[XianNi] 键盘驾驶模式：WASD 移动，QE 转向，空格/Ctrl 升降，F 上剑，R 交互。"
                : XianNiSimulatorState.Active
                    ? "[XianNi] PC 模拟器模式：头显/手柄由 XR Interaction Simulator 注入，键盘驾驶已让位。"
                    : "[XianNi] XRI 移动模式：手柄驱动，键盘驾驶已关闭。");
        }

        private void Update()
        {
            // 眼高与驱动模式无关：模拟器的 HMD 位姿恒为零，PC 上没有真实的站立高度，
            // 只能靠 Camera Offset 抬。它和 TrackedPoseDriver 写的是不同节点
            // （后者写 head，这里写 head 的父级），不会互相覆盖。
            ApplyEyeHeight();

            if (!KeyboardMode || rig == null)
            {
                return;
            }

            EnsureXrDisplayOff();

            // 飞行时由 SwordFlightController 直接改 transform.position，
            // 且 CharacterController 已被禁用，这里必须让位。
            if (flight != null && flight.IsFlying)
            {
                return;
            }

            if (controller == null || !controller.enabled)
            {
                return;
            }

            if (Mathf.Abs(rig.turnAxis.x) > 0.05f)
            {
                transform.Rotate(0f, rig.turnAxis.x * turnSpeed * Time.deltaTime, 0f, Space.World);
            }

            Vector3 forward = rig.head != null ? rig.head.forward : transform.forward;
            forward = Vector3.ProjectOnPlane(forward, Vector3.up);
            if (forward.sqrMagnitude < 0.001f)
            {
                forward = transform.forward;
            }

            forward.Normalize();
            Vector3 right = Vector3.Cross(Vector3.up, forward).normalized;

            Vector3 planar = forward * rig.moveAxis.y + right * rig.moveAxis.x;
            if (planar.sqrMagnitude > 1f)
            {
                planar.Normalize();
            }

            if (controller.isGrounded && verticalVelocity < 0f)
            {
                verticalVelocity = -2f;
            }

            // 地面按空格起跳。ReadKeyboard 把空格映射到 turnAxis.y（+1）、Ctrl 映射到 -1，
            // 但这根轴原本只给御剑飞行用，地面行走完全不吃它——所以按空格毫无反馈，
            // 玩家会以为"除了移动其他键都坏了"。这里补一个起跳，顺带验证竖向通道。
            if (controller.isGrounded && rig.turnAxis.y > 0.5f)
            {
                if (!jumpHeld)
                {
                    verticalVelocity = 4.6f;
                    jumpHeld = true;
                    Debug.Log("[XianNi] 起跳（空格）。");
                }
            }
            else if (rig.turnAxis.y < 0.5f)
            {
                jumpHeld = false;
            }

            verticalVelocity += gravity * Time.deltaTime;

            Vector3 motion = planar * walkSpeed + Vector3.up * verticalVelocity;
            controller.Move(motion * Time.deltaTime);
        }

        private void LateUpdate()
        {
            if (!KeyboardMode || rig == null || rig.head == null)
            {
                return;
            }

            // 兜底：驱动即使被关掉，残留位姿仍会留在 transform 上。
            // 把头部钉回 Camera Offset 原点，保证镜头永远和角色重合。
            if (rig.head.localPosition != Vector3.zero)
            {
                rig.head.localPosition = Vector3.zero;
            }

            if (rig.head.localRotation != Quaternion.identity)
            {
                rig.head.localRotation = Quaternion.identity;
            }
        }

        /// <summary>
        /// 关掉 XR 显示。这是"Game 视图只剩天空和地面"的真正原因，不是相机高度问题。
        ///
        /// 编辑器装了 PICO Live Preview 后，Unity 会加载 "PICO LP Display" 这个
        /// 显示子系统，Camera.stereoEnabled 变成 true，Game 视图走立体渲染路径
        /// （工具栏那个 Left Eye 就是它）。这条路径没有真实 runtime 支撑，
        /// 渲染矩阵是残缺的，画面里只剩天空盒与雾化的地面，几何体全被裁掉。
        ///
        /// 但相机直出（ScreenCapture / Camera.Render）不走这条路，所以用工具截的图
        /// 一切正常——这就是"我截的图和你看到的完全不一样"的来源。
        ///
        /// 修法：直接 Stop() 掉 XRDisplaySubsystem，强制单目渲染。
        /// 真机构建是 Android 且不编译本文件；PC 串流时需要立体，届时菜单切到
        /// XR 模式（KeyboardMode=false）即可，这里不会误关。
        /// </summary>
        private void EnsureXrDisplayOff()
        {
            var displays = new System.Collections.Generic.List<UnityEngine.XR.XRDisplaySubsystem>();
            UnityEngine.SubsystemManager.GetSubsystems(displays);

            bool stoppedAny = false;

            foreach (UnityEngine.XR.XRDisplaySubsystem display in displays)
            {
                if (display == null || !display.running)
                {
                    continue;
                }

                // 注意不能写 XRSettings.enabled = false：该属性已废弃，赋值是空操作
                // （控制台只会回一句 deprecated 警告，stereoEnabled 依然是 true）。
                // 必须直接停掉显示子系统，相机的 stereoEnabled 才会跟着变回 false。
                display.Stop();
                stoppedAny = true;
            }

            if (stoppedAny && !xrDisplayReported)
            {
                xrDisplayReported = true;
                Debug.Log("[XianNi] 键盘模式：已停止 XR 显示子系统，Game 视图改回单目渲染。");
            }
        }

        /// <summary>
        /// 断开头显位姿驱动。
        ///
        /// 编辑器装了 PICO Live Preview 时，它会注册 "PICO Live Preview HMD"，
        /// TrackedPoseDriver 每帧把它的位姿写进 Main Camera。实测 head 的
        /// localPosition 跑到 (2.40, 0.00, 0.68)——镜头被推出角色体外 2.4 米，
        /// 甚至漂到空中，用户看到的"站在天空上"就是这么来的。
        ///
        /// 伪设备与真串流头显在 API 层无法区分（isTracked 恒为 true、
        /// XRSettings.isDeviceActive 也只表示 Loader 挂上了），所以键盘模式下
        /// 直接按类型名关驱动，不去识别假设备。
        /// </summary>
        private void DisableHeadTracking()
        {
            if (rig == null || rig.head == null)
            {
                return;
            }

            int disabled = 0;

            foreach (MonoBehaviour behaviour in rig.head.GetComponents<MonoBehaviour>())
            {
                if (behaviour == null)
                {
                    continue;
                }

                if (behaviour.GetType().Name == "TrackedPoseDriver")
                {
                    behaviour.enabled = false;
                    disabled++;
                }
            }

            Debug.Log("[XianNi] 键盘模式：已断开头部追踪驱动 " + disabled + " 个。");
        }

        /// <summary>
        /// 无头显时 TrackedPoseDriver 不会提供头部位置，Main Camera 会停在原点，
        /// 结果眼睛贴在地面上。这里把 Camera Offset 抬到站立眼高。
        /// 只改 Camera Offset 而不改 Main Camera，避免和追踪驱动抢同一个 transform。
        /// </summary>
        private void ApplyEyeHeight()
        {
            if (rig == null || rig.head == null)
            {
                return;
            }

            Transform camOffset = rig.head.parent;
            if (camOffset == null || camOffset == transform)
            {
                return;
            }

            Vector3 local = camOffset.localPosition;
            if (Mathf.Abs(local.y - eyeHeight) < 0.005f)
            {
                return;
            }

            camOffset.localPosition = new Vector3(local.x, eyeHeight, local.z);
        }
    }
}
#endif
