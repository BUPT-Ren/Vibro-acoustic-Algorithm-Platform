# -*- coding: utf-8 -*-
"""生成“算法流程图 + 代码实现说明”PDF 和 Markdown 报告。

运行环境建议使用 Codex 自带 Python，因为其中包含 reportlab：

    python -m scripts.visualization.generate_algorithm_manual

输入：
    results/算法流程图/流程图元数据.json
    results/算法流程图/**/*.png
    docs/design/interface-and-analysis-report.md
    vibroacoustic/*.py

输出：
    results/算法流程图/算法流程与实现说明合集.pdf
    results/算法流程图/算法流程与实现说明.md
"""
import ast
import csv
import json
import re
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Frame,
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.doctemplate import BaseDocTemplate
from reportlab.platypus.tableofcontents import TableOfContents


ROOT = Path(__file__).resolve().parents[2]
FLOW_ROOT = ROOT / "results" / "算法流程图"
META_PATH = FLOW_ROOT / "流程图元数据.json"
REPORT_MD = ROOT / "docs" / "design" / "interface-and-analysis-report.md"
PDF_PATH = FLOW_ROOT / "算法流程与实现说明合集.pdf"
MD_PATH = FLOW_ROOT / "算法流程与实现说明.md"

NAVY = colors.HexColor("#27364B")
BLUE = colors.HexColor("#5271C4")
BLUE_LIGHT = colors.HexColor("#EEF4FF")
GREEN = colors.HexColor("#2F8F5B")
GREEN_LIGHT = colors.HexColor("#E7F7EE")
AMBER = colors.HexColor("#C58A1B")
AMBER_LIGHT = colors.HexColor("#FFF5DC")
RED = colors.HexColor("#C94A4A")
RED_LIGHT = colors.HexColor("#FFF0F0")
GRAY = colors.HexColor("#596273")
GRAY_LIGHT = colors.HexColor("#F3F5F8")
LINE = colors.HexColor("#D9DEE7")

GROUP_TITLES = {
    "00_总览": "系统总览",
    "01_基础谱分析": "基础谱分析",
    "02_基础数字信号处理": "基础数字信号处理",
    "03_去噪与预处理": "去噪与预处理",
    "04_谱增强与解调": "谱增强与解调",
    "05_分解与时频": "分解与时频分析",
    "06_阶比与插值": "阶比分析与插值",
    "07_峰值与流水线": "峰值检测与真实数据流水线",
}

GROUP_INTROS = {
    "00_总览": (
        "这一部分从真实 CSV 文件出发，展示读取、预处理、谱分析、"
        "包络解调、倒谱和共振带扫描如何组织成完整分析链路。"
    ),
    "01_基础谱分析": (
        "这一组算法建立频域分析的基础。DFT、递归 FFT 和迭代 FFT "
        "采用从零实现，窗函数和单边功率谱为后续 Welch、包络谱和选带提供基础。"
    ),
    "02_基础数字信号处理": (
        "这一组覆盖分帧时频分析、相关分析、功率谱估计以及 IIR/FIR 滤波，"
        "是真实振动信号中最常用的通用处理组件。"
    ),
    "03_去噪与预处理": (
        "这一组用于抑制直流漂移、脉冲离群点、宽频噪声和低秩噪声。"
        "预处理的目标不是“把图变平滑”，而是尽量保留故障冲击和调制信息。"
    ),
    "04_谱增强与解调": (
        "这一组把原始频谱中不明显的周期调制和冲击重复特征转移到包络谱、"
        "倒谱或高峭度共振带中，是泄漏与冲击类故障分析的核心部分。"
    ),
    "05_分解与时频分析": (
        "这一组适用于非平稳、多分量信号。各算法采用不同的分解假设，"
        "适合观察随时间变化的频率结构，也可用于提取高峭度分量。"
    ),
    "06_阶比分析与插值": (
        "这一组面向变转速旋转机械。角域重采样把等时间采样转换为等角度采样，"
        "使与转速成比例的故障成分固定在稳定阶次上。"
    ),
    "07_峰值检测与真实数据流水线": (
        "这一组连接算法与工程使用：峰值检测提取主要谱峰，CSV 接口完成读取、"
        "抽取、统计、绘图和结果落盘。"
    ),
}

