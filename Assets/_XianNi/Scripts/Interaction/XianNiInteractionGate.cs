using UnityEngine;

namespace XianNi
{
    /// <summary>
    /// 一次按键只许触发一个交互。
    ///
    /// 灵石和剑台插槽都用 R：站在剑台旁边捡灵石时，同一次按下会同时被两边读到，
    /// 结果"捡起来"和"嵌进去"在同一帧发生，玩家根本没走到剑台。
    /// 所有读 interactDown 的交互组件都先过这道闸，谁先拿到谁执行，其余这一帧放弃。
    /// </summary>
    public static class XianNiInteractionGate
    {
        private static int lastFrame = -1;

        public static bool TryConsume()
        {
            int frame = Time.frameCount;
            if (frame == lastFrame)
            {
                return false;
            }

            lastFrame = frame;
            return true;
        }
    }
}
