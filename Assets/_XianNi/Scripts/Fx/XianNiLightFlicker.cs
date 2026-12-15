using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 灯光呼吸/抖动：灯笼、阵纹、血星用。
    /// 用不同相位的正弦叠加，比纯随机噪声更像烛火。
    /// </summary>
    [RequireComponent(typeof(Light))]
    public class XianNiLightFlicker : MonoBehaviour
    {
        public float baseIntensity = 1f;
        public float amplitude = 0.18f;
        public float speed = 3.2f;
        public float noise = 0.05f;

        private Light source;
        private float seed;

        private void Awake()
        {
            source = GetComponent<Light>();
            baseIntensity = source.intensity;
            seed = Random.Range(0f, 100f);
        }

        private void Update()
        {
            if (source == null)
            {
                return;
            }

            float t = Time.time * speed + seed;
            float wave = Mathf.Sin(t) * 0.6f + Mathf.Sin(t * 2.37f) * 0.3f + Mathf.Sin(t * 5.11f) * 0.1f;
            float jitter = (Mathf.PerlinNoise(t, seed) - 0.5f) * 2f * noise;
            source.intensity = Mathf.Max(0f, baseIntensity * (1f + wave * amplitude + jitter));
        }
    }
}