USAGE_NOTES = {
    "dft": "复杂度为 O(n²)，适合教学和小样本对照；数百点以上优先使用 FFT。",
    "fft_recursive": "输入长度必须为 2 的幂；递归深度随 log2(n) 增长，超长信号优先使用迭代版。",
    "fft_iterative": "输入长度必须为 2 的幂；采用原地位反转与蝶形更新，适合作为库内 FFT 内核。",
    "rfft": "利用实信号共轭对称只保留正频率。当前代码在非 2 的幂长度上仍会由递归版抛出 ValueError。",
    "hann": "通用谱分析窗；主瓣较宽、旁瓣较低。周期窗用于 FFT 分帧，对称窗用于滤波器设计。",
    "hamming": "第一旁瓣低，适合需要平衡主瓣宽度和泄漏的场景。sym 参数会改变端点定义。",
    "blackman": "旁瓣最低、动态范围较大，但主瓣更宽；适合强弱分量并存且频率间隔足够的频谱。",
    "power_spectrum": "只接受 2 的幂长度；频率分辨率约为 fs/n，单边谱已对非 DC/Nyquist 项翻倍。",
    "stft": "帧长决定频率分辨率，帧移决定时间分辨率；二者需要根据故障特征的时间尺度折中。",
    "autocorr": "这里采用无偏归一化，与 numpy.correlate 的直接定义在幅度尺度上可能不同，周期位置可直接比较。",
    "cross_corr": "输出采用 fftshift 将零延时放在中心；读取时需先换算相对于中心的 lag。",
    "welch_psd": "通过分段平均降低方差。段长越大频率分辨率越高，但可平均段数减少、谱更抖。",
    "lfilter": "适合逐样本 IIR 递推；系数 a[0] 非 1 时会先自动归一化。",
    "fir_filter": "采用直接卷积和 same 对齐；长滤波器或长数据下计算量较大。",
    "detrend_demean": "先减均值再拟合线性趋势，适合谱分析前消除直流和缓慢漂移。",
    "hampel_filter": "只在具有完整左右邻域的内部点执行判断，边界点保持原值。",
    "bandpass": "使用 filtfilt 实现零相位；输入范围会被夹到 (0, fs/2) 内，非法范围应在上层提前检查。",
    "denoise_svd": "重构信号长度可能因抽稀而短于原始信号，长数据调用时需要记录抽稀步长。",
    "wavelet_denoise": "软阈值更平滑、硬阈值更保幅；层数过大会同时削弱短时冲击。",
    "ssa": "适合分离趋势与周期成分；窗长和保留成分数会显著改变结果，应结合奇异值谱选择。",
    "hilbert_envelope": "包络对直流和低频趋势敏感，通常应先去均值或带通。",
    "envelope_spectrum": "只有 low 和 high 同时给定时才先带通；包络谱横轴是调制频率，不是载波频率。",
    "real_cepstrum": "直接对原始信号做倒谱时，quefrency=0 附近通常存在强直流伪峰，实际分析常需跳过。",
    "select_band_by_envelope_kurtosis": "这是轻量 Protrugram 扫描；结果依赖候选中心数、带宽和扫描范围。",
    "fast_kurtogram": "当前为简化八度/对数带版本，不是 Antoni 精确 Fast Kurtogram；适合快速选带，不等同原论文实现。",
    "emd_decompose": "EMD/EEMD/CEEMDAN 对噪声和端点处理敏感；EEMD/CEEMDAN 计算量明显更高。",
    "vmd_component": "K、alpha 和 tau 会同时影响带宽与模态分离；当前接口只返回峭度最大的模态。",
    "cwt_scalogram": "尺度范围决定可观察频段；最大尺度越大，低频分辨率越高但计算量也越大。",
    "ewt": "频带边界来自谱峰，若噪声峰过多可先用 N 限制峰值数；gamma 上限为 0.45。",
    "sst": "当前为教学简化版，使用 CWT 相位梯度做能量重分配；生产应用建议对比 ssqueezepy。",
    "angular_resample": "rpm 为标量时按恒转速处理，数组时必须与 x 等长；转速精度直接决定阶次谱是否清晰。",
    "order_spectrum": "先进行角域重采样再 FFT；横轴为阶次，1x 对应每转一次事件。",
    "linear_interp": "边界外保持端点值；xp 建议严格递增，以免区间定位出现退化。",
    "natural_cubic_spline": "xp 必须严格递增；点数少于 3 时自动退化为线性插值。",
    "find_peaks": "平台峰取中心；distance 过滤按峰高贪心，因此可能舍弃部分较矮但物理有效的峰。",
    "read_meta": "依赖采集文件固定前 3 行格式；格式变化时应在读取层集中适配。",
    "load_signal": "固定读取第 2 列并转为 float32；多通道文件需改成按列名或列号选择。",
    "decimate": "按四舍五入后的整数倍抽取；新采样率为 fs/q，不保证精确等于 target_fs。",
    "report_peaks": "候选峰基于 prominence 和频率距离筛选，输出的是主要谱峰而不是完整峰值列表。",
    "band_power_summary": "四个频带范围固定，用于当前放散7分析；更换设备或频段时应参数化。",
    "analyze": "输出图包含 Welch PSD、包络谱、包络倒谱和 Kurtogram 信息；结果适合单文件快速评估，批量统计仍需外部循环。",
}


