namespace XianNi
{
    /// <summary>
    /// 全局开关：当前是否由 PC 端 XR Interaction Simulator 驱动。
    ///
    /// 为什么单独抽一个类：模拟器只在编辑器下注入（XianNiSimulatorBootstrap 整体包在
    /// #if UNITY_EDITOR 里），但运行时输入层 XianNiXRInput 是双端编译的。
    /// 如果输入层直接引用编辑器类型，出包会编译失败。
    /// 真机构建中该值恒为 false，行为与之前一致。
    /// </summary>
    public static class XianNiSimulatorState
    {
        /// <summary>模拟器是否接管了头显与双手柄。</summary>
        public static bool Active;
    }
}
