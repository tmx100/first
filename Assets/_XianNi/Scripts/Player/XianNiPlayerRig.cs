using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 挂在 XR Origin 根节点：缓存头显/手柄/角色控制器，并把 PICO 输入转成每帧状态。
    /// </summary>
    // 必须先于消费者执行：interactDown / mountDown 是"按下的那一帧"脉冲，
    // 若传送门或御剑控制器的 Update 先跑，读到的就是上一帧的边沿，脉冲会被丢掉。
    [DefaultExecutionOrder(-10)]
    public class XianNiPlayerRig : MonoBehaviour
    {
        [Header("XR References")]
        public Transform head;
        public Transform leftHand;
        public Transform rightHand;
        public CharacterController controller;
        public GameObject locomotionRoot;
        public Transform swordVisual;

        [Header("Runtime Input (Read Only)")]
        public Vector2 moveAxis;
        public Vector2 turnAxis;
        public float trigger;
        public bool interactDown;
        public bool mountDown;

        [Header("Automation (Editor Only)")]
        [Tooltip("由冒烟测试注入输入，绕过真实设备读取")]
        [System.NonSerialized] public bool injectInput;
        [System.NonSerialized] public Vector2 injectedMoveAxis;
        [System.NonSerialized] public Vector2 injectedTurnAxis;
        [System.NonSerialized] public float injectedTrigger;
        [System.NonSerialized] public bool injectedInteractHeld;
        [System.NonSerialized] public bool injectedMountHeld;

        private bool previousInteract;
        private bool previousMount;

        private void Awake()
        {
            if (head == null)
            {
                Camera cam = GetComponentInChildren<Camera>(true);
                if (cam != null)
                {
                    head = cam.transform;
                }
            }

            if (leftHand == null)
            {
                leftHand = FindDeep(transform, "Left Controller");
            }

            if (rightHand == null)
            {
                rightHand = FindDeep(transform, "Right Controller");
            }

            if (controller == null)
            {
                controller = GetComponent<CharacterController>();
            }

            if (locomotionRoot == null)
            {
                Transform locomotion = FindDeep(transform, "Locomotion");
                if (locomotion != null)
                {
                    locomotionRoot = locomotion.gameObject;
                }
            }

#if UNITY_EDITOR
            // 编辑器下自动挂载键盘驾驶与调试 HUD，避免每次重建场景都要手动加组件。
            // 这两个类整体包在 #if UNITY_EDITOR 内，不会进入 Player 构建。
            if (GetComponent<XianNiEditorDrive>() == null)
            {
                gameObject.AddComponent<XianNiEditorDrive>();
            }

            if (GetComponent<XianNiDebugHud>() == null)
            {
                gameObject.AddComponent<XianNiDebugHud>();
            }
#endif
        }

        private void Update()
        {
            Vector2 leftAxis;
            Vector2 rightAxis;
            bool leftPrimary;
            bool rightPrimary;
            float rightTrigger;

            if (injectInput)
            {
                leftAxis = injectedMoveAxis;
                rightAxis = injectedTurnAxis;
                rightTrigger = injectedTrigger;
                leftPrimary = injectedMountHeld;
                rightPrimary = injectedInteractHeld;
            }
            else
            {
                XianNiXRInput.Read(
                    out leftAxis,
                    out rightAxis,
                    out leftPrimary,
                    out rightPrimary,
                    out rightTrigger);
            }

            moveAxis = leftAxis;
            turnAxis = rightAxis;
            trigger = rightTrigger;

            interactDown = rightPrimary && !previousInteract;
            mountDown = leftPrimary && !previousMount;

            previousInteract = rightPrimary;
            previousMount = leftPrimary;
        }

        public void TeleportTo(Vector3 position, Quaternion rotation)
        {
            if (controller != null)
            {
                controller.enabled = false;
            }

            transform.SetPositionAndRotation(position, rotation);

            if (controller != null)
            {
                controller.enabled = true;
            }

            Physics.SyncTransforms();
        }

        public static Transform FindDeep(Transform root, string name)
        {
            if (root == null)
            {
                return null;
            }

            if (root.name == name)
            {
                return root;
            }

            for (int i = 0; i < root.childCount; i++)
            {
                Transform found = FindDeep(root.GetChild(i), name);
                if (found != null)
                {
                    return found;
                }
            }

            return null;
        }
    }
}