def register_fonts():
    regular = Path(r"C:\Windows\Fonts\Deng.ttf")
    bold = Path(r"C:\Windows\Fonts\Dengb.ttf")
    if not regular.exists() or not bold.exists():
        raise RuntimeError("找不到 Deng.ttf / Dengb.ttf，请确认 Windows 中文字体已安装")
    pdfmetrics.registerFont(TTFont("Deng", str(regular)))
    pdfmetrics.registerFont(TTFont("Deng-Bold", str(bold)))
    pdfmetrics.registerFontFamily(
        "Deng", normal="Deng", bold="Deng-Bold",
        italic="Deng", boldItalic="Deng-Bold",
    )


def load_metadata():
    with META_PATH.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def parse_report_sections():
    """从既有接口报告中提取输入、输出和分析文字。"""
    text = REPORT_MD.read_text(encoding="utf-8")
    pattern = re.compile(
        r"^#### (?P<heading>[^\n]+)\n\n"
        r"- 输入：(?P<input>.*?)\n"
        r"- 输出：(?P<output>.*?)\n"
        r"- 分析：(?P<analysis>.*?)"
        r"(?=\n\n#{2,} |\Z)",
        re.M | re.S,
    )
    sections = {}
    for match in pattern.finditer(text):
        heading = match.group("heading").strip()
        value = {
            "input": clean_markdown_text(match.group("input")),
            "output": clean_markdown_text(match.group("output")),
            "analysis": clean_markdown_text(match.group("analysis")),
        }
        if heading.startswith("hann("):
            sections["hann"] = value
            sections["hamming"] = value
            sections["blackman"] = value
        else:
            name = heading.split("(")[0].strip()
            sections[name] = value
    return sections


def clean_markdown_text(text):
    text = text.strip().replace("`", "")
    text = re.sub(r"\s+", " ", text)
    return text


def parse_numpy_parameter_block(doc):
    """从 NumPy 风格 docstring 中提取参数名、类型和说明。"""
    if not doc:
        return []
    lines = doc.splitlines()
    start = None
    for i in range(len(lines) - 1):
        if lines[i].strip() == "Parameters" and set(lines[i + 1].strip()) == {"-"}:
            start = i + 2
            break
    if start is None:
        return []

    end = len(lines)
    for i in range(start, len(lines) - 1):
        if lines[i].strip() in {"Returns", "Raises", "Notes"} and set(
            lines[i + 1].strip()
        ) == {"-"}:
            end = i
            break

    params = []
    current = None
    for raw in lines[start:end]:
        if not raw.strip():
            continue
        if not raw[0].isspace() and " : " in raw:
            name, rest = raw.split(" : ", 1)
            type_name, _, desc = rest.partition("  ")
            current = {
                "name": name.strip(),
                "type": type_name.strip(),
                "description": desc.strip(),
            }
            params.append(current)
        elif current is not None:
            addition = raw.strip()
            if addition:
                current["description"] = (
                    current["description"] + " " + addition
                ).strip()
    return params


