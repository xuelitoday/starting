# -*- coding: utf-8 -*-
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


OUT_DIR = Path(r"C:\Users\xue\Documents\New project")
DOCX = OUT_DIR / "AI产业链投资全景报告_3.0_Serenity复盘版.docx"
MD = OUT_DIR / "AI产业链投资全景报告_3.0_Serenity复盘版.md"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_east_asia_font(run, font_name="Microsoft YaHei"):
    if run._element.rPr is None:
        run._element.get_or_add_rPr()
    if run._element.rPr.rFonts is None:
        r_fonts = OxmlElement("w:rFonts")
        run._element.rPr.append(r_fonts)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in {"top": top, "start": start, "bottom": bottom, "end": end}.items():
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_width(table, widths):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:type"), "dxa")
    tbl_w.set(qn("w:w"), str(sum(widths)))
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            cell.width = Inches(widths[idx] / 1440)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:type"), "dxa")
            tc_w.set(qn("w:w"), str(widths[idx]))
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_margins(cell)


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.style = f"Heading {level}"
    run = p.add_run(text)
    run.bold = True
    return p


def add_body(doc, text, bold_label=None):
    p = doc.add_paragraph()
    p.style = "Normal"
    if bold_label:
        r = p.add_run(bold_label)
        r.bold = True
        p.add_run(text)
    else:
        p.add_run(text)
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(item)


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = h
        set_cell_shading(hdr[i], "F2F4F7")
        for p in hdr[i].paragraphs:
            for r in p.runs:
                r.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = val
    set_table_width(table, widths)
    for row in table.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                for r in p.runs:
                    r.font.size = Pt(9)
    doc.add_paragraph()
    return table


def style_document(doc):
    sec = doc.sections[0]
    sec.top_margin = Inches(1)
    sec.bottom_margin = Inches(1)
    sec.left_margin = Inches(1)
    sec.right_margin = Inches(1)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for name, size, color, before, after in [
        ("Heading 1", 16, "2E74B5", 16, 8),
        ("Heading 2", 13, "2E74B5", 12, 6),
        ("Heading 3", 12, "1F4D78", 8, 4),
    ]:
        st = styles[name]
        st.font.name = "Calibri"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        st.font.size = Pt(size)
        st.font.color.rgb = RGBColor.from_string(color)
        st.font.bold = True
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)


