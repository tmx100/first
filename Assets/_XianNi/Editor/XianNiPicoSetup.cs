using System.Collections.Generic;
using System.Text;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.XR.Management;
using UnityEditor.XR.Management.Metadata;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.XR.Management;

namespace XianNi.EditorTools
{
    /// <summary>
    /// PICO Neo 3 出包前的配置体检。
    /// 这里只做“读 + 显式修复”，不自动改工程设置，避免误伤模板工程的既有配置。
    /// </summary>
    public static class XianNiPicoSetup
    {
        private const string PicoLoaderType = "Unity.XR.PXR.PXR_Loader";
        private const string OpenXrLoaderType = "UnityEngine.XR.OpenXR.OpenXRLoader";

        [MenuItem("仙逆/PICO 构建配置/体检报告", false, 100)]
        public static void Report()
        {
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("===== 仙逆 · PICO 构建配置体检 =====");
            sb.AppendLine($"当前平台：{EditorUserBuildSettings.activeBuildTarget}");

            sb.AppendLine();
            sb.AppendLine("[应用]");
            sb.AppendLine($"  产品名：{PlayerSettings.productName}");
            sb.AppendLine($"  包名(Android)：{PlayerSettings.applicationIdentifier}");
            sb.AppendLine($"  版本号：{PlayerSettings.bundleVersion} / code {PlayerSettings.Android.bundleVersionCode}");

            sb.AppendLine();
            sb.AppendLine("[Android]");
            sb.AppendLine($"  Min SDK：{PlayerSettings.Android.minSdkVersion}");
            sb.AppendLine($"  Target SDK：{PlayerSettings.Android.targetSdkVersion}");
            sb.AppendLine($"  架构：{PlayerSettings.Android.targetArchitectures}（Neo 3 必须含 ARM64）");
            sb.AppendLine($"  脚本后端：{PlayerSettings.GetScriptingBackend(NamedBuildTarget.Android)}");

            GraphicsDeviceType[] apis = PlayerSettings.GetGraphicsAPIs(BuildTarget.Android);
            List<string> apiNames = new List<string>();
            foreach (GraphicsDeviceType api in apis)
            {
                apiNames.Add(api.ToString());
            }

            sb.AppendLine($"  图形 API：{string.Join(", ", apiNames)}");
            sb.AppendLine($"  色彩空间：{PlayerSettings.colorSpace}");

            sb.AppendLine();
            sb.AppendLine("[XR Loader]");
            AppendLoaders(sb, BuildTargetGroup.Android);
            AppendLoaders(sb, BuildTargetGroup.Standalone);

            sb.AppendLine();
            sb.AppendLine("[场景]");
            int index = 0;
            foreach (EditorBuildSettingsScene scene in EditorBuildSettings.scenes)
            {
                sb.AppendLine($"  {index++}. {(scene.enabled ? "开" : "关")}  {scene.path}");
            }

            Debug.Log(sb.ToString());
        }

        private static void AppendLoaders(StringBuilder sb, BuildTargetGroup group)
        {
            XRGeneralSettings settings = XRGeneralSettingsPerBuildTarget.XRGeneralSettingsForBuildTarget(group);
            if (settings == null || settings.Manager == null)
            {
                sb.AppendLine($"  {group}：未配置");
                return;
            }

            List<string> names = new List<string>();
            foreach (XRLoader loader in settings.Manager.activeLoaders)
            {
                if (loader != null)
                {
                    names.Add(loader.GetType().FullName);
                }
            }

            sb.AppendLine($"  {group}：{(names.Count == 0 ? "（空）" : string.Join(", ", names))}");
        }

        /// <summary>
        /// PICO Integration SDK 的原生加载器。Neo 3 走原生 SDK 比 OpenXR 路径更稳，
        /// 且手柄/眼动等扩展能力由 PXR 直接提供。
        /// </summary>
        [MenuItem("仙逆/PICO 构建配置/切换 Android 到 PICO Loader", false, 101)]
        public static void SwitchAndroidToPicoLoader()
        {
            if (AssignOnly(BuildTargetGroup.Android, PicoLoaderType))
            {
                Debug.Log("[XianNi] Android XR 加载器已切换为 PXR_Loader。可用下面的菜单随时切回 OpenXR。");
            }
        }

        [MenuItem("仙逆/PICO 构建配置/切换 Android 回 OpenXR Loader", false, 102)]
        public static void SwitchAndroidToOpenXrLoader()
        {
            if (AssignOnly(BuildTargetGroup.Android, OpenXrLoaderType))
            {
                Debug.Log("[XianNi] Android XR 加载器已切换为 OpenXR Loader。");
            }
        }

        /// <summary>
        /// 一键把出 Neo 3 包所必需的三项落下来：包名、ARM64、PICO 原生加载器。
        /// 其余项（图形 API、SDK 版本）只体检不改，避免触发全量 shader 重编。
        /// </summary>
        [MenuItem("仙逆/PICO 构建配置/应用最小推荐改动", false, 99)]
        public static void ApplyMinimalDefaults()
        {
            PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Android, "com.xianni.vrmax");
            PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Standalone, "com.xianni.vrmax");

            PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;

            bool loaderOk = AssignOnly(BuildTargetGroup.Android, PicoLoaderType);

            AssetDatabase.SaveAssets();
            Debug.Log($"[XianNi] 已应用推荐改动：包名 com.xianni.vrmax，架构 ARM64，PICO Loader={(loaderOk ? "成功" : "失败")}。");
        }

        private static bool AssignOnly(BuildTargetGroup group, string loaderTypeName)
        {
            XRGeneralSettings settings = XRGeneralSettingsPerBuildTarget.XRGeneralSettingsForBuildTarget(group);
            if (settings == null || settings.Manager == null)
            {
                Debug.LogError($"[XianNi] {group} 没有 XR General Settings，请先在 Project Settings > XR Plug-in Management 里勾选一次。");
                return false;
            }

            XRManagerSettings manager = settings.Manager;

            // 先清空，避免两个加载器同时启用导致初始化顺序不确定。
            List<string> existing = new List<string>();
            foreach (XRLoader loader in manager.activeLoaders)
            {
                if (loader != null)
                {
                    existing.Add(loader.GetType().FullName);
                }
            }

            foreach (string typeName in existing)
            {
                XRPackageMetadataStore.RemoveLoader(manager, typeName, group);
            }

            bool ok = XRPackageMetadataStore.AssignLoader(manager, loaderTypeName, group);
            if (!ok)
            {
                Debug.LogError($"[XianNi] 分配加载器失败：{loaderTypeName}。请确认对应包已安装。");
            }

            EditorUtility.SetDirty(settings);
            AssetDatabase.SaveAssets();
            return ok;
        }
    }
}
