using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 血海/水面：滚动法线贴图做出缓慢流动感，叠加极轻微的上下起伏。
    /// 用运行时材质实例，避免改到共享材质影响别的场景。
    /// </summary>
    public class XianNiSeaAnimator : MonoBehaviour
    {
        public Renderer target;

        [Header("流动")]
        public Vector2 scrollSpeed = new Vector2(0.010f, 0.007f);
        public float normalTiling = 6f;

        [Header("起伏")]
        public float bobAmplitude = 0.04f;
        public float bobSpeed = 0.5f;

        private Material instance;
        private Vector3 basePosition;
        private Vector2 offset;

        private void Awake()
        {
            if (target == null)
            {
                target = GetComponent<Renderer>();
            }

            basePosition = transform.localPosition;
        }

        private void OnDestroy()
        {
            if (instance != null)
            {
                Destroy(instance);
            }
        }

        private void Update()
        {
            if (target == null)
            {
                return;
            }

            if (instance == null)
            {
                instance = target.material;
                if (instance != null && instance.HasProperty("_BumpMap"))
                {
                    instance.SetTextureScale("_BumpMap", new Vector2(normalTiling, normalTiling));
                }
            }

            offset += scrollSpeed * Time.deltaTime;

            if (instance != null)
            {
                if (instance.HasProperty("_BumpMap"))
                {
                    instance.SetTextureOffset("_BumpMap", offset);
                }

                if (instance.HasProperty("_BaseMap"))
                {
                    instance.SetTextureOffset("_BaseMap", offset * 0.35f);
                }
            }

            if (bobAmplitude > 0f)
            {
                Vector3 position = basePosition;
                position.y += Mathf.Sin(Time.time * bobSpeed) * bobAmplitude;
                transform.localPosition = position;
            }
        }
    }
}
