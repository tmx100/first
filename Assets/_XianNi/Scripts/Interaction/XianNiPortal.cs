using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 修仙传送阵：靠近后按右手 A 激活，走入阵心后异步切换场景。
    /// 灰盒阶段用按钮占位，后续可替换为灵石嵌入 + 画符解谜。
    /// </summary>
    public class XianNiPortal : MonoBehaviour
    {
        [Header("Destination")]
        public string targetSceneName = XianNiScenes.SwordTomb;
        public string targetSpawnId = "Default";

        [Header("Interaction")]
        public float activateRange = 4.5f;
        public float enterRange = 2.2f;
        public bool startActive = false;

        [Header("Condition")]
        [Tooltip("开启后，剑台未觉醒则按不下这个阵——山门那道阵用这条做门禁")]
        public bool requireAwakenedMount = false;

        [Header("Visual")]
        public Renderer ringRenderer;
        public Renderer[] ringRenderers;
        public Color inactiveColor = new Color(0.12f, 0.35f, 0.55f);
        public Color activeColor = new Color(0.2f, 1f, 0.95f);

        public bool IsActive { get; private set; }

        private XianNiPlayerRig player;
        private float cooldown;
        private float refuseTimer;

        private void Start()
        {
            IsActive = startActive;
            player = FindObjectOfType<XianNiPlayerRig>();
            ApplyColor();
        }

        private void Update()
        {
            if (player == null)
            {
                player = FindObjectOfType<XianNiPlayerRig>();
            }

            if (player == null)
            {
                return;
            }

            Vector3 delta = player.transform.position - transform.position;
            delta.y = 0f;
            float distance = delta.magnitude;

            if (!IsActive && distance <= activateRange && player.interactDown
                && XianNiInteractionGate.TryConsume())
            {
                if (requireAwakenedMount && !XianNiProgress.MountAwakened)
                {
                    // 按了但不开，必须有反馈，否则玩家会以为按键失灵——这正是上一版的老毛病
                    if (refuseTimer <= 0f)
                    {
                        refuseTimer = 4f;
                        XianNiCompanionVoice.Emit("guide.portal_locked");
                    }
                }
                else
                {
                    Activate();
                }
            }

            if (refuseTimer > 0f)
            {
                refuseTimer -= Time.deltaTime;
            }

            if (cooldown > 0f)
            {
                cooldown -= Time.deltaTime;
            }

            if (IsActive && distance <= enterRange && cooldown <= 0f)
            {
                cooldown = 4f;
                if (XianNiGameManager.Instance != null)
                {
                    XianNiGameManager.Instance.LoadScene(targetSceneName, targetSpawnId);
                }
            }

            transform.Rotate(0f, 25f * Time.deltaTime, 0f, Space.World);
        }

        public void Activate()
        {
            if (IsActive)
            {
                return;
            }

            IsActive = true;
            cooldown = 1.2f;
            ApplyColor();
        }

        private void ApplyColor()
        {
            Color color = IsActive ? activeColor : inactiveColor;
            Renderer[] targets = ringRenderers;
            if (targets == null || targets.Length == 0)
            {
                targets = ringRenderer != null ? new[] { ringRenderer } : new Renderer[0];
            }

            foreach (Renderer target in targets)
            {
                if (target == null)
                {
                    continue;
                }

                Material material = target.material;
                if (material.HasProperty("_BaseColor"))
                {
                    material.SetColor("_BaseColor", color);
                }
                else
                {
                    material.color = color;
                }

                if (material.HasProperty("_EmissionColor"))
                {
                    material.EnableKeyword("_EMISSION");
                    material.SetColor("_EmissionColor", color * 2.2f);
                }
            }
        }
    }
}