def build_markdown():
    return """# AI产业链投资全景报告 3.0：Serenity供应链瓶颈复盘版

生成日期：2026-06-02  
原始底稿：AI产业链投资全景报告_2.0.docx  
方法来源：Serenity / @aleabitoreddit 供应链瓶颈投资 skill（缓存版本；本地 `skills update` 命令不可用，未能刷新到最新半小时版本）

## 一、执行摘要

2.0 报告的主线是正确的：AI 投资不应只看应用层，而要沿着算力系统向上游追踪，寻找电力、散热、先进封装、HBM、光模块、PCB/CCL 等瓶颈。3.0 的修正是把“产业链罗列”升级为“瓶颈排序”：不是每个环节都值得同等权重，真正的超额收益来自被下游巨额 capex 强制购买、短期难以替代、仍未被充分定价的上游单点。

新的核心判断是：2026 年 AI 产业链的主战场从“GPU 是否短缺”转向“集群能否被供电、互联、封装、存储、散热和交付”。NVIDIA 与 hyperscaler capex 仍是需求源头，但更高赔率通常不在最显眼的 GPU，而在光互联、InP/激光、HBM/NAND、先进封装、变压器/电力设备、液冷与高端 PCB/CCL。

组合层面建议采用“三层仓位”：核心仓持有确定性平台和硬瓶颈；弹性仓押注资格认证期的上游小市值瓶颈；验证仓跟踪还未体现收入、但产业位置可能变硬的新链条。

## 二、对 2.0 报告的复盘

2.0 报告优点有三点：第一，它没有停留在 AI 应用，而是把视角推到电力、散热、先进封装、HBM、光模块、PCB/CCL；第二，它把海外主链和 A 股映射放在一起，适合中国投资者做横向比较；第三，它意识到 AI 的瓶颈会迁移，而不是固定在 GPU。

需要修正的地方也很明确：第一，环节列得较全，但缺少“谁是单点瓶颈”的强弱排序；第二，对光互联上游材料、InP 衬底、激光器、Epiwafer 的拆解不够深；第三，对 neocloud、hyperscaler 客户质量、融资方式、稀释风险的权重不够；第四，对 A 股映射更像“相关性筛选”，还需要用客户认证、毛利率、资本开支、订单可见度来过滤。

## 三、Serenity 方法框架：从显性龙头转向真实瓶颈

Serenity 的核心方法不是买最大、最热、最容易理解的公司，而是沿着 BOM 多跳追踪：

- 从 hyperscaler capex 出发，向下追踪 GPU/ASIC、HBM、先进封装、服务器、光互联、电力和散热。
- 再继续向上游追踪到衬底、激光器、晶圆、材料、变压器、液冷核心件和高频材料。
- 问一个问题：如果这个环节停供，下游是否会停摆？有没有第二来源？价格上涨是否能被下游吸收？
- 对单个公司再加五个过滤器：Mag7 客户、真实 GAAP 毛利、资格认证周期、稀释/ATM、融资与客户信用质量。

用这个框架看 AI 产业链，NVIDIA 和 TSMC 是确定性底座，但最有赔率的研究方向通常是：CPO/光模块的激光与 InP 链条、HBM/企业 SSD、先进封装测试、电力变压器/800V DC、液冷和高速 PCB/CCL。

## 四、AI产业链七层地图

| 层级 | 关键问题 | 硬瓶颈 | 代表公司/方向 | 投资判断 |
|---|---|---|---|---|
| 需求源 | Mag7 是否继续砸 capex | AI 云资本开支 | MSFT、GOOGL、META、AMZN | 需求底座，观察 capex 指引和现金流压力 |
| 计算 | GPU/ASIC 是否够用 | 高端 GPU、定制 ASIC | NVDA、AVGO、MRVL、AMD | 龙头确定，但估值反映度高 |
| 制造封装 | 芯片能否做出来 | TSMC先进制程、CoWoS/SoIC、HBM封装 | TSM、ASML、AMAT、LRCX、ASMPT | 核心仓方向，周期弹性叠加地缘风险 |
| 存储 | 训练/推理数据墙 | HBM、DDR5、企业SSD/NAND | MU、Samsung、SK Hynix、SNDK | 2026 重点，不再只是传统周期 |
| 互联 | 集群能否横向扩展 | 800G/1.6T、CPO、激光器、InP | LITE、COHR、AAOI、SIVE、AXTI、IQE | Serenity 最重视的上游瓶颈 |
| 物理基础设施 | 机房能否落地 | 电网、变压器、液冷、UPS、800V DC | VST、CEG、ETN、VRT、HPS.A、FLNC | AI capex 的第二曲线 |
| 交付与材料 | 服务器能否规模交付 | 高端PCB/CCL、ODM、连接器、散热 | SMCI、DELL、Quanta、沪电股份、胜宏科技、生益科技 | A 股映射重点，但要防估值透支 |

## 五、海外标的池：按 Serenity 风格分层

### 1. 核心仓：确定性强，但赔率不一定最高

NVIDIA 是 AI 计算的中心，FY2027 Q1 数据中心收入仍是验证 AI 需求强度的关键。但 Serenity 的取向是“持有中心，寻找上游瓶颈”，因为 NVIDIA 已被全市场充分研究。TSMC 是先进制程和封装的主干，是 AI 产业链最难绕开的复利资产。Broadcom 和 Marvell 则代表 ASIC 与高速互联方向，核心观察点是 hyperscaler 定制芯片和 CPO/NPO 进度。

### 2. 高赔率瓶颈仓：光互联、InP、激光器

Serenity 最典型的链条是：hyperscaler capex → TPU/ASIC → 光模块/OCS/CPO → 激光器 → InP epiwafer → InP 衬底 → 铟/镓/锗等材料。这个链条的关键不在“光模块很热”，而在光模块上游是否出现少数供应商控制的短缺。

重点观察：

- LITE/COHR：更成熟的光子平台，确定性更强，赔率低于早期小票。
- AAOI：美国本土垂直整合光模块/激光产能，弹性大，但要盯 ATM/稀释和产能兑现。
- SIVE：Serenity 最高关注的 CPO merchant laser 纯弹性方向，证据链强但仍处资格认证/收入转化期。
- AXTI/IQE：InP 衬底与 epiwafer 的上游瓶颈，波动极高，当前价格和政策风险必须重新校准。

### 3. 存储仓：从周期品到 AI 数据墙

AI 训练和推理提高了 HBM、DDR5、企业级 SSD、NAND 的战略地位。Serenity 对 MU、SNDK、Samsung、SK Hynix 的判断是：市场仍低估 AI 对存储需求的结构性改变。这里的关键不是“内存涨价”本身，而是价格上涨是否被长协、预付款、供需紧张和高毛利验证。

### 4. Neocloud 与电力仓：看合同质量和融资质量

Nebius/NBIS 在 Serenity 框架里胜出的原因不是“它也是 AI 云”，而是客户和融资结构更优：MSFT/META 等客户、NVDA 投资、较高 GAAP 毛利、避免劣质 ATM。相反，高债务、高 ATM、OpenAI 单一对手方风险都要打折。

电力链条是另一个持续瓶颈：数据中心耗电、变压器交期、PJM 电价、核电/燃气电站、储能、800V DC 架构，都会影响 AI 基建交付速度。VST、CEG、ETN、VRT、HPS.A、FLNC 等应按“订单、 backlog、定价权、政策支持”筛选。

## 六、A股映射：从相关性到硬瓶颈过滤

A 股 2.0 报告重点提到 PCB/CCL，这是正确方向，但 3.0 要加过滤器：

| 方向 | A股/港股观察 | Serenity式过滤问题 |
|---|---|---|
| 高速PCB | 沪电股份、胜宏科技、深南电路 | AI服务器/交换机订单是否直接放量？高层数、高频高速板占比是否提高？ |
| CCL/高频材料 | 生益科技、华正新材、南亚新材 | 是否真正进入海外AI服务器或高速交换机供应链？毛利率是否改善？ |
| 液冷 | 英维克、申菱环境、高澜股份 | 是系统集成还是核心部件？是否绑定头部数据中心客户？ |
| 电源/电力设备 | 科华数据、盛弘股份、金盘科技、特变电工等 | 是否受益于数据中心电力扩容，而不只是泛电网主题？ |
| 光模块 | 中际旭创、新易盛、天孚通信、源杰科技 | 800G/1.6T 占比、CPO 路线、海外客户、硅光/激光器自给能力 |
| 服务器/ODM | 工业富联、浪潮信息 | AI服务器收入占比、毛利率、库存和客户集中度 |
| 机器人/物理AI | 贝斯特、柯力传感、绿的谐波等 | 暂归“物理AI验证仓”，不能替代AI数据中心主链 |

结论：A 股里最接近 Serenity 瓶颈逻辑的是光模块、PCB/CCL、液冷、电源设备里的少数龙头。机器人链条值得长期研究，但它和数据中心 AI 主链不是同一条现金流验证路径。

## 七、近期走势复盘

截至 2026-06-02 查询口径，A 股映射标的呈现非常典型的 Serenity 式分化：市场奖励的是已经被订单、产能和海外客户验证的光模块、高速 PCB、AI 服务器；对液冷、泛电力和早期物理 AI 则更挑剔。

| 板块 | 近期强势标的 | 近60日/年内表现 | 复盘结论 |
|---|---|---|---|
| 光模块/光通信 | 中际旭创、新易盛、天孚通信、华工科技、中天科技 | 中际旭创约+121.5%/+95.7%；新易盛约+102.2%/+73.4%；天孚通信约+36.2%/+125.1%；中天科技约+48.8%/+136.7%。 | 市场仍在给 800G/1.6T、海外云厂 capex 和光互联瓶颈高溢价，是当前最强主线。 |
| 高速PCB/CCL | 沪电股份、深南电路、胜宏科技 | 沪电约+73.5%/+80.5%；深南约+50.2%/+73.5%；胜宏约+22.6%/+22.2%。 | 高端 PCB/CCL 已从“相关题材”变成 AI 服务器和交换机订单验证方向。 |
| AI服务器/ODM | 工业富联、浪潮信息 | 工业富联约+48.8%/+29.6%；浪潮信息约+11.5%/-2.3%。 | 工业富联更受益于全球 AI 服务器链条；浪潮信息受内需和估值约束，弹性弱一些。 |
| 液冷/数据中心 | 英维克、高澜股份、润泽科技 | 英维克约-14.2%/-17.8%；高澜约-1.2%/+20.3%；润泽约-15.2%/+52.0%。 | 液冷逻辑仍在，但走势说明资金更重视订单确定性和估值消化，不能只按渗透率故事买。 |
| 电源/电力设备 | 科华数据、盛弘股份、阳光电源、特变电工、双杰电气 | 科华约+5.5%/+7.7%；盛弘约+13.4%/+33.4%；阳光约+16.7%/+1.4%；特变约-15.4%/+17.6%。 | 泛电力链分化明显，只有能证明数据中心电力扩容受益的公司才有更高权重。 |

海外链条的近期风格也类似：市场更愿意给 CPO/光互联、HBM/存储、ASIC、AI 电力基础设施估值扩张；对高债务 neocloud、尚未收入兑现的小市值瓶颈股，则波动更大。Serenity 框架下，强势不是追涨理由，而是要求继续检查三件事：订单是否兑现、毛利率是否扩张、融资是否伤害股东。

## 八、组合框架

### 核心仓（50%-60%）

目标是获得 AI capex 的确定性复利。可覆盖：NVDA、TSM、AVGO/MRVL、MU/Samsung/SK Hynix，以及 A 股 PCB/光模块/液冷龙头。核心仓不追小票赔率，强调财务质量和产业位置。

### 弹性仓（25%-35%）

目标是押注被低估的上游瓶颈。候选包括 SIVE、AAOI、AXTI、IQE、部分电力变压器和 800V DC 链条。进入前必须回答：是否存在真实第二来源？资格认证是否进入量产前夜？是否有融资稀释上限？

### 验证仓（10%-15%）

目标是跟踪早期技术路线，如 CPO/NPO、硅光、液冷新架构、机器人传感/丝杠、边缘推理硬件。验证仓只在证据增强时加仓，不能因为叙事性感人就升为核心仓。

## 九、2026下半年跟踪清单

1. Mag7 capex 指引是否上修或维持高位，尤其 MSFT、META、GOOGL、AMZN。
2. NVIDIA 数据中心收入、Blackwell/Rubin 供应、NVLink/800V DC 生态信号。
3. TSMC CoWoS/SoIC 产能、先进封装交期、月度营收。
4. HBM4/HBM4E 和企业 SSD 价格、长协、预付款和毛利率。
5. 800G/1.6T 光模块订单，CPO/NPO 量产时间表。
6. InP 衬底、激光器、epi 产能是否成为实际交付瓶颈。
7. 数据中心电力接入、变压器交期、液冷渗透率。
8. A 股映射公司的海外客户、AI收入占比和毛利率变化。
9. 小市值瓶颈股的 ATM、可转债、二次发行和管理层减持。
10. 地缘政策：先进GPU、HBM、EUV、关键材料出口限制。

## 十、风险框架

最大的风险不是 AI 需求消失，而是“预期跑得比交付更快”。小市值瓶颈股尤其容易出现：客户路径是推断的、订单还没披露、收入还没兑现、融资却先来。对这类标的必须坚持证据分级：公开合同 > 客户披露 > 产能扩张 > 管理层表述 > OSINT 推断 > 社交媒体情绪。

另一个风险是技术路线切换。CPO、LPO、NPO、硅光、铜互联、液冷、800V DC 都可能改变价值分配。报告中的标的池应每月复盘一次，不能把一条技术路线永久当成唯一答案。

## 十一、结论

AI 产业链 3.0 的投资框架是：用 NVIDIA、TSMC、hyperscaler capex 确认需求，用 HBM、先进封装、光互联、电力和散热寻找约束，用上游材料和小市值供应商寻找赔率，用订单、毛利率、融资质量和客户质量过滤噪音。

最值得继续深挖的方向是：CPO/光互联上游激光器与 InP，HBM/企业 SSD，先进封装与测试，数据中心电力和液冷，以及 A 股高端 PCB/CCL 龙头。原 2.0 报告的方向没有错，但 3.0 的重点要从“覆盖全链条”转向“只押真实瓶颈”。

## 来源与说明

- Serenity / @aleabitoreddit skill：methodology、theses、articles、track-record（缓存版本，未能刷新）。
- NVIDIA FY2027 Q1 results：https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-First-Quarter-Fiscal-2027/default.aspx
- Microsoft FY2026 Q3 results：https://www.microsoft.com/en-us/Investor/earnings/FY-2026-Q3/press-release-webcast
- Meta Q1 2026 results：https://investor.fb.com/investor-news/press-release-details/2026/Meta-Reports-First-Quarter-2026-Results/default.aspx
- Alphabet Q1 2026 results：https://abc.xyz/investor/
- Amazon Q1 2026 results：https://ir.aboutamazon.com/news-release/news-release-details/2026/Amazon.com-Announces-First-Quarter-Results/
- Marvell FY2026 Q1 results：https://investor.marvell.com/2026-05-29-Marvell-Technology,-Inc-Reports-First-Quarter-of-Fiscal-Year-2026-Financial-Results
- TSMC investor relations：https://investor.tsmc.com/english/quarterly-results

免责声明：本报告仅用于产业研究和投资框架讨论，不构成任何证券买卖建议。 Serenity 相关收益和观点来自公开语料蒸馏，存在时效性、选择性披露和验证不足风险。
"""


