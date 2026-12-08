using System.Collections;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace XianNi
{
    /// <summary>
    /// 跨场景常驻管理器：负责异步切换场景、落位到出生点。
    /// </summary>
    public class XianNiGameManager : MonoBehaviour
    {
        public static XianNiGameManager Instance { get; private set; }

        public string CurrentSceneId { get; private set; }
        public bool IsLoading { get; private set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        private static void EnsureInstance()
        {
            if (Instance != null)
            {
                return;
            }

            XianNiGameManager existing = Object.FindObjectOfType<XianNiGameManager>();
            if (existing != null)
            {
                Instance = existing;
                return;
            }

            GameObject go = new GameObject("[XianNiGameManager]");
            Instance = go.AddComponent<XianNiGameManager>();
            Object.DontDestroyOnLoad(go);
        }

        private void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }

            Instance = this;
            DontDestroyOnLoad(gameObject);
        }

        public void SetCurrentScene(string sceneId)
        {
            CurrentSceneId = sceneId;
        }

        public void LoadScene(string sceneName, string spawnId)
        {
            if (IsLoading)
            {
                return;
            }

            StartCoroutine(LoadRoutine(sceneName, spawnId));
        }

        private IEnumerator LoadRoutine(string sceneName, string spawnId)
        {
            IsLoading = true;

            AsyncOperation op = SceneManager.LoadSceneAsync(sceneName, LoadSceneMode.Single);
            if (op == null)
            {
                Debug.LogError($"[XianNi] 场景不存在或未加入 Build Settings: {sceneName}");
                IsLoading = false;
                yield break;
            }

            while (!op.isDone)
            {
                yield return null;
            }

            // 等一帧，让新场景的 Awake/Start 完成。
            yield return null;

            XianNiSpawnPoint[] spawns = Object.FindObjectsOfType<XianNiSpawnPoint>();
            XianNiSpawnPoint target = null;
            foreach (XianNiSpawnPoint spawn in spawns)
            {
                if (spawn.spawnId == spawnId)
                {
                    target = spawn;
                    break;
                }
            }

            if (target == null && spawns.Length > 0)
            {
                target = spawns[0];
                Debug.LogWarning($"[XianNi] 未找到出生点 '{spawnId}'，使用 '{target.spawnId}'。");
            }

            XianNiPlayerRig player = Object.FindObjectOfType<XianNiPlayerRig>();
            if (player != null && target != null)
            {
                player.TeleportTo(target.transform.position, target.transform.rotation);
            }

            CurrentSceneId = sceneName;
            IsLoading = false;
        }
    }
}
