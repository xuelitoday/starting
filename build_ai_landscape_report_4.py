# -*- coding: utf-8 -*-
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


OUT_DIR = Path(r"C:\Users\xue\Documents\New project")
DOCX = OUT_DIR / "AI_landscape_report_4_investment_bank_serenity.docx"
MD = OUT_DIR / "AI_landscape_report_4_investment_bank_serenity.md"


def set_font(run, east="Microsoft YaHei", latin="Calibri", size=None, bold=None, color=None):
    run.font.name = latin
    if run._element.rPr is None:
        run._element.get_or_add_rPr()
    if run._element.rPr.rFonts is None:
        run._element.rPr.append(OxmlElement("w:rFonts"))
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, val in {"top": top, "start": start, "bottom": bottom, "end": end}.items():
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")


def style_doc(doc):
    sec = doc.sections[0]
    sec.top_margin = Inches(0.85)
    sec.bottom_margin = Inches(0.85)
    sec.left_margin = Inches(0.78)
    sec.right_margin = Inches(0.78)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.08

    for name, size, color, before, after in [
        ("Heading 1", 15, "1F4D78", 14, 7),
        ("Heading 2", 12.5, "2E74B5", 10, 5),
        ("Heading 3", 11.5, "0B2545", 8, 3),
    ]:
        st = styles[name]
        st.font.name = "Calibri"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)

    for name in ["List Bullet", "List Number"]:
        st = styles[name]
        st.font.name = "Calibri"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        st.font.size = Pt(10.2)
        st.paragraph_format.space_after = Pt(4)


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        set_cell_shading(cell, "E8EEF5")
        for p in cell.paragraphs:
            p.paragraph_format.space_after = Pt(0)
            for r in p.runs:
                set_font(r, size=8.8, bold=True, color="0B2545")
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = val
    for row in table.rows:
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                for r in p.runs:
                    set_font(r, size=8.6)
    doc.add_paragraph()


def split_table_row(line):
    return [x.strip() for x in line.strip().strip("|").split("|")]


