using UnityEngine;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace XianNi
{
    /// <summary>
    /// 伴生兽本体。一团悬浮的灵光：青色核心、三片旋转光刃、一条摆动的尾丝。
    ///
    /// 为什么不用"兽"的形状：程序化生成四足动物必然是一堆方块拼出来的
    /// 塑料玩具，而灵光形态用球和薄片就成立——在低多边形场景里，
    /// 一个能看出"这是灵物"的发光体，比一只拼错比例的兽可信得多。
    ///
    /// 它是唯一能点的东西：鼠标左键或手柄扳机指向它，就打开问答。
    /// 跟随用 SmoothDamp（临界阻尼），普通 lerp 跟得太硬，像挂了根杆子。
    /// </summary>
    [DefaultExecutionOrder(195)]
    public class XianNiCompanion : MonoBehaviour
    {
        // 站位：往右下偏。第一版按"头前偏右 0.44、抬高 0.06"放过一次，
        // 结果它正压在视线中央、挡着牌坊——1.55 米处偏 0.44 米只有 16 度，
        // 头显里那点角度根本不算"旁边"。
        private const float FollowDistance = 1.62f;
        private const float FollowSide = 0.62f;
        private const float FollowHeight = -0.20f;
        private const float SmoothTime = 0.26f;
        private const float PickRange = 25f;

        private static XianNiCompanion instance;

        private Transform core;
        private Transform blades;
        private Transform tail;
        private SphereCollider picker;
        private Material glowMaterial;
        private Light glow;

        private Vector3 velocity;
        private float bobPhase;
        private float pulse;
        private float speakingBoost;
        private bool hovering;

        private static readonly Vector3 CoreBaseScale = new Vector3(0.15f, 0.175f, 0.15f);

        /// <summary>
        /// 取单例，取不到就地补一个。
        ///
        /// 早先这是个裸字段。编辑器里改了脚本会走域重载，静态引用被抹掉，
        /// 而场景已经在跑，RuntimeInitializeOnLoadMethod 不会再触发一次——
        /// 于是灵兽从"还在飘着"变成"引用是 null"，问答、点击全部静默失效，
        /// 面板上却看不出任何异常。自愈一次，比要求重开 play 划算得多。
        /// </summary>
        public static XianNiCompanion Instance
        {
            get
            {
                if (instance == null && Application.isPlaying)
                {
                    Ensure();
                }

                return instance;
            }
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Bootstrap()
        {
            Ensure();
        }

        private static void Ensure()
        {
            if (instance != null)
            {
                return;
            }

            GameObject host = new GameObject("XianNiCompanion");
            DontDestroyOnLoad(host);
            instance = host.AddComponent<XianNiCompanion>();
        }

        private void Awake()
        {
            if (instance != null && instance != this)
            {
                Destroy(gameObject);
                return;
            }

            instance = this;
            Build();
        }

        private void Build()
        {
            transform.position = SpawnPosition();

            Color soul = new Color(0.34f, 0.86f, 0.95f);
            glowMaterial = MakeGlowMaterial(soul);

            // 核心：一颗压扁的球，微微拉长，看起来像有向性
            GameObject coreObject = MakeShape(PrimitiveType.Sphere, "Core", transform);
            coreObject.transform.localScale = CoreBaseScale;
            core = coreObject.transform;

            // 三片光刃：交叉的薄板，绕 Y 轴自转。
            // 每片再压一点俯仰角，正面看才不是三条平行的线。
            GameObject bladesObject = new GameObject("Blades");
            bladesObject.transform.SetParent(transform, false);
            blades = bladesObject.transform;

            for (int i = 0; i < 3; i++)
            {
                GameObject blade = MakeShape(PrimitiveType.Cube, "Blade_" + i, blades);
                blade.transform.localScale = new Vector3(0.52f, 0.008f, 0.030f);
                blade.transform.localRotation = Quaternion.Euler(i * 12f - 12f, i * 60f, 0f);
                blade.transform.localPosition = new Vector3(0f, -0.02f + i * 0.018f, 0f);
            }

            // 尾丝：三颗渐小的珠子，做拖尾
            GameObject tailObject = new GameObject("Tail");
            tailObject.transform.SetParent(transform, false);
            tail = tailObject.transform;

            for (int i = 0; i < 3; i++)
            {
                GameObject bead = MakeShape(PrimitiveType.Sphere, "Bead_" + i, tail);
                float size = 0.055f - i * 0.013f;
                bead.transform.localScale = Vector3.one * size;
                bead.transform.localPosition = new Vector3(0f, -0.13f - i * 0.085f, 0f);
            }

            // 拾取用的碰撞体：比视觉大一圈，玩家不用瞄准也能点中
            picker = gameObject.AddComponent<SphereCollider>();
            picker.radius = 0.42f;
            picker.center = Vector3.zero;
            picker.isTrigger = true;

            // 一盏很弱的点光，让它在暗处也能自己亮出来
            GameObject lightObject = new GameObject("Glow");
            lightObject.transform.SetParent(transform, false);
            glow = lightObject.AddComponent<Light>();
            glow.type = LightType.Point;
            glow.color = soul;
            glow.range = 3.2f;
            glow.intensity = 0.9f;
            glow.shadows = LightShadows.None;
        }

        private static Vector3 SpawnPosition()
        {
            XianNiPlayerRig rig = Object.FindObjectOfType<XianNiPlayerRig>();
            if (rig == null || rig.head == null)
            {
                return new Vector3(0f, 1.5f, 0f);
            }

            return Desired(rig);
        }

        private static Vector3 Desired(XianNiPlayerRig rig)
        {
            Transform head = rig.head != null ? rig.head : rig.transform;
            Vector3 forward = head.forward;
            forward.y = 0f;
            if (forward.sqrMagnitude < 0.001f)
            {
                forward = rig.transform.forward;
                forward.y = 0f;
            }

            forward.Normalize();
            Vector3 right = Vector3.Cross(Vector3.up, forward);

            // 始终偏右：正前方是玩家的视线，灵兽蹲在那里只会挡路
            return head.position
                + forward * FollowDistance
                + right * FollowSide
                + Vector3.up * FollowHeight;
        }

        private void LateUpdate()
        {
            float dt = Time.deltaTime;

            Camera camera = Camera.main;
            if (camera != null)
            {
                UpdateHover(camera);
            }

            XianNiPlayerRig rig = Object.FindObjectOfType<XianNiPlayerRig>();
            if (rig != null)
            {
                transform.position = Vector3.SmoothDamp(transform.position, Desired(rig), ref velocity, SmoothTime);
            }

            // 待机浮动：振幅很小，只为让它别像钉在空中
            bobPhase += dt * 1.35f;
            float bob = Mathf.Sin(bobPhase) * 0.035f;

            // 说话时更活跃：光刃转快、核心变亮。这是"它在听你说话"的唯一视觉证据
            bool speaking = XianNiSystemNotice.IsShowing || XianNiAskBox.IsOpen;
            speakingBoost = Mathf.MoveTowards(speakingBoost, speaking ? 1f : 0f, dt * 3.2f);

            if (pulse > 0f)
            {
                pulse = Mathf.Max(0f, pulse - dt * 2.4f);
            }

            if (blades != null)
            {
                blades.Rotate(0f, dt * (70f + speakingBoost * 90f + pulse * 220f), 0f, Space.Self);
                blades.localPosition = new Vector3(0f, bob, 0f);

                // 悬停时整圈光刃张开一点：这是"可以点"的唯一提示。
                // 不加这个，玩家根本不会想到去点一团飘着的光。
                float open = 1f + (hovering ? 0.16f : 0f) + speakingBoost * 0.06f;
                blades.localScale = Vector3.one * Mathf.Lerp(blades.localScale.x, open, dt * 12f);
            }

            if (core != null)
            {
                float swell = 1f + speakingBoost * 0.10f + pulse * 0.28f;
                core.localScale = CoreBaseScale * swell;
                core.localPosition = new Vector3(0f, bob, 0f);
            }

            // 尾丝摆动：越往下相位越滞后，才像被拖着走
            if (tail != null)
            {
                tail.localPosition = new Vector3(0f, bob * 1.4f, 0f);
                for (int i = 0; i < tail.childCount; i++)
                {
                    Transform bead = tail.GetChild(i);
                    float sway = Mathf.Sin(bobPhase * 1.6f - i * 0.7f) * (0.016f + i * 0.013f);
                    bead.localPosition = new Vector3(
                        sway,
                        -0.13f - i * 0.085f,
                        -0.018f * i);
                }
            }

            if (glow != null)
            {
                glow.intensity = 0.85f + speakingBoost * 0.55f + pulse * 0.8f;
            }

            TryPick();
        }

        /// <summary>
        /// 光标是否停在灵兽上。只用来做视觉反馈，不参与判定——
        /// 每帧一次 RaycastAll，场景里的碰撞体不多，开销可以忽略。
        /// </summary>
        private void UpdateHover(Camera camera)
        {
            hovering = false;
            if (XianNiAskBox.IsOpen || picker == null)
            {
                return;
            }

#if ENABLE_INPUT_SYSTEM
            Mouse mouse = Mouse.current;
            if (mouse == null)
            {
                return;
            }

            hovering = HitSelf(camera.ScreenPointToRay(mouse.position.ReadValue()));
#endif
        }

        private void TryPick()
        {
            // 输入框开着时不响应，否则打字时鼠标一晃就把框关了
            if (XianNiAskBox.IsOpen)
            {
                return;
            }

            Camera camera = Camera.main;
            if (camera == null)
            {
                return;
            }

#if ENABLE_INPUT_SYSTEM
            // 鼠标：PC 调试与桌面构建走这条
            Mouse mouse = Mouse.current;
            if (mouse != null && mouse.leftButton.wasPressedThisFrame)
            {
                if (HitSelf(camera.ScreenPointToRay(mouse.position.ReadValue())))
                {
                    OnPicked();
                    return;
                }
            }

            // 头瞄 + E：桌面和 VR 都能用，也更接近真机的手感——
            // 玩家看向灵兽按一下，和在头显里举手指它是一回事
            Keyboard keyboard = Keyboard.current;
            if (keyboard != null && keyboard.eKey.wasPressedThisFrame)
            {
                if (HitSelf(new Ray(camera.transform.position, camera.transform.forward)))
                {
                    OnPicked();
                }
            }
#endif
        }

        private bool HitSelf(Ray ray)
        {
            RaycastHit[] hits = Physics.RaycastAll(ray, PickRange, ~0, QueryTriggerInteraction.Collide);
            if (hits.Length == 0)
            {
                return false;
            }

            // 取最近的一个：中间挡着石灯或竹子时，看到的不是灵兽，就不该触发
            float nearest = float.MaxValue;
            Collider nearestCollider = null;
            for (int i = 0; i < hits.Length; i++)
            {
                if (hits[i].distance < nearest)
                {
                    nearest = hits[i].distance;
                    nearestCollider = hits[i].collider;
                }
            }

            return nearestCollider != null && nearestCollider == picker;
        }

        private void OnPicked()
        {
            pulse = 1f;
            XianNiSystemNotice.Hide();
            XianNiAskBox.Open();
        }

        private GameObject MakeShape(PrimitiveType type, string name, Transform parent)
        {
            GameObject go = GameObject.CreatePrimitive(type);
            go.name = name;
            go.transform.SetParent(parent, false);

            // CreatePrimitive 自带的碰撞体要摘掉：三片光刃各带一个 Collider
            // 会让拾取射线打在最外层的刃上而不是灵兽本体，还会互相打架
            Collider auto = go.GetComponent<Collider>();
            if (auto != null)
            {
                Destroy(auto);
            }

            MeshRenderer renderer = go.GetComponent<MeshRenderer>();
            renderer.sharedMaterial = glowMaterial;
            renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            renderer.receiveShadows = false;

            return go;
        }

        private static Material MakeGlowMaterial(Color color)
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Lit")
                ?? Shader.Find("Universal Render Pipeline/Unlit")
                ?? Shader.Find("Standard");

            Material material = new Material(shader) { name = "M_CompanionGlow" };

            if (material.HasProperty("_BaseColor"))
            {
                material.SetColor("_BaseColor", color);
            }
            else
            {
                material.color = color;
            }

            if (material.HasProperty("_Smoothness"))
            {
                material.SetFloat("_Smoothness", 0.75f);
            }

            if (material.HasProperty("_EmissionColor"))
            {
                material.EnableKeyword("_EMISSION");
                material.SetColor("_EmissionColor", color * 0.85f);
                material.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
            }

            return material;
        }

        private void OnDestroy()
        {
            if (glowMaterial != null)
            {
                Destroy(glowMaterial);
            }
        }
    }
}
