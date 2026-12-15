# 古埃及主题素材清单与授权（《尼罗河的永恒》）

> 本清单对应 `client/public/models-egypt/` 下的 10 件模型与 `client/preview-egypt.html` 预览页。
> 全部为 Sketchfab 上标注 **CC0 Public Domain** 的博物馆三维扫描件，可自由使用、修改、再分发，无需署名（此处仍逐件标注出处，便于课程验收与溯源）。

## 一、主题与分区

**主题：《尼罗河的永恒》**（副题：王 · 神 · 彼岸）

古埃及人相信死亡不是终点，而是通往永生的门槛。法老以巨型雕像宣告秩序，神祇以兽首人身守护宇宙，普通人则以护符、假门与棺椁为自己铺路。10 件展品按一条单向动线分为三区：

| 区 | 主题 | 展品 | 讲什么 |
|---|---|---|---|
| 一区 | **王** | 01 玛雅与梅里特像 · 02 阿蒙霍特普三世像残件 · 03 普塔赫姆维亚金字塔顶石 | 法老与贵族如何以石像把权力固定下来，顶石指向太阳升起之处 |
| 二区 | **神** | 04 塞赫麦特 · 05 托特狒狒 · 06 荷鲁斯 | 狮首、狒狒、鹰首——神以兽形示人，各司其职 |
| 三区 | **彼岸** | 07 奥西里斯 · 08 伊西斯 · 09 拉之眼护符 · 10 阿塞特-伊里-赫特-埃斯棺椁 | 冥神与妻、护身符、人形棺——一整套关于复活的装置 |

## 二、展品与授权明细

| # | 文件 | 中文名 | 原名 | 收藏机构 | 授权 | 顶点数 | 大小 | Sketchfab 原链接 |
|---|---|---|---|---|---|---|---|---|
| 01 | `01-maya-merit.glb` | 玛雅与梅里特像 | Beeld van Maya en Merit | The National Museum of Antiquities | CC0 Public Domain | 499,238 | 29.4 MB | https://sketchfab.com/3d-models/beeld-van-maya-en-merit-f2d7a014141841d99f16ccb4cc404326 |
| 02 | `02-amenhotep-iii.glb` | 阿蒙霍特普三世像残件 | Statue fragment of Amenhotep III | The Hunt Museum | CC0 Public Domain | 123,191 | 12.0 MB | https://sketchfab.com/models/e21e8e13aab64a17b92c6ec4daca7d39 |
| 03 | `03-pyramidion.glb` | 普塔赫姆维亚金字塔顶石 | Pyramidion van Ptahemwia | The National Museum of Antiquities | CC0 Public Domain | 119,559 | 9.4 MB | https://sketchfab.com/models/f92ca6a968634540aab7960012b6b059 |
| 04 | `04-sekhmet.glb` | 塞赫麦特女神像 | Goddess Sekhmet, 1320-656 BCE | Minneapolis Institute of Art | CC0 Public Domain | 31,020 | 4.6 MB | https://sketchfab.com/models/160b5a18fa994fcdb4bef96e5c1f1c4a |
| 05 | `05-thoth-baboon.glb` | 托特神狒狒石像 | Limestone Statue of god Thoth as a Baboon | The Hunt Museum | CC0 Public Domain | 89,092 | 5.8 MB | https://sketchfab.com/models/ea511ed3b3b343da892b64656d0d5c21 |
| 06 | `06-horus.glb` | 荷鲁斯神像 | God Horus (Harpocrates), 644-30 BCE | Minneapolis Institute of Art | CC0 Public Domain | 31,984 | 5.5 MB | https://sketchfab.com/models/8f6171b9316c4b0b9f578dc5e9dfb5ea |
| 07 | `07-osiris.glb` | 奥西里斯神像 | God Osiris, 644-30 BCE | Minneapolis Institute of Art | CC0 Public Domain | 31,948 | 4.7 MB | https://sketchfab.com/models/b765d64e642f4c09aeec8c4da384efca |
| 08 | `08-isis.glb` | 伊西斯女神像 | Goddess Isis, c. 664 BCE - 30 CE | Minneapolis Institute of Art | CC0 Public Domain | 31,998 | 2.2 MB | https://sketchfab.com/models/8cd1f63c87a143c7b6c8cda8cf6b644f |
| 09 | `09-udjat-eye.glb` | 拉之眼（乌加特）护符 | Udjat Eye of Ra, 1297-1185 BCE | Minneapolis Institute of Art | CC0 Public Domain | 31,471 | 5.1 MB | https://sketchfab.com/models/7300d219ed944585ace4b2509bef4f6e |
| 10 | `10-sarcophagus.glb` | 阿塞特-伊里-赫特-埃斯木乃伊棺椁 | Aset-iri-khet-es mummy sarcophagus & cartonnage | Virtual Museums of Małopolska | CC0 Public Domain | 154,402 | 10.9 MB | https://sketchfab.com/models/9ad64e4cc1de4b719a669ef7caf6e329 |

**合计 89.6 MB**（10 件，均为原始 GLB，未做压缩）。

> 链接以 `/models/<uid>` 形式记录，访问时会 301 跳转到完整 slug 页面。

## 三、获取方式

1. **直接使用**：文件已在仓库 `client/public/models-egypt/` 内。
2. **脚本重取**：`python tools/fetch-models-egypt.py`（默认 `hf-mirror.com`，主站 `huggingface.co` 兜底；自动校验 GLB 文件头，失败重试）。
   - `--check` 只校验本地文件；`--force` 全部重下。
3. **预览**：`npm run preview` 后访问 `http://localhost:8123/client/preview-egypt.html`。

## 四、布展与性能提示

- **体积**：合计 89.6 MB，最大 `01-maya-merit.glb` 为 29.4 MB。若要满足「首屏 < 5 秒」，建议对 01、02、10 做 Draco 几何压缩 + 贴图转 KTX2/WebP（此前 `gltf-transform` 管线的经验，压缩后可缩到约 1/10）。
- **朝向与比例**：10 件来自 4 家机构，坐标系和缩放比例不统一（例如 01 为真人身高石像，09 仅为掌心大小的护符）。布展时需以「展品实物尺寸表」为基准统一缩放，不能像预览页那样按包围盒归一化。
- **材质差异**：04–09 多出自 MIA，贴图风格一致；01、03 为深色石材；10 为彩绘木质。灯光建议统一 3200–3500 K 暖光 + 重点展品洗墙光。
- **长宽比注意**：09 拉之眼为扁平护符，正面可见、背面可能缺失；03 金字塔顶石四棱锥，摆位需抬高基座。

## 五、授权说明

10 件模型在 Sketchfab 上均标注为 **CC0 1.0 Universal (Public Domain Dedication)**，即作者已放弃著作权，可复制、修改、发行、展览，无需获得许可也无需署名。本清单记录机构与出处是出于学术规范与课程验收要求，而非授权限制。

- 正式答辩/展板若使用，建议注明「模型来源：Sketchfab，CC0 公共领域，原始收藏机构见上表」。
