namespace XianNi
{
    /// <summary>
    /// 跨场景的推进进度。
    ///
    /// 必须是静态的：过一次传送阵，场景里所有对象都会重建，
    /// 进度如果挂在场景物体上，玩家走过阵纹就把捡到的灵石全丢了。
    ///
    /// 刻意不提供事件回调。静态事件会在场景切换后继续持有已销毁对象，
    /// 下一次触发就是 MissingReferenceException。消费者每帧比对数值即可。
    /// </summary>
    public static class XianNiProgress
    {
        /// <summary>剑台空缺的石位数，等于场景里散落的灵石数。</summary>
        public const int RequiredStones = 3;

        public static int StonesCollected { get; private set; }
        public static int StonesSocketed { get; private set; }
        public static bool MountAwakened { get; private set; }

        /// <summary>手里还有没嵌进剑台的灵石。</summary>
        public static bool HasStoneInHand => StonesCollected > StonesSocketed;

        public static int EmptySlots => RequiredStones - StonesSocketed;

        public static void Reset()
        {
            StonesCollected = 0;
            StonesSocketed = 0;
            MountAwakened = false;
        }

        public static void CollectStone()
        {
            if (StonesCollected < RequiredStones)
            {
                StonesCollected++;
            }
        }

        public static bool SocketStone()
        {
            if (!HasStoneInHand || StonesSocketed >= RequiredStones)
            {
                return false;
            }

            StonesSocketed++;

            if (StonesSocketed >= RequiredStones)
            {
                MountAwakened = true;
            }

            return true;
        }
    }
}