def load_docstrings():
    records = {}
    for module_name in [
        "fft", "basic_dsp", "denoise", "spectral_enhance", "decompose",
        "order_analysis", "interp", "peak_detect", "pipeline",
    ]:
        path = ROOT / "vibroacoustic" / (module_name + ".py")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for item in tree.body:
            if not isinstance(item, ast.FunctionDef):
                continue
            key = (module_name, item.name)
            records[key] = {
                "doc": ast.get_docstring(item) or "",
                "source": "vibroacoustic/%s.py::%s" % (module_name, item.name),
            }
    return records


def function_record(meta, docstrings):
    name = meta["name"]
    if name == "放散7 完整分析流水线":
        name = "analyze"
    module = meta["module"].split(" / ")[0].strip()
    record = docstrings.get((module, name))
    if record is None:
        record = docstrings.get(("pipeline", name), {})
    return name, record


def safe_text(text):
    return escape(str(text)).replace("\n", "<br/>")


def build_styles():
    styles = getSampleStyleSheet()
    for style in styles.byName.values():
        style.fontName = "Deng"
    return {
        "cover_title": ParagraphStyle(
            "CoverTitle", parent=styles["Title"], fontName="Deng-Bold",
            fontSize=28, leading=38, alignment=TA_LEFT, textColor=NAVY,
            spaceAfter=8 * mm,
        ),
        "cover_subtitle": ParagraphStyle(
            "CoverSubtitle", parent=styles["Normal"], fontName="Deng",
            fontSize=14, leading=23, alignment=TA_LEFT, textColor=BLUE,
            spaceAfter=5 * mm,
        ),
        "cover_body": ParagraphStyle(
            "CoverBody", parent=styles["Normal"], fontName="Deng",
            fontSize=10.5, leading=18, alignment=TA_LEFT, textColor=GRAY,
        ),
        "h1": ParagraphStyle(
            "GroupTitle", parent=styles["Heading1"], fontName="Deng-Bold",
            fontSize=21, leading=29, alignment=TA_LEFT, textColor=NAVY,
            spaceBefore=0, spaceAfter=5 * mm,
        ),
        "h2": ParagraphStyle(
            "AlgorithmTitle", parent=styles["Heading2"], fontName="Deng-Bold",
            fontSize=15.5, leading=21, alignment=TA_LEFT, textColor=NAVY,
            spaceBefore=0, spaceAfter=2 * mm,
        ),
        "h3": ParagraphStyle(
            "SubHeading", parent=styles["Heading3"], fontName="Deng-Bold",
            fontSize=10.8, leading=14.5, alignment=TA_LEFT, textColor=BLUE,
            spaceBefore=3 * mm, spaceAfter=1.2 * mm,
        ),
        "body": ParagraphStyle(
            "BodyCN", parent=styles["BodyText"], fontName="Deng",
            fontSize=9.1, leading=15, alignment=TA_JUSTIFY, textColor=NAVY,
            wordWrap="CJK", spaceAfter=1.3 * mm,
        ),
        "body_small": ParagraphStyle(
            "BodySmallCN", parent=styles["BodyText"], fontName="Deng",
            fontSize=8.2, leading=12.5, alignment=TA_LEFT, textColor=GRAY,
            wordWrap="CJK",
        ),
        "bullet": ParagraphStyle(
            "BulletCN", parent=styles["BodyText"], fontName="Deng",
            fontSize=8.8, leading=14, alignment=TA_LEFT, textColor=NAVY,
            wordWrap="CJK", leftIndent=5 * mm, firstLineIndent=-4 * mm,
            spaceAfter=0.7 * mm,
        ),
        "code": ParagraphStyle(
            "CodeCN", parent=styles["Code"], fontName="Deng",
            fontSize=8.2, leading=13, alignment=TA_LEFT, textColor=NAVY,
            backColor=GRAY_LIGHT, borderColor=LINE, borderWidth=0.5,
            borderPadding=5, wordWrap="CJK",
        ),
        "table_header": ParagraphStyle(
            "TableHeaderCN", parent=styles["Normal"], fontName="Deng-Bold",
            fontSize=8.0, leading=11.5, alignment=TA_LEFT, textColor=colors.white,
            wordWrap="CJK",
        ),
        "table_cell": ParagraphStyle(
            "TableCellCN", parent=styles["Normal"], fontName="Deng",
            fontSize=7.8, leading=11.5, alignment=TA_LEFT, textColor=NAVY,
            wordWrap="CJK",
        ),
        "toc_h1": ParagraphStyle(
            "TOCH1", parent=styles["Normal"], fontName="Deng-Bold",
            fontSize=11, leading=20, textColor=NAVY, leftIndent=0,
        ),
        "toc_h2": ParagraphStyle(
            "TOCH2", parent=styles["Normal"], fontName="Deng",
            fontSize=9.2, leading=17, textColor=GRAY, leftIndent=6 * mm,
        ),
        "caption": ParagraphStyle(
            "CaptionCN", parent=styles["Normal"], fontName="Deng",
            fontSize=8.5, leading=13, alignment=TA_CENTER, textColor=GRAY,
        ),
    }


