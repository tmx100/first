# -*- coding: utf-8 -*-
"""生成《尼罗河的永恒》展厅引导与文物讲解语音（edge-tts，中文女声）。"""
import asyncio
import os
import edge_tts

VOICE = "zh-CN-XiaoxiaoNeural"
RATE = "-8%"   # 略慢，讲解更清晰
OUT = "D:/yuanyuzhou qimo/first/backend/static/audio"

SCRIPTS = {
    "hall_guide": (
        "欢迎来到尼罗河的永恒，古埃及文物线上展厅。"
        "本次展览以王、神、彼岸为主题，展出五件来自博物馆的三维扫描藏品。"
        "请走近展台，点击文物查看详细介绍并聆听讲解。祝您在尼罗河畔的旅程愉快。"
    ),
    "E01_maya_merit": (
        "玛雅与梅里特像。这是一组古埃及贵族夫妇的雕像。"
        "丈夫玛雅身着祭祀服饰，妻子梅里特依偎身旁，两人神情安详。"
        "这类夫妻像常见于墓室，表达古埃及人对家庭与来世相伴的美好祈愿。"
    ),
    "E02_amenhotep_iii": (
        "阿蒙霍特普三世像残件。法老阿蒙霍特普三世统治于公元前十四世纪，"
        "是古埃及新王国时期最繁荣的法老之一。" "这件雕像虽已残损，仍能看出当年宏伟的雕工与王者的威严。"
    ),
    "E03_pyramidion": (
        "普塔赫姆维亚金字塔顶石。顶石位于金字塔的最顶端，"
        "通常镀以金箔，在阳光下熠熠生辉，象征太阳升起与法老的通天之路。"
        "古埃及人相信，灵魂可借此攀上阳光，获得永生。"
    ),
    "E04_sekhmet": (
        "塞赫麦特女神像。塞赫麦特是狮首人身的战争与治愈女神，"
        "既是法老的守护者，也掌管瘟疫与医药。"
        "古埃及人认为她能以烈火惩罚敌人，也能以仁爱治愈病痛。"
    ),
    "E05_thoth_baboon": (
        "托特神狒狒石像。托特是智慧与书写之神，常以狒狒或朱鹮的形象出现。"
        "他被视为文字的发明者，也是亡灵审判时记录善恶的天平守护者。"
        "这件石像见证了古埃及人对知识与秩序的崇敬。"
    ),
}


async def main():
    for name, text in SCRIPTS.items():
        out = os.path.join(OUT, name + ".mp3")
        await edge_tts.Communicate(text, VOICE, rate=RATE).save(out)
        print(name, os.path.getsize(out), "bytes")


if __name__ == "__main__":
    asyncio.run(main())