def build_docx(md_text):
    doc = Document()
    style_document(doc)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = title.add_run("AI产业链投资全景报告 3.0")
    r.font.size = Pt(24)
    r.bold = True
    r.font.color.rgb = RGBColor.from_string("0B2545")
    set_east_asia_font(r)
    subtitle = doc.add_paragraph()
    subtitle.add_run("Serenity供应链瓶颈复盘版 | 2026-06-02").italic = True
    add_body(doc, "基于《AI产业链投资全景报告_2.0》复盘，并引入 Serenity / @aleabitoreddit 的上游瓶颈、BOM 多跳映射、客户质量、融资质量和稀释风险框架。")

    add_heading(doc, "一、执行摘要", 1)
    add_body(doc, "2.0 报告的主线是正确的：AI 投资不应只看应用层，而要沿着算力系统向上游追踪，寻找电力、散热、先进封装、HBM、光模块、PCB/CCL 等瓶颈。3.0 的修正是把“产业链罗列”升级为“瓶颈排序”：不是每个环节都值得同等权重，真正的超额收益来自被下游巨额 capex 强制购买、短期难以替代、仍未被充分定价的上游单点。")
    add_body(doc, "新的核心判断是：2026 年 AI 产业链的主战场从“GPU 是否短缺”转向“集群能否被供电、互联、封装、存储、散热和交付”。NVIDIA 与 hyperscaler capex 仍是需求源头，但更高赔率通常不在最显眼的 GPU，而在光互联、InP/激光、HBM/NAND、先进封装、变压器/电力设备、液冷与高端 PCB/CCL。")
    add_bullets(doc, [
        "核心仓：NVDA、TSM、AVGO/MRVL、MU/韩国存储链，以及 A 股 PCB/光模块/液冷龙头。",
        "弹性仓：SIVE、AAOI、AXTI、IQE、电力变压器、800V DC、部分液冷核心件。",
        "验证仓：CPO/NPO、硅光、机器人感知/丝杠、边缘推理硬件等早期路线。"
    ])

    add_heading(doc, "二、对 2.0 报告的复盘", 1)
    add_table(doc, ["项目", "2.0 做对的地方", "3.0 修正"], [
        ["产业层级", "覆盖电力、散热、封装、HBM、光模块、PCB/CCL。", "从覆盖全链条改为只押真实瓶颈，强调单点失效和替代难度。"],
        ["海外/A股映射", "把海外主链和 A 股标的放在同一张地图。", "加入客户认证、毛利率、订单、稀释和融资质量过滤器。"],
        ["瓶颈迁移", "意识到 GPU 之后会迁移到系统级短缺。", "进一步拆到 InP、激光器、epi、变压器、800V DC 等更上游位置。"],
        ["风险框架", "列出估值、路线、地缘风险。", "新增证据分级：合同 > 客户披露 > 产能 > 管理层表述 > OSINT 推断。"],
    ], [1500, 3900, 3960])

    add_heading(doc, "三、Serenity 方法框架", 1)
    add_body(doc, "Serenity 的核心方法不是买最大、最热、最容易理解的公司，而是沿着 BOM 多跳追踪：从 hyperscaler capex 到 GPU/ASIC，再到 HBM、先进封装、光互联、电力、散热，最后继续向上游追踪到衬底、激光器、晶圆、材料、变压器、液冷核心件和高频材料。")
    add_bullets(doc, [
        "瓶颈问题：如果这个环节停供，下游是否会停摆？有没有第二来源？涨价是否能被下游吸收？",
        "客户质量：Mag7 或 AAA 级客户是需求验证，但单一客户集中也会带来反噬。",
        "财务质量：优先看 GAAP 毛利、现金流和真实资本开支，而不是过度修饰的 non-GAAP。",
        "资格认证：预量产企业不能只看 TTM 收入，要看客户验证、产能、量产窗口和 pipeline。",
        "融资质量：大额 ATM、债务利息和管理层 SBC 会吞噬股东回报。"
    ])

    add_heading(doc, "四、AI产业链七层地图", 1)
    add_table(doc, ["层级", "硬瓶颈", "代表方向", "投资判断"], [
        ["需求源", "AI 云 capex", "MSFT、GOOGL、META、AMZN", "需求底座；观察 capex 指引和现金流压力。"],
        ["计算", "GPU、ASIC", "NVDA、AVGO、MRVL、AMD", "确定性强，但显性龙头估值反映充分。"],
        ["制造封装", "先进制程、CoWoS/SoIC", "TSM、ASML、AMAT、LRCX", "核心仓；地缘和产能节奏是主要变量。"],
        ["存储", "HBM、DDR5、企业 SSD", "MU、Samsung、SK Hynix、SNDK", "从周期品转为 AI 数据墙瓶颈。"],
        ["互联", "800G/1.6T、CPO、InP、激光器", "LITE、COHR、AAOI、SIVE、AXTI、IQE", "Serenity 最重视的上游赔率区。"],
        ["物理基建", "电力、变压器、液冷、800V DC", "VST、CEG、ETN、VRT、HPS.A、FLNC", "AI capex 第二曲线，订单/backlog 是关键。"],
        ["交付材料", "高端 PCB/CCL、ODM、连接器", "SMCI、DELL、Quanta、沪电、胜宏、生益", "A 股映射重点，需防估值透支。"],
    ], [1200, 2500, 2800, 2860])

    add_heading(doc, "五、海外标的池：按 Serenity 风格分层", 1)
    add_heading(doc, "1. 核心仓：确定性强，但赔率不一定最高", 2)
    add_body(doc, "NVIDIA 是 AI 计算的中心，FY2027 Q1 数据中心收入仍是验证 AI 需求强度的关键。但 Serenity 的取向是“持有中心，寻找上游瓶颈”，因为 NVIDIA 已被全市场充分研究。TSMC 是先进制程和封装的主干，是 AI 产业链最难绕开的复利资产。Broadcom 和 Marvell 则代表 ASIC 与高速互联方向，核心观察点是 hyperscaler 定制芯片和 CPO/NPO 进度。")

    add_heading(doc, "2. 高赔率瓶颈仓：光互联、InP、激光器", 2)
    add_body(doc, "Serenity 最典型的链条是：hyperscaler capex → TPU/ASIC → 光模块/OCS/CPO → 激光器 → InP epiwafer → InP 衬底 → 铟/镓/锗等材料。这个链条的关键不在“光模块很热”，而在光模块上游是否出现少数供应商控制的短缺。")
    add_table(doc, ["方向", "代表", "为什么重要", "主要风险"], [
        ["成熟光子平台", "LITE、COHR", "更高确定性，可能已被大客户锁定产能。", "赔率低于早期小票，价格已反映相当预期。"],
        ["美国光模块/激光", "AAOI", "本土垂直整合，受益 1.6T 与美国供应链。", "ATM/稀释、产能爬坡、客户集中。"],
        ["merchant laser", "SIVE", "CPO/ELS/1.6T 的潜在上游激光瓶颈。", "许多客户路径仍是推断，收入兑现滞后。"],
        ["InP 衬底/epi", "AXTI、IQE", "比光模块更上游，若短缺可放大定价权。", "政策、价格、波动和小市值流动性风险极高。"],
    ], [1700, 1900, 3400, 2360])

    add_heading(doc, "3. 存储仓：从周期品到 AI 数据墙", 2)
    add_body(doc, "AI 训练和推理提高了 HBM、DDR5、企业级 SSD、NAND 的战略地位。Serenity 对 MU、SNDK、Samsung、SK Hynix 的判断是：市场仍低估 AI 对存储需求的结构性改变。这里的关键不是“内存涨价”本身，而是价格上涨是否被长协、预付款、供需紧张和高毛利验证。")

    add_heading(doc, "4. Neocloud 与电力仓", 2)
    add_body(doc, "Nebius/NBIS 在 Serenity 框架里胜出的原因不是“它也是 AI 云”，而是客户和融资结构更优：MSFT/META 等客户、NVDA 投资、较高 GAAP 毛利、避免劣质 ATM。电力链条则是持续瓶颈：数据中心耗电、变压器交期、PJM 电价、核电/燃气电站、储能和 800V DC 架构都会影响 AI 基建交付速度。")

    add_heading(doc, "六、A股映射：从相关性到硬瓶颈过滤", 1)
    add_table(doc, ["方向", "A股/港股观察", "Serenity式过滤问题"], [
        ["高速PCB", "沪电股份、胜宏科技、深南电路", "AI服务器/交换机订单是否直接放量？高层数、高频高速板占比是否提高？"],
        ["CCL/高频材料", "生益科技、华正新材、南亚新材", "是否进入海外 AI 服务器或高速交换机供应链？毛利率是否改善？"],
        ["液冷", "英维克、申菱环境、高澜股份", "是系统集成还是核心部件？是否绑定头部数据中心客户？"],
        ["电源/电力设备", "科华数据、盛弘股份、金盘科技、特变电工等", "是否受益于数据中心电力扩容，而不只是泛电网主题？"],
        ["光模块", "中际旭创、新易盛、天孚通信、源杰科技", "800G/1.6T 占比、CPO 路线、海外客户、硅光/激光器自给能力。"],
        ["服务器/ODM", "工业富联、浪潮信息", "AI服务器收入占比、毛利率、库存和客户集中度。"],
        ["机器人/物理AI", "贝斯特、柯力传感、绿的谐波等", "暂归物理 AI 验证仓，不能替代 AI 数据中心主链。"],
    ], [1600, 3000, 4760])
    add_body(doc, "结论：A 股里最接近 Serenity 瓶颈逻辑的是光模块、PCB/CCL、液冷、电源设备里的少数龙头。机器人链条值得长期研究，但它和数据中心 AI 主链不是同一条现金流验证路径。")

    add_heading(doc, "七、近期走势复盘", 1)
    add_body(doc, "截至 2026-06-02 查询口径，A 股映射标的呈现非常典型的 Serenity 式分化：市场奖励的是已经被订单、产能和海外客户验证的光模块、高速 PCB、AI 服务器；对液冷、泛电力和早期物理 AI 则更挑剔。")
    add_table(doc, ["板块", "近期强势标的", "近60日/年内表现", "复盘结论"], [
        ["光模块/光通信", "中际旭创、新易盛、天孚通信、华工科技、中天科技", "中际旭创约+121.5%/+95.7%；新易盛约+102.2%/+73.4%；天孚通信约+36.2%/+125.1%；中天科技约+48.8%/+136.7%。", "市场仍在给 800G/1.6T、海外云厂 capex 和光互联瓶颈高溢价，是当前最强主线。"],
        ["高速PCB/CCL", "沪电股份、深南电路、胜宏科技", "沪电约+73.5%/+80.5%；深南约+50.2%/+73.5%；胜宏约+22.6%/+22.2%。", "高端 PCB/CCL 已从“相关题材”变成 AI 服务器和交换机订单验证方向。"],
        ["AI服务器/ODM", "工业富联、浪潮信息", "工业富联约+48.8%/+29.6%；浪潮信息约+11.5%/-2.3%。", "工业富联更受益于全球 AI 服务器链条；浪潮信息受内需和估值约束，弹性弱一些。"],
        ["液冷/数据中心", "英维克、高澜股份、润泽科技", "英维克约-14.2%/-17.8%；高澜约-1.2%/+20.3%；润泽约-15.2%/+52.0%。", "液冷逻辑仍在，但走势说明资金更重视订单确定性和估值消化，不能只按渗透率故事买。"],
        ["电源/电力设备", "科华数据、盛弘股份、阳光电源、特变电工、双杰电气", "科华约+5.5%/+7.7%；盛弘约+13.4%/+33.4%；阳光约+16.7%/+1.4%；特变约-15.4%/+17.6%。", "泛电力链分化明显，只有能证明数据中心电力扩容受益的公司才有更高权重。"],
    ], [1400, 2300, 3000, 2660])
    add_body(doc, "海外链条的近期风格也类似：市场更愿意给 CPO/光互联、HBM/存储、ASIC、AI 电力基础设施估值扩张；对高债务 neocloud、尚未收入兑现的小市值瓶颈股，则波动更大。Serenity 框架下，强势不是追涨理由，而是要求继续检查三件事：订单是否兑现、毛利率是否扩张、融资是否伤害股东。")
    add_table(doc, ["海外方向", "代表标的", "当前行情信号", "解读"], [
        ["AI计算/ASIC", "NVDA、TSM、AVGO、MRVL、AMD", "NVDA、TSM、AVGO、MRVL 当日均上涨，其中 MRVL 单日约+7.0%；AMD 小幅回落。", "龙头仍是需求锚，MRVL/AVGO 的强势说明市场继续定价 ASIC 与高速互联。"],
        ["存储", "MU、SNDK", "MU 当日约+6.6%，SNDK 当日约+3.8%。", "AI 数据墙逻辑仍在发酵，存储从周期反弹变成结构性重估。"],
        ["光互联/CPO", "LITE、COHR、AAOI、AXTI", "AAOI 当日约+17.2%，AXTI 约+6.2%，LITE 约+5.9%，COHR 小幅上涨。", "光互联高 beta 仍是最活跃方向，但涨幅越大越要看订单、产能和稀释。"],
        ["Neocloud", "NBIS", "NBIS 当日约+14.5%。", "市场奖励客户质量和融资质量更好的 AI 云，但估值与执行压力同步上升。"],
        ["电力/机房", "VST、CEG、ETN、VRT、FLNC", "FLNC 当日约+43.8%，VRT 约+2.4%，VST/CEG 回撤。", "AI 电力链不是单边上涨，储能/电力架构催化强，公用事业与核电会受利率和资金轮动影响。"],
        ["AI服务器", "SMCI、DELL", "DELL 当日约+10.7%，SMCI 约+1.7%。", "服务器交付链继续受 AI 订单驱动，但毛利率和库存仍需跟踪。"],
    ], [1500, 2200, 3100, 2560])

    add_heading(doc, "八、组合框架", 1)
    add_table(doc, ["仓位层", "建议权重", "目标", "代表方向"], [
        ["核心仓", "50%-60%", "获得 AI capex 的确定性复利。", "NVDA、TSM、AVGO/MRVL、MU/韩国存储、A股光模块/PCB/液冷龙头。"],
        ["弹性仓", "25%-35%", "押注被低估的上游瓶颈。", "SIVE、AAOI、AXTI、IQE、电力变压器、800V DC。"],
        ["验证仓", "10%-15%", "跟踪早期技术路线，证据增强再升仓。", "CPO/NPO、硅光、机器人传感/丝杠、边缘推理硬件。"],
    ], [1300, 1200, 3100, 3760])

    add_heading(doc, "九、2026下半年跟踪清单", 1)
    add_bullets(doc, [
        "Mag7 capex 指引是否上修或维持高位，尤其 MSFT、META、GOOGL、AMZN。",
        "NVIDIA 数据中心收入、Blackwell/Rubin 供应、NVLink/800V DC 生态信号。",
        "TSMC CoWoS/SoIC 产能、先进封装交期、月度营收。",
        "HBM4/HBM4E 和企业 SSD 价格、长协、预付款和毛利率。",
        "800G/1.6T 光模块订单，CPO/NPO 量产时间表。",
        "InP 衬底、激光器、epi 产能是否成为实际交付瓶颈。",
        "数据中心电力接入、变压器交期、液冷渗透率。",
        "小市值瓶颈股的 ATM、可转债、二次发行和管理层减持。"
    ])

    add_heading(doc, "十、风险框架", 1)
    add_body(doc, "最大的风险不是 AI 需求消失，而是“预期跑得比交付更快”。小市值瓶颈股尤其容易出现：客户路径是推断的、订单还没披露、收入还没兑现、融资却先来。对这类标的必须坚持证据分级：公开合同 > 客户披露 > 产能扩张 > 管理层表述 > OSINT 推断 > 社交媒体情绪。")
    add_body(doc, "另一个风险是技术路线切换。CPO、LPO、NPO、硅光、铜互联、液冷、800V DC 都可能改变价值分配。报告中的标的池应每月复盘一次，不能把一条技术路线永久当成唯一答案。")

    add_heading(doc, "十一、结论", 1)
    add_body(doc, "AI 产业链 3.0 的投资框架是：用 NVIDIA、TSMC、hyperscaler capex 确认需求，用 HBM、先进封装、光互联、电力和散热寻找约束，用上游材料和小市值供应商寻找赔率，用订单、毛利率、融资质量和客户质量过滤噪音。")
    add_body(doc, "最值得继续深挖的方向是：CPO/光互联上游激光器与 InP，HBM/企业 SSD，先进封装与测试，数据中心电力和液冷，以及 A 股高端 PCB/CCL 龙头。原 2.0 报告的方向没有错，但 3.0 的重点要从“覆盖全链条”转向“只押真实瓶颈”。")

    add_heading(doc, "来源与说明", 1)
    sources = [
        "Serenity / @aleabitoreddit skill：methodology、theses、articles、track-record（缓存版本；本地 skills update 命令不可用，未能刷新）。",
        "NVIDIA FY2027 Q1 results：https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-First-Quarter-Fiscal-2027/default.aspx",
        "Microsoft FY2026 Q3 results：https://www.microsoft.com/en-us/Investor/earnings/FY-2026-Q3/press-release-webcast",
        "Meta Q1 2026 results：https://investor.fb.com/investor-news/press-release-details/2026/Meta-Reports-First-Quarter-2026-Results/default.aspx",
        "Alphabet investor relations：https://abc.xyz/investor/",
        "Amazon Q1 2026 results：https://ir.aboutamazon.com/news-release/news-release-details/2026/Amazon.com-Announces-First-Quarter-Results/",
        "Marvell FY2026 Q1 results：https://investor.marvell.com/2026-05-29-Marvell-Technology,-Inc-Reports-First-Quarter-of-Fiscal-Year-2026-Financial-Results",
        "TSMC investor relations：https://investor.tsmc.com/english/quarterly-results",
    ]
    add_bullets(doc, sources)
    add_body(doc, "免责声明：本报告仅用于产业研究和投资框架讨论，不构成任何证券买卖建议。Serenity 相关收益和观点来自公开语料蒸馏，存在时效性、选择性披露和验证不足风险。")

    doc.save(DOCX)


def main():
    md = build_markdown()
    MD.write_text(md, encoding="utf-8")
    build_docx(md)
    print(DOCX)
    print(MD)


if __name__ == "__main__":
    main()