class ManualDocTemplate(BaseDocTemplate):
    def __init__(self, filename, styles, **kwargs):
        BaseDocTemplate.__init__(
            self,
            filename,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=20 * mm,
            bottomMargin=17 * mm,
            title="vibroacoustic 算法流程与实现说明",
            author="Codex",
            **kwargs
        )
        self.styles = styles
        self.current_group = ""
        frame = Frame(
            self.leftMargin,
            self.bottomMargin,
            self.width,
            self.height,
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
            id="body",
        )
        self.addPageTemplates(
            [PageTemplate(id="main", frames=[frame], onPage=self.draw_page)]
        )

    def draw_page(self, canvas, doc):
        if doc.page == 1:
            return
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.5)
        canvas.line(
            self.leftMargin,
            A4[1] - 14 * mm,
            A4[0] - self.rightMargin,
            A4[1] - 14 * mm,
        )
        canvas.setFont("Deng", 8)
        canvas.setFillColor(GRAY)
        canvas.drawString(self.leftMargin, A4[1] - 11 * mm, "vibroacoustic 算法流程与实现说明")
        canvas.drawRightString(
            A4[0] - self.rightMargin,
            A4[1] - 11 * mm,
            "算法实现说明",
        )
        canvas.line(
            self.leftMargin,
            12 * mm,
            A4[0] - self.rightMargin,
            12 * mm,
        )
        canvas.drawString(self.leftMargin, 8.5 * mm,
                          "内部技术文档 | %s" % date.today().isoformat())
        canvas.drawRightString(
            A4[0] - self.rightMargin,
            8.5 * mm,
            "第 %d 页" % doc.page,
        )
        canvas.restoreState()

    def afterFlowable(self, flowable):
        if not isinstance(flowable, Paragraph):
            return
        style_name = flowable.style.name
        if style_name not in {"GroupTitle", "AlgorithmTitle"}:
            return
        level = 0 if style_name == "GroupTitle" else 1
        text = flowable.getPlainText()
        key = "%s-%s" % (level, text)
        self.canv.bookmarkPage(key)
        self.canv.addOutlineEntry(text, key, level=level, closed=False)
        self.notify("TOCEntry", (level, text, self.page, key))


def paragraph(text, style):
    return Paragraph(safe_text(text), style)


def section_heading(text, styles):
    return Paragraph(safe_text(text), styles["h3"])


def info_table(rows, styles):
    data = [
        [
            Paragraph("项目", styles["table_header"]),
            Paragraph("说明", styles["table_header"]),
        ]
    ]
    for label, value in rows:
        data.append(
            [
                Paragraph(safe_text(label), styles["table_cell"]),
                Paragraph(safe_text(value), styles["table_cell"]),
            ]
        )
    table = Table(data, colWidths=[30 * mm, 144 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BLUE),
                ("GRID", (0, 0), (-1, -1), 0.45, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRAY_LIGHT]),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def parameter_table(params, styles):
    if not params:
        return paragraph("源码 docstring 未提供可解析的参数表。", styles["body_small"])
    data = [
        [
            Paragraph("参数", styles["table_header"]),
            Paragraph("类型与取值范围", styles["table_header"]),
            Paragraph("代码注释 / 含义", styles["table_header"]),
        ]
    ]
    for item in params:
        data.append(
            [
                Paragraph(safe_text(item["name"]), styles["table_cell"]),
                Paragraph(safe_text(item["type"]), styles["table_cell"]),
                Paragraph(safe_text(item["description"]), styles["table_cell"]),
            ]
        )
    table = Table(
        data,
        colWidths=[33 * mm, 42 * mm, 99 * mm],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("GRID", (0, 0), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRAY_LIGHT]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return table


def insight_box(title, text, styles, color, background):
    content = [
        Paragraph(
            safe_text(title),
            ParagraphStyle(
                "InsightTitle",
                fontName="Deng-Bold",
                fontSize=9.5,
                leading=15,
                textColor=color,
            ),
        ),
        Spacer(1, 1.5 * mm),
        paragraph(text, styles["body"]),
    ]
    table = Table([[content]], colWidths=[174 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), background),
                ("BOX", (0, 0), (-1, -1), 0.7, color),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
            ]
        )
    )
    return table


