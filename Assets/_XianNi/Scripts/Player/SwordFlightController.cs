using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 御剑飞行核心：靠近剑台按左手 X 上剑，右摇杆转向/升降，左摇杆推进/平移；
    /// 右手 A 下剑。飞行时关闭角色控制器与常规移动，避免两套位移打架。
    /// </summary>
    public class SwordFlightController : MonoBehaviour
    {
        [Header("References")]
        public XianNiPlayerRig player;
        public Transform swordMount;

        [Header("Flight")]
        public float mountRange = 3.5f;
        public float maxSpeed = 12f;
        public float acceleration = 6f;
        public float turnSpeed = 45f;
        public float hoverHeight = 1.1f;
        public float boostMultiplier = 1.8f;
        public LayerMask groundMask = ~0;

        public bool IsFlying { get; private set; }
        public float CurrentSpeed => currentSpeed;

        private float currentSpeed;
        private Vector3 previousPosition;

        private void Awake()
        {
            if (player == null)
            {
                player = GetComponent<XianNiPlayerRig>();
            }

            // 灰盒阶段若未在 Inspector 指定，退化为默认可命中层（排除 IgnoreRaycast），
            // 否则离地高度与落地射线会全部打空。
            if (groundMask.value == 0)
            {
                groundMask = Physics.DefaultRaycastLayers;
            }
        }

        private void Update()
        {
            if (player == null)
            {
                return;
            }

            if (!IsFlying)
            {
                if (player.mountDown && swordMount != null)
                {
                    float distance = Vector3.Distance(player.transform.position, swordMount.position);
                    if (distance <= mountRange)
                    {
                        Mount();
                    }
                }

                return;
            }

            if (player.interactDown)
            {
                Dismount();
                return;
            }

            Fly();
        }

        public void Mount()
        {
            if (IsFlying)
            {
                return;
            }

            IsFlying = true;
            currentSpeed = 0f;

            if (player.controller != null)
            {
                player.controller.enabled = false;
            }

            if (player.locomotionRoot != null)
            {
                player.locomotionRoot.SetActive(false);
            }

            if (player.swordVisual != null)
            {
                player.swordVisual.gameObject.SetActive(true);
            }

            transform.position += Vector3.up * hoverHeight;
            previousPosition = transform.position;
        }

        public void Dismount()
        {
            if (!IsFlying)
            {
                return;
            }

            IsFlying = false;
            currentSpeed = 0f;

            if (Physics.Raycast(
                    transform.position + Vector3.up * 20f,
                    Vector3.down,
                    out RaycastHit hit,
                    60f,
                    groundMask,
                    QueryTriggerInteraction.Ignore))
            {
                transform.position = hit.point + Vector3.up * 0.08f;
            }

            if (player.swordVisual != null)
            {
                player.swordVisual.gameObject.SetActive(false);
                player.swordVisual.localRotation = Quaternion.identity;
            }

            if (player.controller != null)
            {
                player.controller.enabled = true;
            }

            if (player.locomotionRoot != null)
            {
                player.locomotionRoot.SetActive(true);
            }

            Physics.SyncTransforms();
        }

        private void Fly()
        {
            Transform head = player.head != null ? player.head : transform;
            Vector3 forward = head.forward;
            Vector3 flatForward = Vector3.ProjectOnPlane(forward, Vector3.up);
            if (flatForward.sqrMagnitude < 0.01f)
            {
                flatForward = transform.forward;
            }

            Vector3 right = Vector3.Cross(Vector3.up, flatForward).normalized;
            float boost = Mathf.Lerp(1f, boostMultiplier, Mathf.Clamp01(player.trigger));

            float targetSpeed = player.moveAxis.y * maxSpeed * boost;
            currentSpeed = Mathf.MoveTowards(currentSpeed, targetSpeed, acceleration * Time.deltaTime);

            Vector3 desired =
                forward * currentSpeed +
                right * (player.moveAxis.x * maxSpeed * 0.5f * boost) +
                Vector3.up * (player.turnAxis.y * maxSpeed * 0.4f);

            if (Mathf.Abs(player.turnAxis.x) > 0.1f)
            {
                transform.Rotate(0f, player.turnAxis.x * turnSpeed * Time.deltaTime, 0f, Space.World);
            }

            Vector3 delta = desired * Time.deltaTime;
            if (delta.sqrMagnitude > 0.000001f)
            {
                if (Physics.SphereCast(
                        head.position,
                        0.28f,
                        delta.normalized,
                        out RaycastHit hit,
                        delta.magnitude + 0.15f,
                        groundMask,
                        QueryTriggerInteraction.Ignore))
                {
                    delta = Vector3.ProjectOnPlane(delta, hit.normal);
                }

                transform.position += delta;
            }

            KeepAboveGround();
            UpdateSwordVisual();
        }

        private void KeepAboveGround()
        {
            if (Physics.Raycast(
                    transform.position + Vector3.up * 30f,
                    Vector3.down,
                    out RaycastHit hit,
                    80f,
                    groundMask,
                    QueryTriggerInteraction.Ignore))
            {
                float minY = hit.point.y + hoverHeight;
                if (transform.position.y < minY)
                {
                    Vector3 position = transform.position;
                    position.y = minY;
                    transform.position = position;
                }
            }
        }

        private void UpdateSwordVisual()
        {
            if (player.swordVisual == null)
            {
                return;
            }

            float bank = Mathf.Clamp(-player.moveAxis.x * 18f, -25f, 25f);
            player.swordVisual.localRotation = Quaternion.Euler(0f, 0f, bank);
        }

        private void OnDisable()
        {
            if (!IsFlying)
            {
                return;
            }

            IsFlying = false;

            if (player != null && player.controller != null)
            {
                player.controller.enabled = true;
            }

            if (player != null && player.locomotionRoot != null)
            {
                player.locomotionRoot.SetActive(true);
            }
        }
    }
}
