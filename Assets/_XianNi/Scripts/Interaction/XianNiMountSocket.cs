using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 剑台的灵石插槽。站在剑台旁按 R，把身上的灵石逐颗嵌进空缺的石位。
    ///
    /// 视觉状态全部由 <see cref="XianNiProgress"/> 推出来，不自己存——
    /// 从剑冢传送回来时场景会重建这个脚本，靠进度重算才不会出现"嵌过又空了"。
    /// </summary>
    public class XianNiMountSocket : MonoBehaviour
    {
        [Header("Setup")]
        public float socketRange = 3.8f;
        [Tooltip("四个石位的灵石本体，index 0 是原本就在的那颗")]
        public Transform[] slotStones;
        public GameObject awakenColumn;
        public Light awakenLight;
        public Transform arrayRing;

        private XianNiPlayerRig rig;
        private int appliedSlots = -1;
        private bool appliedAwaken;
        private float refuseTimer;

        private void Start()
        {
            ApplySlots();
            ApplyAwaken();
        }

        private void Update()
        {
            if (appliedSlots != XianNiProgress.StonesSocketed)
            {
                ApplySlots();
            }

            if (!appliedAwaken && XianNiProgress.MountAwakened)
            {
                ApplyAwaken();
            }

            if (refuseTimer > 0f)
            {
                refuseTimer -= Time.deltaTime;
            }

            // 觉醒后阵纹转得更急，是"已激活"最省事的视觉信号
            if (arrayRing != null)
            {
                float speed = XianNiProgress.MountAwakened ? 64f : 16f;
                arrayRing.Rotate(0f, speed * Time.deltaTime, 0f, Space.World);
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

            if (Vector3.Distance(rig.transform.position, transform.position) > socketRange)
            {
                return;
            }

            if (!XianNiInteractionGate.TryConsume())
            {
                return;
            }

            if (XianNiProgress.HasStoneInHand)
            {
                if (XianNiProgress.SocketStone())
                {
                    ApplySlots();
                    if (XianNiProgress.MountAwakened)
                    {
                        ApplyAwaken();
                        XianNiCompanionVoice.Emit("guide.mount_awake");
                    }
                }

                return;
            }

            if (!XianNiProgress.MountAwakened && refuseTimer <= 0f)
            {
                refuseTimer = 3f;
                XianNiCompanionVoice.Emit("guide.mount_ready");
            }
        }

        private void ApplySlots()
        {
            appliedSlots = XianNiProgress.StonesSocketed;
            if (slotStones == null)
            {
                return;
            }

            // index 0 恒亮；其余按已嵌入数量依次点亮
            for (int i = 0; i < slotStones.Length; i++)
            {
                if (slotStones[i] == null)
                {
                    continue;
                }

                bool filled = i <= appliedSlots;
                if (slotStones[i].gameObject.activeSelf != filled)
                {
                    slotStones[i].gameObject.SetActive(filled);
                }
            }
        }

        private void ApplyAwaken()
        {
            appliedAwaken = XianNiProgress.MountAwakened;

            if (awakenColumn != null)
            {
                awakenColumn.SetActive(appliedAwaken);
            }

            if (awakenLight != null)
            {
                awakenLight.intensity = appliedAwaken ? 2.4f : 0f;
            }
        }
    }
}
