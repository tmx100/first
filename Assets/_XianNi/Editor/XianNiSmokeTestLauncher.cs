using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace XianNi.EditorTools
{
    /// <summary>
    /// 冒烟测试启动入口：切回山门场景并进入播放，运行时由 XianNiSmokeTest 自动执行。
    /// 菜单位置：仙逆 / 调试 / 运行链路冒烟测试
    /// </summary>
    public static class XianNiSmokeTestLauncher
    {
        private const string GateScene = "Assets/Scenes/XianNi/01_MountainGate.scene";

        [MenuItem("仙逆/调试/运行链路冒烟测试", false, 200)]
        public static void Run()
        {
            if (EditorApplication.isPlaying)
            {
                EditorApplication.ExitPlaymode();
                Debug.Log("[XianNi] 已退出播放模式，请再执行一次本菜单以从山门开始测试。");
                return;
            }

            if (File.Exists(GateScene))
            {
                // 不用 SaveCurrentModifiedScenesIfUserWantsTo：它会弹模态框，
                // 一旦由脚本触发就会把编辑器主线程卡住。
                EditorSceneManager.OpenScene(GateScene, OpenSceneMode.Single);
            }
            else
            {
                Debug.LogWarning("[XianNi] 未找到 " + GateScene + "，将从当前场景开始测试。");
            }

            EditorPrefs.SetBool(XianNiSmokeTest.PrefKey, true);
            EditorApplication.EnterPlaymode();
            Debug.Log("[XianNi] 链路冒烟测试已启动，结果以 [SMOKE] 前缀输出。");
        }

        [MenuItem("仙逆/调试/键盘驾驶", false, 201)]
        public static void ToggleKeyboardDrive()
        {
            bool current = EditorPrefs.GetBool(XianNiEditorDrive.PrefKey, true);
            EditorPrefs.SetBool(XianNiEditorDrive.PrefKey, !current);
            Debug.Log(current
                ? "[XianNi] 键盘驾驶已关闭，地面移动交还 XRI 手柄。下次进入播放生效。"
                : "[XianNi] 键盘驾驶已开启。下次进入播放生效。");
        }

        [MenuItem("仙逆/调试/键盘驾驶", true)]
        public static bool ToggleKeyboardDriveValidate()
        {
            Menu.SetChecked("仙逆/调试/键盘驾驶", EditorPrefs.GetBool(XianNiEditorDrive.PrefKey, true));
            return true;
        }
    }
}
