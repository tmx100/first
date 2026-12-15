using System.Collections.Generic;
using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 散落在场景里的灵石：靠近后按 R 拾取。
    ///
    /// 三枚石头可能同时进入拾取范围，所以拾取权按"最近的一枚"裁决，
    /// 否则按一次 R 会被多枚同时响应，进度直接跳 3。
    /// </summary>
    public class XianNiSpiritStone : MonoBehaviour
    {
        [Header("Pickup")]
        public string stoneId = "stone";
        public float pickupRange = 2.6f;

        [Header("Idle Motion")]
        public float bobAmplitude = 0.11f;
        public float bobSpeed = 1.5f;
        public float spinSpeed = 38f;
        public float hoverHeight = 0.95f;

        private static readonly List<XianNiSpiritStone> Active = new List<XianNiSpiritStone>();

        private XianNiPlayerRig rig;
        private Transform gem;
        private float phase;
        private bool collected;
        private float collectTimer;

        private void OnEnable()
        {
            Active.Add(this);
        }

        private void OnDisable()
        {
            Active.Remove(this);
        }

        private void Start()
        {
            gem = transform.Find("Gem");
            if (gem != null)
            {
                gem.localPosition = new Vector3(0f, hoverHeight, 0f);
            }

            // 用世界坐标做相位偏移，三枚石头的浮动不会像节拍器一样同步
            phase = transform.position.x * 0.7f + transform.position.z * 0.4f;
            rig = FindObjectOfType<XianNiPlayerRig>();
        }

        private void Update()
        {
            if (collected)
            {
                collectTimer += Time.deltaTime;
                if (gem != null)
                {
                    gem.localScale = Vector3.one * Mathf.Max(0f, 1f - collectTimer * 4.5f);
                    gem.Rotate(0f, 720f * Time.deltaTime, 0f, Space.Self);
                }

                if (collectTimer > 0.28f)
                {
                    Destroy(gameObject);
                }

                return;
            }

            if (gem != null)
            {
                float bob = Mathf.Sin(Time.time * bobSpeed + phase) * bobAmplitude;
                Vector3 local = gem.localPosition;
                gem.localPosition = new Vector3(local.x, hoverHeight + bob, local.z);
                gem.Rotate(0f, spinSpeed * Time.deltaTime, 0f, Space.Self);
            }

            if (rig == null)
            {
                rig = FindObjectOfType<XianNiPlayerRig>();
                if (rig == null)
                {
                    return;
                }
            }

            if (!rig.interactDown)
            {
                return;
            }

            if (DistanceToPlayer() > pickupRange)
            {
                return;
            }

            if (NearestCandidate() != this)
            {
                return;
            }

            if (!XianNiInteractionGate.TryConsume())
            {
                return;
            }

            Collect();
        }

        private void Collect()
        {
            collected = true;
            XianNiProgress.CollectStone();

            if (XianNiProgress.StonesCollected >= XianNiProgress.RequiredStones)
            {
                XianNiCompanionVoice.Emit("guide.all_stones");
            }
            else
            {
                XianNiCompanionVoice.Emit("guide.stone_found");
            }

            Debug.Log("[XianNi] 拾得灵石 " + stoneId + "（" + XianNiProgress.StonesCollected + "/"
                + XianNiProgress.RequiredStones + "）");
        }

        private float DistanceToPlayer()
        {
            Vector3 delta = rig.transform.position - transform.position;
            delta.y = 0f;
            return delta.magnitude;
        }

        private XianNiSpiritStone NearestCandidate()
        {
            XianNiSpiritStone nearest = null;
            float best = float.MaxValue;

            for (int i = 0; i < Active.Count; i++)
            {
                XianNiSpiritStone stone = Active[i];
                if (stone == null || stone.collected)
                {
                    continue;
                }

                float distance = stone.DistanceToPlayer();
                if (distance > stone.pickupRange)
                {
                    continue;
                }

                if (distance < best)
                {
                    best = distance;
                    nearest = stone;
                }
            }

            return nearest;
        }
    }
}