def create_cover(styles, metadata):
    story = [Spacer(1, 34 * mm)]
    story.append(
        Paragraph(
            "vibroacoustic<br/><font size='17' color='#5271C4'>算法流程与实现说明</font>",
            styles["cover_title"],
        )
    )
    story.append(
        paragraph(
            "结合源码、公开接口与真实数据验证的算法交接文档",
            styles["cover_subtitle"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.2, color=BLUE))
    story.append(Spacer(1, 9 * mm))
    story.append(
        insight_box(
            "文档范围",
            "1 张完整流水线总览、41 个算法或工程接口说明、42 张流程图。"
            "每个算法均包含用途、输入输出、关键参数、代码实现步骤、使用注意和源码位置。",
            styles,
            GREEN,
            GREEN_LIGHT,
        )
    )
    story.append(Spacer(1, 9 * mm))
    story.append(
        info_table(
            [
                ("Python 包", "vibroacoustic 0.1.0"),
                ("真实数据", "放散7：正常与泄漏工况共 8 个已标注文件"),
                ("接口验证", "42 个公开接口 × 8 个文件，336/336 次调用通过"),
                ("文档日期", date.today().isoformat()),
                ("阅读方式", "每个算法的第一页为代码实现说明，第二页为对应流程图"),
            ],
            styles,
        )
    )
    story.append(Spacer(1, 24 * mm))
    story.append(
        paragraph(
            "说明：本报告中的“实现步骤”由当前源码流程图与函数 docstring 整理，"
            "不替代源代码和完整 API 文档。出现结果差异时，以仓库中的源码和验证脚本为准。",
            styles["body_small"],
        )
    )
    story.append(PageBreak())
    return story


def create_reading_guide(styles):
    return [
        Paragraph("阅读说明", styles["h1"]),
        paragraph(
            "这份报告把“图”和“代码”放在一起：每个算法先用一页说明它解决什么问题、"
            "输入输出是什么、参数如何约束、核心实现如何执行以及需要注意什么；下一页给出"
            "与代码路径一致的流程图。这样既能用于快速评审，也方便其他工程师照着接口二次开发。",
            styles["body"],
        ),
        section_heading("每章的结构", styles),
        paragraph("1. 用途与原理：该算法在振动/声学分析链路中的作用。", styles["bullet"]),
        paragraph("2. 输入与输出：数组维度、物理单位或返回结构。", styles["bullet"]),
        paragraph("3. 关键参数：直接来自源码 docstring，包含类型和范围。", styles["bullet"]),
        paragraph("4. 代码实现：按源码执行顺序整理的关键步骤。", styles["bullet"]),
        paragraph("5. 使用注意：复杂度、归一化、边界条件或简化实现限制。", styles["bullet"]),
        section_heading("图中的视觉约定", styles),
        info_table(
            [
                ("绿色圆角框", "输入或最终输出"),
                ("蓝色圆角框", "计算、变换或数据处理步骤"),
                ("黄色菱形", "判断分支"),
                ("红色圆角框", "异常或提前退出路径"),
            ],
            styles,
        ),
        Spacer(1, 6 * mm),
        insight_box(
            "实现口径",
            "流程图与说明以当前 vibroacoustic 源码为准。fast_kurtogram、EWT、SST "
            "等明确属于教学或简化实现，不能直接等同于论文或商业软件中的完整版本。",
            styles,
            AMBER,
            AMBER_LIGHT,
        ),
        PageBreak(),
        Paragraph("目录", styles["h1"]),
    ]


def toc_flowable(styles):
    toc = TableOfContents()
    toc.levelStyles = [styles["toc_h1"], styles["toc_h2"]]
    toc.dotsMinLevel = 0
    return [toc, PageBreak()]


def group_intro_flowables(group, styles, items):
    title = GROUP_TITLES.get(group, group.split("_", 1)[-1])
    intro = GROUP_INTROS.get(group, "")
    story = [
        Paragraph(safe_text(title), styles["h1"]),
        paragraph(
            "本部分包含 %d 个条目。%s" % (len(items), intro),
            styles["body"],
        ),
        Spacer(1, 5 * mm),
        section_heading("本组接口", styles),
    ]
    table_rows = [
        [
            Paragraph("接口", styles["table_header"]),
            Paragraph("调用签名", styles["table_header"]),
        ]
    ]
    for item in items:
        table_rows.append(
            [
                Paragraph(safe_text(item["title"]), styles["table_cell"]),
                Paragraph(safe_text(item.get("signature", "")), styles["table_cell"]),
            ]
        )
    table = Table(table_rows, colWidths=[72 * mm, 102 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BLUE),
                ("GRID", (0, 0), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRAY_LIGHT]),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.extend([table, Spacer(1, 5 * mm)])
    story.append(HRFlowable(width="100%", thickness=0.6, color=LINE))
    return story


def algorithm_description(meta, report_sections, docstrings, styles):
    name, record = function_record(meta, docstrings)
    report = report_sections.get(name, {})
    params = parse_numpy_parameter_block(record.get("doc", ""))
    steps = [
        item["label"].replace("\n", " ")
        for item in meta["steps"]
        if item["kind"] in {"process", "decision", "error"}
    ]

    title = meta["title"]
    source = record.get("source", "源码位置未识别")
    purpose = report.get("analysis", "")
    if not purpose:
        purpose = "该接口把输入数据转换为下游分析所需的中间结果。"
    input_text = report.get("input", "见函数签名和参数表。")
    output_text = report.get("output", "见函数 docstring 的 Returns。")
    note = USAGE_NOTES.get(name, "使用前请核对输入维度、物理单位与依赖库版本。")

    story = [
        paragraph(title, styles["h2"]),
        paragraph("源码位置：%s" % source, styles["body_small"]),
        Spacer(1, 3 * mm),
        insight_box(
            "用途与原理",
            purpose,
            styles,
            BLUE,
            BLUE_LIGHT,
        ),
        section_heading("调用签名", styles),
        Spacer(1, 1.8 * mm),
        paragraph(meta["signature"], styles["code"]),
        Spacer(1, 2.0 * mm),
        section_heading("输入与输出", styles),
        info_table(
            [
                ("输入", input_text),
                ("输出", output_text),
            ],
            styles,
        ),
        section_heading("关键参数", styles),
        parameter_table(params, styles),
        section_heading("代码实现路径", styles),
    ]

    for idx, step in enumerate(steps, 1):
        story.append(
            paragraph("%02d  %s" % (idx, step), styles["bullet"])
        )

    story.extend(
        [
            section_heading("使用注意", styles),
            insight_box(
                "实现边界与建议",
                note,
                styles,
                AMBER,
                AMBER_LIGHT,
            ),
            PageBreak(),
        ]
    )
    return story


def diagram_page(meta, styles):
    image_path = FLOW_ROOT / meta["png"]
    with PILImage.open(str(image_path)) as image:
        px_w, px_h = image.size
    avail_w = 174 * mm
    avail_h = 225 * mm
    scale = min(avail_w / px_w, avail_h / px_h)
    width = px_w * scale
    height = px_h * scale
    flow_image = Image(str(image_path), width=width, height=height)
    flow_image.hAlign = "CENTER"
    return [
        paragraph("%s - 流程图" % meta["title"], styles["h2"]),
        paragraph(
            "实现步骤与判断分支，对应源码：%s"
            % meta["module"],
            styles["body_small"],
        ),
        Spacer(1, 3 * mm),
        flow_image,
        PageBreak(),
    ]


def build_story(metadata, report_sections, docstrings, styles):
    story = create_cover(styles, metadata)
    story.extend(create_reading_guide(styles))
    story.extend(toc_flowable(styles))

    grouped = []
    for group in GROUP_TITLES:
        items = [meta for meta in metadata if meta["group"] == group]
        if items:
            grouped.append((group, items))

    for group, items in grouped:
        story.extend(group_intro_flowables(group, styles, items))
        story.append(PageBreak())
        for meta in items:
            story.extend(
                algorithm_description(meta, report_sections, docstrings, styles)
            )
            story.extend(diagram_page(meta, styles))
    return story


def build_markdown(metadata, report_sections, docstrings):
    lines = [
        "# vibroacoustic 算法流程与实现说明",
        "",
        "> 文档日期：%s" % date.today().isoformat(),
        ">",
        "> 范围：1 张完整流水线总览、41 个算法或工程接口说明、42 张流程图。",
        "> 真实数据：放散7；42 个公开接口 × 8 个文件，336/336 次调用通过。",
        "",
        "每个条目按“用途与原理 - 输入输出 - 关键参数 - 代码实现路径 - 使用注意 - 流程图”组织。",
        "",
    ]
    current_group = None
    for meta in metadata:
        group = meta["group"]
        if group != current_group:
            current_group = group
            lines.extend(
                [
                    "## %s" % GROUP_TITLES.get(group, group),
                    "",
                    GROUP_INTROS.get(group, ""),
                    "",
                ]
            )
        name, record = function_record(meta, docstrings)
        report = report_sections.get(name, {})
        params = parse_numpy_parameter_block(record.get("doc", ""))
        steps = [
            item["label"].replace("\n", " ")
            for item in meta["steps"]
            if item["kind"] in {"process", "decision", "error"}
        ]
        lines.extend(
            [
                "### %s" % meta["title"],
                "",
                "- 源码位置：`%s`" % record.get("source", "未识别"),
                "- 调用签名：`%s`" % meta["signature"],
                "",
                "**用途与原理**",
                "",
                report.get("analysis", "该接口把输入数据转换为下游分析结果。"),
                "",
                "**输入与输出**",
                "",
                "- 输入：%s" % report.get("input", "见函数签名。"),
                "- 输出：%s" % report.get("output", "见函数 docstring。"),
                "",
                "**关键参数**",
                "",
            ]
        )
        if params:
            lines.extend(
                [
                    "| 参数 | 类型与取值范围 | 说明 |",
                    "| --- | --- | --- |",
                ]
            )
            for item in params:
                lines.append(
                    "| `%s` | %s | %s |"
                    % (
                        item["name"].replace("|", "\\|"),
                        item["type"].replace("|", "\\|"),
                        item["description"].replace("|", "\\|"),
                    )
                )
        else:
            lines.append("源码 docstring 未提供可解析的参数表。")
        lines.extend(["", "**代码实现路径**", ""])
        for idx, step in enumerate(steps, 1):
            lines.append("%d. %s" % (idx, step))
        lines.extend(
            [
                "",
                "**使用注意**",
                "",
                USAGE_NOTES.get(name, "使用前请核对输入维度、单位与依赖库版本。"),
                "",
                "**流程图**",
                "",
                "![%s](%s)" % (meta["title"], Path(meta["png"]).as_posix()),
                "",
            ]
        )
    MD_PATH.write_text("\n".join(lines), encoding="utf-8")


def main():
    register_fonts()
    metadata = load_metadata()
    report_sections = parse_report_sections()
    docstrings = load_docstrings()
    styles = build_styles()

    def build_to(path):
        story = build_story(metadata, report_sections, docstrings, styles)
        doc = ManualDocTemplate(str(path), styles)
        doc.multiBuild(story)

    try:
        build_to(PDF_PATH)
        out_pdf = PDF_PATH
    except PermissionError:
        out_pdf = PDF_PATH.with_name(PDF_PATH.stem + "_v2.pdf")
        build_to(out_pdf)
        print("原文件被占用，已写入：%s" % out_pdf)

    build_markdown(metadata, report_sections, docstrings)

    print("已生成：%s" % out_pdf)
    print("已生成：%s" % MD_PATH)


if __name__ == "__main__":
    main()