def markdown_to_docx(md):
    doc = Document()
    style_doc(doc)

    title_done = False
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1
            continue
        if line.startswith("# "):
            text = line[2:].strip()
            if not title_done:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                r = p.add_run(text)
                set_font(r, size=22, bold=True, color="0B2545")
                title_done = True
            else:
                p = doc.add_paragraph(style="Heading 1")
                p.add_run(text)
            i += 1
            continue
        if line.startswith("## "):
            p = doc.add_paragraph(style="Heading 1")
            p.add_run(line[3:].strip())
            i += 1
            continue
        if line.startswith("### "):
            p = doc.add_paragraph(style="Heading 2")
            p.add_run(line[4:].strip())
            i += 1
            continue
        if line.startswith("#### "):
            p = doc.add_paragraph(style="Heading 3")
            p.add_run(line[5:].strip())
            i += 1
            continue
        if line.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.add_run(line[2:].strip())
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and lines[i + 1].startswith("|"):
            headers = split_table_row(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(split_table_row(lines[i]))
                i += 1
            add_table(doc, headers, rows)
            continue
        p = doc.add_paragraph()
        p.add_run(line)
        i += 1

    return doc


REPORT = r"""# AI产业链投资全景报告 4.0：投行框架 + Serenity供应链瓶颈版

生成日期：2026-06-03  
复盘对象：《AI产业链投资全景报告_2.0》与《AI产业链投资全景报告_3.0_Serenity复盘版》  
定位：产业研究、投资框架、股票池复盘，不构成任何证券买卖建议。  
说明：Serenity skill 缓存版本可用，但本机 `skills update serenity-aleabitoreddit -y` 命令不可用，因此未能刷新到最新半小时语料；已用公开财报、行情和公司投资者关系材料补充校验。

## 一、投资委员会摘要

4.0 的核心结论：AI 产业链已经从“GPU 龙头单点叙事”进入“AI factory 全系统资本开支周期”。真正的投资机会不只在 NVIDIA，而在 GPU/ASIC、先进制程、先进封装、HBM、光互联、电力、液冷、高速 PCB/CCL、服务器 ODM、测试设备、关键材料共同组成的资本开支闭环。

对 2.0 和 3.0 的修正如下：2.0 足够全面，但像产业地图；3.0 有瓶颈思维，但覆盖不够。4.0 采用投行研究框架：先看需求真实性，再看利润池迁移，再识别硬瓶颈，最后结合估值和近期走势决定股票池分层。

当前最强的产业主线是五条：

- AI 算力平台：NVDA、TSM、AVGO、MRVL、AMD；A 股映射为工业富联、浪潮信息、华勤技术、中科曙光。
- 存储与 HBM：MU、Samsung、SK Hynix、SNDK；A 股更多是设备、材料和模组间接受益。
- 光互联/CPO：LITE、COHR、AAOI、AXTI、SIVE/IQE；A 股映射为中际旭创、新易盛、天孚通信、华工科技、中天科技、罗博特科。
- 高端 PCB/CCL：沪电股份、深南电路、胜宏科技、生益科技等，是 A 股最接近“订单兑现 + 供应链瓶颈”的方向之一。
- AI 基础设施：电力、变压器、液冷、UPS、储能、800V DC，海外看 VST、CEG、ETN、VRT、FLNC，A 股看科华数据、盛弘股份、麦格米特、英维克、金盘科技等。

## 二、为什么 3.0 不够：这次如何补全

3.0 的问题不是方向错，而是“太像一篇 Serenity 框架注释”。它强调了上游瓶颈，但没有像 2.0 那样把 AI 产业链铺全，也没有充分展开 A 股可投标的、估值与近期走势、利润池迁移、阶段判断。

4.0 做三件事：

- 恢复全景：覆盖 hyperscaler、GPU/ASIC、CPU、HBM、先进封装、光互联、PCB/CCL、服务器、液冷、电力、测试设备、材料、机器人/物理 AI。
- 加入资本市场判断：每个方向区分“确定性复利”“高赔率瓶颈”“主题弹性”“伪相关/高估值风险”。
- 加入走势复盘：用 A 股近 60 日和年内涨跌幅、美股最新行情，判断资金正在奖励哪些环节，哪些环节只是叙事还没兑现。

## 三、需求底座：AI capex 不是故事，已经进入财报

AI 产业链的第一层不是某家公司，而是 hyperscaler 的资本开支。只要 MSFT、GOOGL、META、AMZN、Oracle、xAI、OpenAI/Anthropic 继续签算力、买芯片、建数据中心，下游硬件链条就会持续有订单。

公开财报给出的证据很硬：

- NVIDIA FY2027 Q1 收入 816 亿美元，同比 +85%；数据中心收入 752 亿美元，同比 +92%；数据中心网络收入 148 亿美元，同比 +199%。这说明 AI factory 从 GPU 扩展到网络、存储、边缘和物理 AI。
- Microsoft FY2026 Q3 收入 829 亿美元，Azure 和其他云服务收入同比 +40%；AI business 年化收入 run-rate 超过 370 亿美元，同比 +123%。
- Meta Q1 2026 收入 563 亿美元，同比 +33%；2026 年 capex 指引上调至 1250-1450 亿美元，原因包括更高组件价格和数据中心容量。
- Amazon Q1 2026 AWS 收入同比 +28%；AWS 芯片业务年化收入 run-rate 超过 200 亿美元；Amazon 披露 AI 投资导致过去 12 个月物业设备采购显著增加。
- TSMC 2026 Q1 收入 359 亿美元，Q2 指引提升至 390-402 亿美元，毛利率指引 65.5%-67.5%。
- Broadcom FY2026 Q1 AI 收入 84 亿美元，同比 +106%，Q2 AI 半导体收入预期 107 亿美元。
- Marvell FY2027 Q1 收入 24.18 亿美元，同比 +28%，并上调 FY2027/FY2028 收入展望，明确提到 800G/1.6T optics、51.2T Ethernet、NPO/CPO、custom XPU。
- Micron FY2026 Q2 收入 238.6 亿美元，GAAP 毛利率 74.4%，并给出 FY2026 Q3 收入 335 亿美元、毛利率约 81% 的指引。
- Dell FY2027 Q1 AI-optimized servers 收入 161 亿美元，同比 +757%，全年 AI 服务器收入预计约 600 亿美元。

投行式判断：这不是单点产品周期，而是数据中心资本开支周期。问题不再是“AI 会不会花钱”，而是“钱流向哪个瓶颈，哪个瓶颈的供给弹性最差，哪个标的的估值还没完全反映”。

## 四、方法论：用四层筛选代替概念炒作

### 1. 需求真实性

必须能落到客户、合同、capex、收入或订单。只说“AI相关”不够，必须回答：客户是谁？收入占比多少？海外大客户是否认证？是否有明确 800G/1.6T、HBM、AI server、液冷数据中心订单？

### 2. 瓶颈硬度

真正的瓶颈有四个特征：替代供应少、认证周期长、涨价可被下游吸收、供给扩张慢。Serenity 的强项就在这里：不买最明显的 shovel seller，而是向上游找衬底、激光器、epi、材料、变压器、测试设备等更稀缺位置。

### 3. 利润池和议价权

收入增长不等于股东回报。服务器 ODM 可能收入很大但毛利率薄；材料、芯片、光器件、测试设备可能收入小但利润率高。报告把“收入弹性”和“利润弹性”分开评估。

### 4. 估值和时点

强产业不等于任何价格都能买。当前 A 股光模块和部分 PCB 已经非常强，趋势强但估值容错下降。液冷、电力、机器人链条有些还在验证期，不能用同一个估值框架处理。

## 五、AI产业链利润池全景

| 层级 | 价值来源 | 核心瓶颈 | 海外代表 | A股/港股映射 | 当前阶段 |
|---|---|---|---|---|---|
| Hyperscaler需求 | 云收入、AI服务、模型推理 | 资本开支持续性 | MSFT、GOOGL、META、AMZN、ORCL | 腾讯、阿里、百度、字节生态链 | 需求确认，关注ROI压力 |
| GPU/加速卡 | 训练/推理算力 | GPU、NVLink、软件生态 | NVDA、AMD | 海光信息、寒武纪、景嘉微等 | 海外强，国产替代是另一条线 |
| ASIC/XPU | 定制算力降成本 | TPU/ASIC设计、SerDes、HBM接口 | AVGO、MRVL、Alchip、GUC | 世芯-KY、创意电子，A股间接较多 | 2026-2027重要增量 |
| CPU/DPU/NIC | 推理和网络卸载 | ARM CPU、SmartNIC、DPU | ARM、NVDA、AVGO、MRVL | 中科曙光、浪潮信息、工业富联 | 推理时代权重上升 |
| 先进制程 | 晶圆制造 | 3nm/2nm、良率、产能 | TSM、ASML | 中芯国际、华虹、北方华创 | TSM确定性最高 |
| 先进封装 | GPU/ASIC+HBM集成 | CoWoS、SoIC、HBM堆叠 | TSM、ASE、Amkor | 长电科技、通富微电、华天科技 | 供给约束仍强 |
| HBM/DRAM | 存储墙 | HBM3E/HBM4、DRAM定价 | MU、SK Hynix、Samsung | 兆易创新、北京君正、澜起科技间接 | 利润池快速扩张 |
| NAND/SSD | 推理数据和存储 | 企业SSD、控制器、NAND价格 | SNDK、MU、SIMO、Phison | 江波龙、佰维存储等 | 从周期转向AI数据墙 |
| 光模块 | 集群互联 | 800G/1.6T、CPO/NPO | LITE、COHR、AAOI | 中际旭创、新易盛、天孚通信、华工科技 | A股最强主线之一 |
| 光子上游 | 激光、InP、epi | InP substrate、CW/DFB laser | AXTI、IQE、SIVE、MTSI | 源杰科技、长光华芯、罗博特科 | 高赔率但波动大 |
| PCB/CCL | 高速信号底板 | 高层数、高频高速、低损耗材料 | TTM、Ibiden | 沪电股份、胜宏科技、深南电路、生益科技 | A股硬瓶颈主线 |
| 服务器/ODM | 交付成套系统 | AI server、rack、供应链 | DELL、SMCI、Quanta | 工业富联、浪潮信息、华勤技术 | 收入高，毛利要验证 |
| 液冷/热管理 | 功率密度提升 | CDU、冷板、泵阀、冷却液 | VRT、Modine | 英维克、高澜股份、申菱环境 | 逻辑强，走势分化 |
| 电力/电网 | 数据中心落地 | 变压器、开关柜、UPS、发电 | VST、CEG、ETN、VRT、FLNC | 科华数据、盛弘股份、麦格米特、金盘科技 | 长周期但选股难 |
| 设备/测试 | 良率和量产 | 光电测试、burn-in、玻璃基板 | AEHR、TER、ONTO、LPK | 长川科技、拓荆科技、华峰测控 | 国产设备弹性强 |
| 物理AI/机器人 | 边缘智能和执行 | 减速器、传感器、丝杠、电机 | TSLA链、VPG、AEVA | 绿的谐波、柯力传感、贝斯特、鸣志电器 | 长期大，短期验证期 |

## 六、板块深度拆解

### 1. GPU/AI平台：确定性最高，但不是赔率最高

NVIDIA 仍是 AI 产业链第一锚。它的财报已经从 GPU 走向系统级平台：compute、networking、AI factory、edge computing、robotics 和 physical AI 全部进入叙事。但从投资角度，NVIDIA 更适合作为核心仓，不适合作为高赔率仓。因为市场已经知道它是王者，超额收益要么来自业绩持续超预期，要么来自上游瓶颈放大。

TSMC 是 AI 产业链的第二锚，类似“全球 AI 算力的铸币厂”。如果只买一个制造端复利资产，TSMC 的产业地位强于绝大多数设备和封测公司。风险主要是地缘、估值和资本开支周期。

### 2. ASIC/XPU：2026-2027的利润池迁移

Broadcom 和 Marvell 是 GPU 之外最重要的半导体主线。Broadcom 的 AI 收入同比高增，来自 custom AI accelerators 和 AI networking；Marvell 则把 800G/1.6T、51.2T Ethernet、NPO/CPO 和 custom XPU 放在同一条增长线上。这意味着未来 AI 集群不只买 GPU，还会买定制 ASIC、交换芯片、SerDes、光互联和封装。

投资含义：如果看好 hyperscaler 降低算力成本、提高定制化比例，就不能只看 NVDA，也要看 AVGO/MRVL 及其上游供应链。

### 3. HBM/存储：从传统周期品变成AI数据墙

Micron 的财报是非常强的信号：FY2026 Q2 收入 238.6 亿美元，GAAP 毛利率 74.4%，Q3 指引毛利率约 81%。这不是普通内存周期的温和复苏，而是 AI 对 HBM、DDR5、企业 SSD 的结构性拉动。

Serenity 对 MU、SNDK、Samsung、SK Hynix 的核心逻辑是：AI 集群里“数据搬运和存储”正在变成第二个算力瓶颈。风险在于存储价格过快上涨后，市场容易把峰值毛利当永续毛利；因此应跟踪合约、预付款、HBM良率、扩产节奏和客户议价。

### 4. 光互联/CPO：最高赔率，但已经很热

光互联是 4.0 报告的核心阿尔法来源之一。800G/1.6T 光模块、OCS、CPO/NPO、硅光、CW/DFB 激光器、InP 衬底共同决定大规模 AI 集群能否横向扩展。Serenity 的强观点是：不要停在光模块，要继续向上游追踪 InP、epi、激光器和关键材料。

海外链条：LITE/COHR 是成熟平台，AAOI 是美国本土高 beta 光模块，SIVE 是 merchant laser 的高赔率验证仓，AXTI/IQE 是 InP 上游瓶颈。  
A 股链条：中际旭创、新易盛、天孚通信是最强主线，华工科技和中天科技有光通信/器件弹性，罗博特科体现硅光/设备想象力但估值和兑现风险更高。

### 5. PCB/CCL：A股最应该认真看的硬瓶颈之一

2.0 把 PCB/CCL 放进报告是对的。4.0 进一步明确：高速 PCB 和低损耗 CCL 是 A 股里少数可以直接受益于 AI server、switch、800G/1.6T 和高频高速信号的环节。沪电股份、深南电路、胜宏科技的强势不是纯概念，而是订单、产品结构和海外客户共同驱动。

风险是估值已经抬升，未来要看 AI 订单占比、毛利率、产能利用率、客户集中度和新产能释放后是否压价。

### 6. 服务器/ODM：收入弹性大，利润弹性要挑

Dell 的 AI-optimized servers 收入同比 +757%，说明 AI server 已经从订单故事进入收入兑现。A 股工业富联是最直接的全球 ODM 映射之一，华勤技术也属于交付链条。浪潮信息和中科曙光更多受国内算力建设驱动。

投行视角要注意：服务器链条常常“收入巨大但毛利率薄”。真正要看的是是否能向 rack-level integration、液冷、网络、供电、软件管理上延伸，提高每台服务器的利润含量。

### 7. 电力/液冷：长期逻辑最硬，短期选股最难

AI 数据中心的功率密度已经把电力和散热推成硬瓶颈。海外 VST/CEG 是发电与核电敞口，ETN/VRT 是电力设备和机房基础设施，FLNC 是储能和电力架构弹性。A 股对应科华数据、盛弘股份、麦格米特、英维克、高澜股份、金盘科技等。

但 A 股走势显示：液冷和电力不是无脑上涨。英维克近 60 日仍偏弱，高澜股份也没有跟光模块/PCB 一样走主升。说明资金需要看到订单和盈利，而不是只接受“功率密度提升”的逻辑。

### 8. 半导体设备/测试：国产替代与AI扩产叠加

长川科技、拓荆科技等近期明显强势，体现 A 股对半导体设备的重新定价。AI 扩产带来先进制程、先进封装、HBM、光电测试、burn-in、硅光测试需求。海外 Serenity 关注 AEHR、LPK、MSSCorps 等，逻辑是“量产前的良率和测试瓶颈”。

A 股设备股的问题是估值常常先于订单上涨。要看在手订单、下游资本开支、产品进入先进制程/封装的真实比例。

### 9. 机器人/物理AI：长期大机会，但不是数据中心主链

绿的谐波、柯力传感、贝斯特、鸣志电器、五洲新春、北特科技等是物理 AI/机器人链条。它们的长期空间很大，但和 AI 数据中心主链不是同一条现金流路径。当前数据中心链条有 NVIDIA、Microsoft、Meta、Amazon、Dell 这些财报级证据；机器人链条更多还在样机、送样、小批量和预期交易阶段。

因此，机器人可以作为验证仓，而不是替代光模块、PCB、HBM、电力这些已经有订单兑现的主仓。

## 七、股票池分层：资本专家版

| 层级 | 定义 | 海外标的 | A股/港股标的 | 操作原则 |
|---|---|---|---|---|
| S级核心复利 | 龙头地位强、收入已兑现、客户确定 | NVDA、TSM、AVGO、MU | 中际旭创、沪电股份、工业富联 | 回调分批，不追极端情绪 |
| A级硬瓶颈 | 供应链位置硬、订单或客户逐步验证 | MRVL、LITE、COHR、AAOI、DELL、VRT | 新易盛、天孚通信、深南电路、胜宏科技、华工科技、麦格米特 | 趋势强但估值高，盯业绩兑现 |
| B级高赔率验证 | 小市值/高弹性/资格认证期 | SIVE、AXTI、IQE、NBIS、FLNC | 罗博特科、长川科技、拓荆科技、贝斯特、柯力传感 | 小仓位，证据增强才加仓 |
| C级主题弹性 | 相关性强但利润链条不够硬 | CRWV、IREN、SMCI | 浪潮信息、中科曙光、英维克、科华数据、盛弘股份 | 只做验证，不把叙事当兑现 |
| D级谨慎 | 估值高、业绩弱、链条未验证 | 高债务/高ATM AI云、部分纯故事股 | 部分机器人/液冷/电力高估值个股 | 等订单或估值重置 |

## 八、近期走势复盘：资金正在买什么

### A股走势：最强是光模块、PCB、设备，液冷/机器人分化

东方财富最新接口显示，A 股 AI 主线呈现显著分化。部分成交额字段在查询时为 0，说明可能处于非连续交易时段，但 60 日与年内涨跌幅可用于趋势判断。

| 板块 | 标的 | 现价 | PE(TTM) | 近60日 | 年初至今 | 判断 |
|---|---|---:|---:|---:|---:|---|
| 光模块 | 中际旭创 | 1200.00 | 89.5 | +115.8% | +97.0% | 最强主线，估值容错下降 |
| 光模块 | 新易盛 | 757.89 | 70.3 | +88.9% | +75.9% | 订单兑现型强趋势 |
| 光器件 | 天孚通信 | 491.80 | 176.4 | +46.9% | +142.2% | 强势但估值高 |
| 光通信 | 华工科技 | 155.00 | 91.7 | +45.4% | +95.4% | 光通信+设备弹性 |
| 光通信/电缆 | 中天科技 | 43.89 | 46.9 | +52.3% | +142.2% | 资金强关注 |
| PCB | 沪电股份 | 131.01 | 58.6 | +72.5% | +80.5% | A股硬瓶颈代表 |
| PCB | 深南电路 | 398.80 | 74.7 | +50.1% | +73.5% | 高端PCB平台重估 |
| PCB | 胜宏科技 | 348.00 | 73.1 | +23.0% | +21.9% | 相对滞后但仍在主线 |
| AI服务器 | 工业富联 | 80.02 | 39.1 | +45.2% | +29.7% | 全球AI服务器映射 |
| 服务器 | 浪潮信息 | 65.01 | 37.4 | +9.7% | -2.3% | 国内算力链，趋势弱于工业富联 |
| 设备 | 长川科技 | 207.66 | 83.8 | +58.7% | +105.0% | 半导体测试强势 |
| 设备 | 拓荆科技 | 595.02 | 102.3 | +54.7% | +80.3% | 先进制程/设备重估 |
| 硅光/设备 | 罗博特科 | 688.00 | 亏损 | +74.1% | +194.9% | 高弹性高风险 |
| 液冷 | 英维克 | 67.52 | 178.3 | -13.9% | -17.8% | 逻辑强但资金暂未认可 |
| 液冷 | 高澜股份 | 36.90 | 368.9 | -4.6% | +20.3% | 估值与订单需验证 |
| 电源 | 麦格米特 | 159.30 | 604.9 | +23.9% | +76.9% | 高预期，高波动 |
| 电力电子 | 盛弘股份 | 50.41 | 32.3 | +11.3% | +33.4% | 估值相对可比，但需订单 |
| 机器人 | 绿的谐波 | 305.00 | 408.9 | +43.2% | +58.8% | 龙头辨识度高，估值极贵 |
| 机器人 | 柯力传感 | 60.87 | 55.9 | +0.5% | -15.5% | 基本面底较好，趋势弱 |
| 机器人 | 贝斯特 | 23.56 | 42.0 | +7.3% | -10.4% | 丝杠验证仓，估值较友好 |

### 美股走势：光互联、MRVL、存储、电力和服务器轮动强

截至 2026-06-03 UTC 附近的金融数据，AI 美股主线仍很强，但波动更大：

| 方向 | 标的 | 当前信号 | 解读 |
|---|---|---|---|
| AI平台 | NVDA 222.82美元，PE约33.9；TSM 446.69美元 | 核心平台继续强势 | 龙头仍是底仓，不是赔率最高处 |
| ASIC | AVGO +4.7%；MRVL +32.6% | MRVL 因 800G/1.6T、CPO、custom XPU 展望强烈重估 | ASIC/互联是新增利润池 |
| 存储 | MU 1064.10美元，+2.8% | 存储毛利率和指引极强 | HBM/DRAM/NAND进入结构性重估 |
| 光互联 | LITE +13.7%；COHR +17.6%；AAOI +9.0%；AXTI +1.2% | 光互联仍是高 beta 主线 | 越涨越要看订单、稀释和产能兑现 |
| Neocloud | NBIS -1.6%；CRWV -4.4%；IREN +1.9% | 分化明显 | 客户质量、融资方式、债务和ATM决定估值 |
| 电力 | VST +2.1%；CEG +2.6%；ETN +4.4%；VRT +3.4%；FLNC +2.8% | 电力基础设施仍受资金追捧 | 长逻辑硬，但利率和估值敏感 |
| 服务器 | SMCI +7.0%；DELL -6.6% | Dell 财报强但短线波动，SMCI反弹 | 服务器链条收入强，毛利和库存是核心 |

## 九、分市场投资框架

### 1. 美股组合

美股适合做“核心平台 + 上游瓶颈”的组合。核心平台包括 NVDA、TSM、AVGO、MU；上游瓶颈包括 MRVL、LITE、COHR、AAOI、AXTI、SIVE/IQE；基础设施包括 VST、CEG、ETN、VRT、FLNC；交付链包括 DELL、SMCI。

稳健组合可以偏 NVDA/TSM/AVGO/MU/VRT/DELL；进攻组合才加入 AAOI、AXTI、SIVE、IQE、FLNC、NBIS 等高波动标的。

### 2. A股组合

A 股最清晰的三条线是光模块、PCB/CCL、AI服务器/设备。更激进的方向是硅光、机器人、电力电子和液冷。当前强趋势已经反映很多预期，不能简单追涨。

更稳健的 A 股观察池：

- 光模块/光器件：中际旭创、新易盛、天孚通信、华工科技。
- PCB/CCL：沪电股份、深南电路、胜宏科技、生益科技。
- 服务器/ODM：工业富联、华勤技术、浪潮信息。
- 设备：长川科技、拓荆科技、北方华创、中微公司。
- 液冷/电源：英维克、科华数据、盛弘股份、麦格米特。
- 物理 AI 验证仓：绿的谐波、柯力传感、贝斯特。

## 十、关键标的简评

### 海外重点

NVDA：核心仓，AI factory 的中枢。优点是收入、毛利、生态都强；风险是市值巨大后弹性下降，以及中国收入限制。  
TSM：制造端最强复利资产。优点是先进制程/先进封装不可替代；风险是地缘和估值。  
AVGO：ASIC + AI networking 龙头。优点是 AI 收入高增且现金流强；风险是估值和客户集中。  
MRVL：AI互联和 custom XPU 的高 beta。优点是产业位置正在被市场重新定价；风险是涨幅后预期非常高。  
MU：存储重估代表。优点是毛利和指引强；风险是市场把峰值周期当永续。  
LITE/COHR：成熟光子平台。优点是客户和产能质量；风险是已经很热。  
AAOI/AXTI/SIVE/IQE：Serenity 式高赔率瓶颈。优点是弹性大；风险是客户推断、融资、稀释、流动性和价格波动。  
DELL/SMCI：AI server 交付链。优点是收入兑现；风险是毛利率、库存和供应链约束。  
VRT/ETN/VST/CEG/FLNC：AI基础设施。优点是电力瓶颈长期真实；风险是利率、政策和估值。

### A股重点

中际旭创：A 股 AI 光模块龙头之一，趋势最强。风险是估值高、客户集中和海外订单预期过满。  
新易盛：800G/1.6T 订单弹性强，趋势强。风险是毛利率和产能爬坡能否持续。  
天孚通信：光器件平台属性强，年内涨幅大。风险是高估值对业绩非常敏感。  
沪电股份：高端 PCB 硬瓶颈代表，基本面和趋势共振。风险是预期透支。  
深南电路：综合 PCB/封装基板平台，受 AI 高速板拉动。风险是业务结构复杂，估值要求高。  
胜宏科技：AI PCB 弹性较大但近期相对滞后。风险是订单验证和盈利弹性。  
工业富联：全球 AI server/rack 交付链核心映射，市值大但确定性较高。风险是毛利率和苹果/服务器结构切换。  
长川科技/拓荆科技：设备侧强势，受国产替代和 AI 扩产共振。风险是估值和订单节奏。  
罗博特科：硅光/设备/高弹性标的，年内涨幅巨大。风险是亏损、估值和兑现。  
英维克/高澜股份：液冷逻辑强但走势弱，说明市场等待订单和利润。  
麦格米特/科华数据/盛弘股份：电源、电力电子、数据中心供电方向。风险是泛电力主题和真实 AI 数据中心订单要分清。  
绿的谐波：机器人核心部件龙头辨识度强，但 PE 极高。  
柯力传感：传感器平台和机器人力觉潜力，估值相对更可研究，但趋势偏弱。  
贝斯特：精密制造+丝杠潜在龙头，估值相对友好，但机器人业务放量还需验证。

## 十一、组合建议：三种投资者画像

| 投资者类型 | 核心目标 | 组合思路 | 风险控制 |
|---|---|---|---|
| 稳健型 | 参与AI长期资本开支，不追小票 | NVDA/TSM/AVGO/MU + 中际/沪电/工业富联 | 分批，回撤买，避免高PE小票重仓 |
| 平衡型 | 兼顾确定性和瓶颈弹性 | 核心平台60%，光互联/PCB/电力30%，验证仓10% | 每月复盘订单和毛利，跌破基本面假设减仓 |
| 进攻型 | 追求 Serenity 式上游瓶颈赔率 | AAOI/AXTI/SIVE/IQE/MRVL + A股硅光/设备/机器人验证仓 | 单票小仓位，拒绝高ATM/高债务/纯OSINT标的重仓 |

## 十二、未来三个月跟踪清单

- Mag7 2026 capex 是否继续上修，尤其 MSFT、GOOGL、META、AMZN。
- NVIDIA FY27 Q2 指引是否继续超预期，数据中心 networking 增速是否维持高位。
- Broadcom Q2 AI semiconductor revenue 是否达到 107 亿美元附近。
- Marvell AI bookings、800G/1.6T、CPO/NPO、custom XPU 指引是否继续上调。
- Micron Q3 毛利率是否接近 81%，HBM/数据中心存储是否继续涨价。
- Dell AI server 全年 600 亿美元收入目标是否有进一步上修。
- A 股光模块三强的中报订单、毛利率、海外客户占比。
- PCB/CCL 公司 AI 产品占比和新增产能利用率。
- 液冷公司是否出现真正的头部数据中心订单。
- 机器人链条是否从送样、小批量进入可量化订单。
- 小市值海外瓶颈股是否出现 ATM、二次发行、可转债或管理层减持。

## 十三、风险和反证

最大的反证不是“AI 不重要”，而是 AI capex 的 ROI 被质疑，导致 hyperscaler 放缓建设节奏。如果 Microsoft、Meta、Amazon、Google 的资本开支指引下修，硬件链条会先杀估值。

第二个反证是供给瓶颈快速缓解。如果 HBM、CoWoS、1.6T 光模块、液冷、电力设备供给释放快于预期，涨价逻辑会变成降价逻辑。

第三个反证是技术路线切换。CPO、NPO、LPO、铜互联、硅光、800V DC、液冷、风冷、不同 ASIC 路线都会改变利润池分配。

第四个反证是估值已经提前兑现。A 股光模块、天孚通信、罗博特科、绿的谐波、麦格米特等已经有很高预期，基本面稍弱就可能大幅波动。

## 十四、最终结论

AI 产业链 4.0 的投资框架可以浓缩成一句话：用 hyperscaler capex 和 NVIDIA 财报确认需求，用 TSMC/CoWoS/HBM/光互联/电力/PCB 找瓶颈，用订单、毛利率、客户和融资质量过滤股票，用近期走势判断资金是否已经过度定价。

最值得继续深挖的五个方向：

- 光互联/CPO 及上游 InP、激光器、epi。
- HBM/DRAM/NAND/企业SSD。
- 高端 PCB/CCL 和高速材料。
- 数据中心电力、液冷、800V DC。
- 先进封装、测试设备和硅光设备。

A 股当前最强主线是光模块、PCB、半导体设备、工业富联等 AI server 链条；机器人和液冷仍值得跟踪，但需要订单兑现后才适合升为主仓。海外当前最强主线是 NVDA/TSM/AVGO/MRVL/MU 的核心平台与光互联、存储、电力基础设施的轮动。越接近 Serenity 式高赔率小票，越要严格控制仓位和证据等级。

## 十五、主要资料来源

- NVIDIA FY2027 Q1 results：https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-First-Quarter-Fiscal-2027/default.aspx
- Microsoft FY2026 Q3 results：https://www.microsoft.com/en-us/Investor/earnings/FY-2026-Q3/press-release-webcast
- Meta Q1 2026 results：https://investor.atmeta.com/investor-news/press-release-details/2026/Meta-Reports-First-Quarter-2026-Results/
- Amazon Q1 2026 results：https://ir.aboutamazon.com/news-release/news-release-details/2026/Amazon-com-Announces-First-Quarter-Results/
- TSMC Q1 2026 quarterly results：https://investor.tsmc.com/english/quarterly-results
- Broadcom FY2026 Q1 results：https://investors.broadcom.com/node/63976/pdf
- Marvell FY2027 Q1 results：https://www.nasdaq.com/press-release/marvell-technology-inc-reports-first-quarter-fiscal-year-2027-financial-results-2026
- Micron FY2026 Q2 results：https://micron.gcs-web.com/news-releases/news-release-details/micron-technology-inc-reports-results-second-quarter-fiscal-2026
- Dell FY2027 Q1 results：https://www.dell.com/en-us/dt/corporate/newsroom/announcements/detailpage.press-releases~usa~2026~05~dell-technologies-delivers-first-quarter-fiscal-2027-financial-results.htm
- Serenity / @aleabitoreddit skill 本地缓存：methodology、theses、articles、track-record。
- A 股行情与估值：东方财富 push2 行情接口，查询时间为 2026-06-03。
"""


def main():
    MD.write_text(REPORT, encoding="utf-8")
    doc = markdown_to_docx(REPORT)
    doc.save(DOCX)
    print(DOCX)
    print(MD)


if __name__ == "__main__":
    main()
