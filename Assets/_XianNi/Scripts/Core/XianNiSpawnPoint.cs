using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 场景内出生点。场景切换后由 XianNiGameManager 按 spawnId 匹配。
    /// </summary>
    public class XianNiSpawnPoint : MonoBehaviour
    {
        public string spawnId = "Default";

        private void OnDrawGizmos()
        {
            Gizmos.color = new Color(0.2f, 1f, 1f, 0.8f);
            Gizmos.DrawWireSphere(transform.position + Vector3.up * 0.1f, 0.6f);
            Gizmos.DrawRay(transform.position + Vector3.up * 0.1f, transform.forward * 1.5f);
        }
    }
}
