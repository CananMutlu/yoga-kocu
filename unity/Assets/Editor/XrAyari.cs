using System;
using System.Collections.Generic;
using System.IO;
using Unity.XR.XREAL;
using UnityEditor;
using UnityEditor.XR.Management;
using UnityEditor.XR.Management.Metadata;
using UnityEngine;
using UnityEngine.XR.Management;

/// <summary>XR Plug-in Management > Android > XREAL secimini ve XREAL ayarlarini koddan yapar.</summary>
public static class XrAyari
{
    const string Klasor = "Assets/XR";

    public static void Uygula()
    {
        Directory.CreateDirectory(Klasor);
        AssetDatabase.Refresh();

        if (!EditorBuildSettings.TryGetConfigObject(XRGeneralSettings.k_SettingsKey, out XRGeneralSettingsPerBuildTarget hepsi) || hepsi == null)
        {
            hepsi = ScriptableObject.CreateInstance<XRGeneralSettingsPerBuildTarget>();
            AssetDatabase.CreateAsset(hepsi, Klasor + "/XRGeneralSettings.asset");
            EditorBuildSettings.AddConfigObject(XRGeneralSettings.k_SettingsKey, hepsi, true);
        }
        if (!hepsi.HasSettingsForBuildTarget(BuildTargetGroup.Android)) hepsi.CreateDefaultSettingsForBuildTarget(BuildTargetGroup.Android);
        if (!hepsi.HasManagerSettingsForBuildTarget(BuildTargetGroup.Android)) hepsi.CreateDefaultManagerSettingsForBuildTarget(BuildTargetGroup.Android);
        var genel = hepsi.SettingsForBuildTarget(BuildTargetGroup.Android);
        genel.InitManagerOnStart = true;

        if (!EditorBuildSettings.TryGetConfigObject(XREALSettings.k_SettingsKey, out XREALSettings x) || x == null)
        {
            x = ScriptableObject.CreateInstance<XREALSettings>();
            AssetDatabase.CreateAsset(x, Klasor + "/XREALSettings.asset");
            EditorBuildSettings.AddConfigObject(XREALSettings.k_SettingsKey, x, true);
        }
        x.InitialTrackingType = TrackingType.MODE_3DOF;             // 1S, XREAL Eye olmadan yalniz donusu izler
        x.StereoRendering = StereoRenderingMode.MultiPass;
        x.InitialInputSource = InputSource.Controller;
        x.SupportDevices = new List<XREALDeviceCategory> { XREALDeviceCategory.XREAL_DEVICE_CATEGORY_REALITY, XREALDeviceCategory.XREAL_DEVICE_CATEGORY_VISION };
        foreach (var g in AssetDatabase.FindAssets("XREALVirtualController t:Prefab", new[] { "Packages/com.xreal.xr" }))
            x.VirtualController = AssetDatabase.LoadAssetAtPath<GameObject>(AssetDatabase.GUIDToAssetPath(g));

        if (genel.Manager.activeLoaders.Count == 0 &&
            !XRPackageMetadataStore.AssignLoader(genel.Manager, typeof(XREALXRLoader).FullName, BuildTargetGroup.Android))
            throw new Exception("XREAL yukleyicisi secilemedi");
        foreach (var o in new UnityEngine.Object[] { x, genel, genel.Manager, hepsi }) EditorUtility.SetDirty(o);
        AssetDatabase.SaveAssets();
        Debug.Log($"XR AYARI: yukleyici {genel.Manager.activeLoaders[0].GetType().Name}, takip {x.InitialTrackingType}, kumanda {(x.VirtualController ? x.VirtualController.name : "YOK")}");
    }
}
