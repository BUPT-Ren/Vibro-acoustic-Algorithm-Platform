# -*- coding: utf-8 -*-
"""把 CWRU 42 接口的全部可视化结果整理成带说明、带目录的分组 PDF 图册。"""
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
    Table, TableStyle,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FIG_ROOT = os.path.join(ROOT, "results", "CWRU_42接口验证", "figures")
RESULT_DIR = os.path.join(ROOT, "results", "CWRU_42接口验证")
VERIFY_DIR = os.path.join(ROOT, "results", "CWRU验证")
OUT_PDF = os.path.join(RESULT_DIR, "CWRU_42接口图册.pdf")

NAVY = colors.HexColor("#1F3864")
ACCENT = colors.HexColor("#C55A11")
LIGHT = colors.HexColor("#F2F5F9")
BORDER = colors.HexColor("#D5DCE4")
TEXT = colors.HexColor("#2A2A2A")
GRAY = colors.HexColor("#6B7280")

pdfmetrics.registerFont(TTFont("CJK", "C:/Windows/Fonts/Deng.ttf"))
pdfmetrics.registerFont(TTFont("CJK-B", "C:/Windows/Fonts/simhei.ttf"))

S_COVER_TITLE = ParagraphStyle("cover_title", fontName="CJK-B", fontSize=27,
                               leading=36, textColor=NAVY, alignment=TA_CENTER,
                               wordWrap="CJK", spaceAfter=4)
S_COVER_SUB = ParagraphStyle("cover_sub", fontName="CJK", fontSize=12,
                             leading=19, textColor=GRAY, alignment=TA_CENTER,
                             wordWrap="CJK")
S_COVER_BOX = ParagraphStyle("cover_box", fontName="CJK", fontSize=11,
                             leading=18, textColor=TEXT, alignment=TA_CENTER,
                             backColor=LIGHT, borderColor=BORDER,
                             borderWidth=1, borderPadding=12, borderRadius=6,
                             wordWrap="CJK",
                             spaceBefore=18, spaceAfter=0)
S_TOC_TITLE = ParagraphStyle("toc_title", fontName="CJK-B", fontSize=18,
                             leading=24, textColor=NAVY, wordWrap="CJK",
                             spaceAfter=10)
S_TOC_ITEM = ParagraphStyle("toc_item", fontName="CJK", fontSize=11,
                            leading=18, textColor=TEXT, leftIndent=2,
                            wordWrap="CJK",
                            spaceBefore=4)
S_H1 = ParagraphStyle("h1", fontName="CJK-B", fontSize=14.5, leading=20,
                      textColor=colors.white, backColor=NAVY,
                      borderColor=NAVY, borderWidth=1, borderPadding=6,
                      borderRadius=4, wordWrap="CJK",
                      spaceBefore=16, spaceAfter=8)
S_INTRO = ParagraphStyle("intro", fontName="CJK", fontSize=10, leading=15,
                         textColor=TEXT, wordWrap="CJK", spaceAfter=10)
S_IFACE = ParagraphStyle("iface", fontName="CJK-B", fontSize=11.5, leading=16,
                         textColor=ACCENT, backColor=colors.HexColor("#FDEEE3"),
                         borderColor=colors.HexColor("#F0C6A4"), borderWidth=0.8,
                         borderPadding=7, borderRadius=3, wordWrap="CJK",
                         spaceBefore=0, spaceAfter=0)
S_DESC = ParagraphStyle("desc", fontName="CJK", fontSize=9.5, leading=14.5,
                        textColor=TEXT, backColor=LIGHT, borderColor=BORDER,
                        borderWidth=0.6, borderPadding=10, borderRadius=3,
                        wordWrap="CJK",
                        spaceBefore=0, spaceAfter=0)
S_ANA = ParagraphStyle("ana", fontName="CJK", fontSize=9.5, leading=14.5,
                       textColor=colors.HexColor("#1F3864"),
                       backColor=colors.HexColor("#EAF2FA"),
                       borderColor=colors.HexColor("#BFD4EA"),
                       borderWidth=0.6, borderPadding=10, borderRadius=3,
                       wordWrap="CJK",
                       spaceBefore=0, spaceAfter=0)
S_DIFF = ParagraphStyle("diff", fontName="CJK", fontSize=9.5, leading=14.5,
                        textColor=colors.HexColor("#2F5A2F"),
                        backColor=colors.HexColor("#EEF6EE"),
                        borderColor=colors.HexColor("#C9E0C9"),
                        borderWidth=0.6, borderPadding=10, borderRadius=3,
                        wordWrap="CJK",
                        spaceBefore=0, spaceAfter=0)
S_CAP_C = ParagraphStyle("cap_c", fontName="CJK", fontSize=8.5, leading=11,
                         textColor=GRAY, alignment=TA_CENTER, wordWrap="CJK",
                         spaceAfter=3)
S_NOTE = ParagraphStyle("note", fontName="CJK", fontSize=9.5, leading=14,
                        textColor=TEXT, wordWrap="CJK", spaceAfter=4)
S_TT = ParagraphStyle("term", fontName="CJK-B", fontSize=8.5, leading=11.5,
                      textColor=NAVY, wordWrap="CJK", spaceAfter=2)
S_TD = ParagraphStyle("td", fontName="CJK", fontSize=8.5, leading=11.5,
                      textColor=TEXT, wordWrap="CJK", spaceAfter=2)
S_MATH = ParagraphStyle("math", fontName="CJK", fontSize=9.0, leading=13.5,
                        textColor=TEXT, wordWrap="CJK",
                        leftIndent=4, spaceAfter=2)

FILE_GROUPS = [
    ("97_正常", "97 正常 · 0 HP · 1796 rpm"),
    ("105_内圈", "105 内圈 · 0 HP · 1797 rpm"),
    ("118_滚动体", "118 滚动体 · 0 HP · 1796 rpm"),
    ("130_外圈", "130 外圈 · 0 HP · 1796 rpm"),
]


def img(path, width, height):
    if os.path.exists(path):
        return Image(path, width=width, height=height)
    return Paragraph("<b>缺图:</b> %s" % os.path.basename(path), S_NOTE)


def figure_grid(interface):
    cells = []
    for folder, label in FILE_GROUPS:
        path = os.path.join(FIG_ROOT, folder, "%s.png" % interface)
        cells.append([Paragraph(label, S_CAP_C), img(path, 226, 169)])
    data = [[cells[0], cells[1]], [cells[2], cells[3]]]
    t = Table(data, colWidths=[244, 244], hAlign="CENTER")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


MODULES = [
    ("一、FFT 与窗函数", "基础谱分析。前 4 项对比自实现 FFT 与频率轴是否正确，"
     "后 3 项是窗函数形状，最后是加窗功率谱。", [
        ("fft.dft", "朴素 DFT(直接求和, O(n^2))",
         "对前 1024 点做离散傅里叶变换，显示幅度谱，用于校验自实现 DFT 与频率轴的对应关系。"),
        ("fft.fft_recursive", "递归分治 FFT",
         "对 16384 点做递归 FFT，幅度谱应与迭代版和 numpy 基本一致。"),
        ("fft.fft_iterative", "迭代 FFT(位反转重排)",
         "与递归版互为验证，检查数值一致性。"),
        ("fft.rfft", "实数 FFT(正频率半谱)",
         "只取实信号的正频率部分，横轴为 0 到奈奎斯特频率。"),
        ("fft.hann", "汉宁窗", "汉宁窗的形状，以及同一信号加窗后与矩形窗的频谱对比。"),
        ("fft.hamming", "汉明窗", "汉明窗的形状与加窗前后频谱对比，旁瓣低于矩形窗。"),
        ("fft.blackman", "布莱克曼窗", "布莱克曼窗的形状与加窗前后频谱对比，旁瓣最低。"),
        ("fft.power_spectrum", "加窗单边功率谱",
         "对 16384 点加窗后求功率谱，能量峰位置即主要频率成分。"),
    ]),
    ("二、basic_dsp 基础信号处理", "时频、相关与滤波基础接口。", [
        ("basic_dsp.stft", "短时傅里叶变换",
         "时频图，颜色越亮表示该时刻该频率能量越高，可观察冲击的时频分布。"),
        ("basic_dsp.autocorr", "自相关",
         "周期性冲击会在自相关图上出现等间隔峰值，间隔即冲击周期。"),
        ("basic_dsp.cross_corr", "互相关",
         "信号与其时间反转做互相关，校验相关计算的实现。"),
        ("basic_dsp.welch_psd", "Welch 平均功率谱",
         "分段平均后频谱更平滑，适合观察共振带位置。"),
        ("basic_dsp.lfilter", "IIR 滤波",
         "输入(浅)与滤波输出(深)对比，验证滤波器实现。"),
        ("basic_dsp.fir_filter", "FIR 滤波",
         "直接卷积实现，输入输出对比。"),
    ]),
    ("三、denoise 去噪与预处理", "去直流、去趋势、去离群点、带通、SVD、小波、SSA。", [
        ("denoise.detrend_demean", "去直流 + 去线性趋势",
         "输入(浅)与处理结果(深)对比，消除缓慢漂移。"),
        ("denoise.hampel_filter", "Hampel 离群点剔除",
         "用局部中位数替换超阈值点，适合剔除偶发尖刺。"),
        ("denoise.bandpass", "Butterworth 带通(零相位)",
         "只保留 1200-5400 Hz 频带，冲击成分更突出。"),
        ("denoise.denoise_svd", "SVD 去噪",
         "轨迹矩阵奇异值分解后取前 8 个成分重建，抑制噪声。"),
        ("denoise.wavelet_denoise", "小波阈值去噪",
         "db4 小波 + 软阈值，输入输出对比。"),
        ("denoise.ssa", "奇异谱分析(SSA)",
         "保留 6 个奇异值成分重建，与原始信号对比。"),
    ]),
    ("四、spectral_enhance 谱增强与解调", "包络、倒谱与峭度选带，是轴承诊断的核心。", [
        ("spectral_enhance.hilbert_envelope", "Hilbert 包络",
         "信号(浅)与其包络(深)，包络的起伏节奏就是调制/故障频率。"),
        ("spectral_enhance.bandpass", "带通(谱增强模块)",
         "与 denoise.bandpass 同功能，归属不同模块。"),
        ("spectral_enhance.envelope_spectrum", "包络谱",
         "横轴为频率，故障特征频率 BPFO/BPFI/BSF 会在这里成峰。"),
        ("spectral_enhance.real_cepstrum", "实倒谱",
         "横轴为倒频率(ms)，周期性调制会压缩成等间隔峰值。"),
        ("spectral_enhance.select_band_by_envelope_kurtosis", "包络峭度选带",
         "扫描候选频带，返回包络峭度最大的带通信号及其包络。"),
        ("spectral_enhance.fast_kurtogram", "快速峭度图(简化)",
         "逐层频带峭度色块图，横轴频率(对数)、纵轴层号，颜色越亮峭度越高，"
         "红框标出选中的最佳频带。"),
    ]),
    ("五、decompose 自适应分解与时频", "EMD / VMD / EWT / SST / CWT。", [
        ("decompose.ewt", "经验小波变换(EWT)",
         "按频谱峰划分频带分解，各模态做偏移后叠加显示。"),
        ("decompose.sst", "同步压缩变换(SST)",
         "压缩后的时频表示，频率分辨率比普通 CWT 更高。"),
        ("decompose.cwt_scalogram", "连续小波变换(CWT)",
         "尺度图，横轴时间、纵轴频率，颜色越亮能量越高。"),
        ("decompose.emd_decompose", "经验模态分解(EMD)",
         "显示峭度最大的那条 IMF。"),
        ("decompose.vmd_component", "变分模态分解(VMD)",
         "显示峭度最大的那个模态。"),
    ]),
    ("六、order_analysis 阶比分析", "把等时间采样转成等角度采样，消除转速波动的影响。", [
        ("order_analysis.angular_resample", "角域重采样",
         "按转速积分得到等角度信号，横轴为角度采样点。"),
        ("order_analysis.order_spectrum", "阶次谱",
         "横轴为阶次，1x 为转频、2x 为二倍频，适合变转速诊断。"),
    ]),
    ("七、interp 插值", "角域重采样与重采样的基础。", [
        ("interp.linear_interp", "线性插值",
         "已知点(圆)与插值曲线(线)，边界外取端点值。"),
        ("interp.natural_cubic_spline", "自然三次样条插值",
         "两端二阶导数为 0，曲线更平滑。"),
    ]),
    ("八、peak_detect 峰值检测", "频谱找峰、故障频率提取的基础。", [
        ("peak_detect.find_peaks", "峰值检测",
         "红点标出超过 3 倍标准差、且最小间距 100 点的峰。"),
    ]),
    ("九、pipeline 流水线", "真实数据读取与完整处理链路。", [
        ("pipeline.decimate", "整数倍抽取降采样",
         "输入(浅)与抽取后输出(深)，采样率降到一半。"),
    ]),
]


ANALYSIS = {
    "fft.dft": "正常 97 的频谱能量分布较平缓，故障文件(105/130)在中高频的幅值更高、峰更多。"
               "递归与迭代版 FFT 的幅度谱应基本重合。",
    "fft.fft_recursive": "四个文件幅度谱整体形状不同，故障文件在 1-5 kHz 出现共振峰；"
                        "与迭代版互为验证。",
    "fft.fft_iterative": "与递归版结果一致，频谱中的主峰位置即该信号的主要频率成分。",
    "fft.rfft": "正频率半谱。故障文件比正常文件在中高频有更明显的能量抬升。",
    "fft.hann": "上图是汉宁窗形状，下图是同一信号加窗后与矩形窗的频谱对比，"
                "可见旁瓣明显压低。",
    "fft.hamming": "上图是汉明窗形状，下图对比加窗前后频谱，旁瓣介于汉宁与"
                   "矩形窗之间。",
    "fft.blackman": "上图是布莱克曼窗形状，下图对比加窗前后频谱，旁瓣最低、"
                    "主瓣最宽。",
    "fft.power_spectrum": "加窗功率谱。故障文件在中高频能量更高，正常 97 更平缓。",
    "basic_dsp.stft": "正常 97 能量随时间较均匀；105/130 出现等间隔的竖直亮条纹，"
                      "对应周期性冲击；118 条纹较弱。",
    "basic_dsp.autocorr": "130 在约 9.3 ms、105 在约 6.2 ms 处出现等间隔峰值，"
                          "对应外圈/内圈冲击周期；97 除零滞后外快速衰减。",
    "basic_dsp.cross_corr": "信号与其时间反转的互相关，主要用于校验实现，"
                            "峰的形状由信号对称性决定。",
    "basic_dsp.welch_psd": "分段平均后更平滑。130 在 1-4 kHz 有强共振峰，"
                           "105 全带抬升，118 集中在约 1.5-2 kHz，97 较平。",
    "basic_dsp.lfilter": "浅色为输入、深色为输出。低通后高频毛刺明显减少。",
    "basic_dsp.fir_filter": "卷积平滑后高频成分被压低，波形更光滑。",
    "denoise.detrend_demean": "前后基本重合，主要去掉缓慢漂移；97 幅度最小，130 幅度最大。",
    "denoise.hampel_filter": "处理后与原始几乎重合，说明四个文件没有明显离群尖刺。",
    "denoise.bandpass": "只保留 1200-5400 Hz。130/105 的周期冲击在滤波后更清晰，"
                        "97 只剩窄带噪声。",
    "denoise.denoise_svd": "取前 8 个奇异值重建，高频噪声被压低，130 的周期冲击仍保留。",
    "denoise.wavelet_denoise": "db4 软阈值去噪，背景毛刺减少，冲击峰保留。",
    "denoise.ssa": "保留 6 个成分重建，与输入接近，高频噪声被平滑。",
    "spectral_enhance.hilbert_envelope": "深色包络。130 的包络是等间隔鼓包(外圈冲击)，"
                                         "105 呈转频调制起伏，97 较平。",
    "spectral_enhance.bandpass": "带通后冲击成分更突出，正常 97 基本只剩窄带噪声。",
    "spectral_enhance.envelope_spectrum": "核心诊断图。105 主峰 BPFI 162 Hz 带边带；"
                                          "130 主峰 BPFO 107 Hz 及 2-4 倍谐波；"
                                          "118 有 71 Hz(BSF)与 12 Hz(FTF)小峰但不突出；"
                                          "97 主要是转频谐波。",
    "spectral_enhance.real_cepstrum": "故障文件在倒频率约 6.2 ms(1/BPFI)、9.3 ms(1/BPFO)"
                                      "处出现峰值，97 没有对应结构。",
    "spectral_enhance.select_band_by_envelope_kurtosis": "返回峭度最大的带通信号；"
                                                         "130 包络冲击最规整，105 次之，"
                                                         "118/97 包络较平。",
    "spectral_enhance.fast_kurtogram": "130 在约 1000-2300 Hz 峭度最高(约 6)，"
                                       "105 全带中等，118/97 峭度低，说明滚动体故障冲击弱。",
    "decompose.ewt": "按频谱峰分带，故障文件主要模态集中在中高频共振带，正常 97 更分散。",
    "decompose.sst": "时频能量更集中，130/105 能看到规律的冲击条纹，分辨率高于 CWT。",
    "decompose.cwt_scalogram": "故障文件在 1-5 kHz 出现间歇高能量块，正常 97 较均匀。",
    "decompose.emd_decompose": "峭度最大的 IMF。130 呈现周期冲击，97 更接近噪声。",
    "decompose.vmd_component": "峭度最大的模态，故障文件模态含冲击成分。",
    "order_analysis.angular_resample": "恒转速下重采样后波形与原始接近，主要用于消除转速微小波动。",
    "order_analysis.order_spectrum": "130 在约 3.58 阶、105 在约 5.42 阶附近有峰，"
                                     "对应 BPFO/BPFI 与转频之比；97 以 1x 转频为主。",
    "interp.linear_interp": "折线贴合已知点，四个文件曲线形状由那段数据决定。",
    "interp.natural_cubic_spline": "样条曲线平滑通过已知点，比线性插值更柔和。",
    "peak_detect.find_peaks": "红点为超过 3σ 的峰。130 冲击峰最密集，105 次之，97 几乎没有。",
    "pipeline.decimate": "抽取后采样率减半，波形包络结构保留，时间轴缩短。",
}

DIFF = {
    "fft.dft": "97 频谱较平、幅值最低；105 与 130 在中高频有更多峰、幅值更高；"
               "118 介于两者之间，共振峰偏窄。",
    "fft.fft_recursive": "97 整体能量最低且平滑；105 高频抬升最明显；"
                         "130 在 1-4 kHz 有强峰；118 集中在中高频窄带。",
    "fft.fft_iterative": "与递归版一致；四个文件主峰位置不同，故障文件高频能量更高。",
    "fft.rfft": "97 半谱较平；105 宽带抬升；118 在约 1.5-2 kHz 有峰；130 共振峰最强。",
    "fft.hann": "上半部分四个文件完全相同(窗只取决于长度)；下半部分频谱不同，"
                "反映各信号自身的频率内容。",
    "fft.hamming": "上半部分四个文件完全相同；下半部分频谱不同，反映各信号"
                   "自身的频率内容。",
    "fft.blackman": "上半部分四个文件完全相同；下半部分频谱不同，反映各信号"
                    "自身的频率内容。",
    "fft.power_spectrum": "97 能量最低且平缓；105 全带抬升；118 中频窄峰；130 高频共振峰最强。",
    "basic_dsp.stft": "97 能量均匀；105/130 出现等间隔竖直亮条纹，130 更规整、"
                      "105 有转频调制；118 条纹弱。",
    "basic_dsp.autocorr": "97 除零滞后外快速衰减；105 在约 6.2 ms 处有周期峰；"
                          "118 周期性弱；130 在约 9.3 ms 处周期峰最强。",
    "basic_dsp.cross_corr": "四个文件峰形不同，反映各自时间反转后的对称性；"
                            "这是实现校验图，无诊断含义。",
    "basic_dsp.welch_psd": "97 平滑、能量低；105 全带抬升；118 在 1.5-2 kHz 窄峰；"
                           "130 在 1-4 kHz 共振最强。",
    "basic_dsp.lfilter": "四个文件都表现为高频毛刺减少；130 滤波后仍保留最明显的冲击包络。",
    "basic_dsp.fir_filter": "同样平滑高频；差异主要来自输入波形本身的冲击强弱。",
    "denoise.detrend_demean": "97 幅值最小、近乎噪声；105 有调制冲击；"
                              "118 幅值中等、类正弦；130 冲击最强。",
    "denoise.hampel_filter": "四个文件处理前后几乎重合，均无明显离群点。",
    "denoise.bandpass": "97 滤波后为窄带噪声；105 保留调制冲击；118 较弱；"
                        "130 周期冲击最清晰。",
    "denoise.denoise_svd": "97 重建后更平滑；130 的冲击峰保留最好、能量最高。",
    "denoise.wavelet_denoise": "97 去噪后背景更干净但无特征；105/130 冲击峰保留、"
                               "毛刺减少；118 变化较小。",
    "denoise.ssa": "97 重建与输入几乎重合；130 高频冲击被略为平滑但仍保留。",
    "spectral_enhance.hilbert_envelope": "97 包络平；105 包络随转频起伏；"
                                         "118 包络弱；130 包络等间隔鼓包最明显。",
    "spectral_enhance.bandpass": "97 滤波后为窄带噪声；105 保留调制冲击；"
                                 "118 较弱；130 周期冲击最清晰。",
    "spectral_enhance.envelope_spectrum": "97 主峰为转频谐波；105 BPFI 162 Hz 为主峰"
                                          "并带边带；118 有 71/12 Hz 弱峰、主峰为 2×BPFO；"
                                          "130 BPFO 107 Hz 及 2-4 倍谐波最干净。",
    "spectral_enhance.real_cepstrum": "97 无规律峰值；105 在约 6.2 ms 有峰；"
                                      "118 结构弱；130 在约 9.3 ms 峰最明显。",
    "spectral_enhance.select_band_by_envelope_kurtosis": "97 包络平；105 中等；"
                                                         "118 弱；130 包络冲击最规整。",
    "spectral_enhance.fast_kurtogram": "97 峭度约 3.2；105 约 3.0 且全带；"
                                       "118 约 1.7 最低；130 约 6.1 最高。",
    "decompose.ewt": "97 模态分散；105/130 主要模态集中在共振带，130 能量最高。",
    "decompose.sst": "97 时频均匀；105/130 有规律冲击条纹，130 更清晰。",
    "decompose.cwt_scalogram": "97 能量均匀；105 宽带间歇能量；118 窄带；"
                               "130 高频冲击块最强。",
    "decompose.emd_decompose": "97 IMF 近噪声；105/130 IMF 含周期冲击，130 更明显。",
    "decompose.vmd_component": "同上，故障文件模态冲击更强。",
    "order_analysis.angular_resample": "恒转速下四个文件重采样后波形与原始接近，"
                                       "差异来自原始冲击强弱。",
    "order_analysis.order_spectrum": "97 以 1x 转频为主；105 在约 5.42 阶有峰；"
                                     "118 结构弱；130 在约 3.58 阶峰最明显。",
    "interp.linear_interp": "曲线形状由各文件 2000-3000 点片段决定：97 平缓，130 波动最大。",
    "interp.natural_cubic_spline": "同上，样条曲线更平滑。",
    "peak_detect.find_peaks": "97 几乎无峰；105 峰数中等；118 较少；130 峰最密集。",
    "pipeline.decimate": "抽取后波形包络保留；97 幅值最小，130 冲击最明显。",
}


def cover():
    return [
        Spacer(1, 52 * mm),
        Paragraph("CWRU 轴承数据 · 42 个算法接口图册", S_COVER_TITLE),
        HRFlowable(width="42%", thickness=1.4, color=ACCENT,
                   hAlign="CENTER", spaceBefore=8, spaceAfter=12),
        Paragraph("数据: 97 正常 / 105 内圈 / 118 滚动体 / 130 外圈", S_COVER_SUB),
        Paragraph("统一采样率 12 kHz · 6205 轴承 · 约 1796 rpm", S_COVER_SUB),
        Paragraph("按模块分组，每个接口配中文说明与四文件对比图<br/>"
                  "生成日期: 2026-11-24", S_COVER_BOX),
        PageBreak(),
    ]


def toc():
    items = [Paragraph("目录", S_TOC_TITLE)]
    items.append(Paragraph("· 阅读说明", S_TOC_ITEM))
    items.append(Paragraph("· 数学推导要点", S_TOC_ITEM))
    items.append(Paragraph("· 总览图", S_TOC_ITEM))
    for title, _, _ in MODULES:
        items.append(Paragraph("· " + title, S_TOC_ITEM))
    items.append(Paragraph("· 九、pipeline 流水线(续)", S_TOC_ITEM))
    items.append(PageBreak())
    return items


def glossary_table():
    rows = [
        ("转频 fr", "轴每秒的转数，等于转速(rpm)÷ 60。本数据约 29.9 Hz。"),
        ("BPFO", "滚珠通过外圈频率，外圈故障特征频率，3.5848×fr ≈ 107 Hz。"),
        ("BPFI", "滚珠通过内圈频率，内圈故障特征频率，5.4152×fr ≈ 162 Hz，"
                "通常带有以转频为间隔的边带。"),
        ("BSF", "滚珠自转频率，滚珠故障特征频率，2.357×fr ≈ 70.6 Hz，"
               "滚珠缺陷常看 2 倍 BSF。"),
        ("FTF", "保持架转频，0.3983×fr ≈ 11.9 Hz，常作为滚珠故障的边带出现。"),
        ("包络 / 包络谱", "先取信号幅值的慢变包络，再做傅里叶。突出周期性冲击"
                         "的重复频率，是轴承诊断的核心图。"),
        ("倒谱 / 倒频率", "对对数谱再取傅里叶，横轴为时间(ms)。周期性调制会"
                         "在倒频率上形成等间隔峰值。"),
        ("谱峭度 / Kurtogram", "逐频带计算峭度，峭度越高表示该频带冲击越强，"
                               "用来选共振带。"),
        ("峭度", "衡量信号“尖不尖”的统计量；高斯噪声的峭度约 3。"),
        ("阶次", "频率与转频的比值。1x 为转频，外圈 BPFO 对应约 3.58 阶，"
                "内圈 BPFI 对应约 5.42 阶。"),
        ("共振带 / 选带", "故障冲击激发的高频共振所在的频段，带通滤波通常"
                         "就选这一段。"),
        ("dB(相对)", "本图册谱图的纵轴：把整条谱除以最高峰再取对数，"
                    "最高峰为 0 dB，其余为负数。"),
    ]
    data = [[Paragraph(term, S_TT), Paragraph(desc, S_TD)]
            for term, desc in rows]
    t = Table(data, colWidths=[108, 385], hAlign="CENTER")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT),
    ]))
    return t


def fault_table():
    header = [Paragraph("工况", S_TT), Paragraph("文件与缺陷", S_TT),
              Paragraph("特征频率与读图要点", S_TT)]
    rows = [
        ("正常", "97；轴承健康，无缺陷",
         "谱能量以转频(约 29.9 Hz)及其谐波为主，三条故障特征频率虚线处"
         "没有突出主峰。"),
        ("内圈故障", "105；内圈 0.007 in 缺陷",
         "BPFI ≈ 162 Hz 成为主峰，两侧带约 29.9 Hz 间隔的边带"
         "(约 60、102 Hz)，说明冲击被转频调制。"),
        ("滚动体故障", "118；滚珠 0.007 in 缺陷",
         "BSF ≈ 70.6 Hz，常看 2×BSF，并伴随 FTF ≈ 11.9 Hz 边带；"
         "在四类里最弱、最易漏判。"),
        ("外圈故障", "130；外圈 0.007 in 缺陷",
         "BPFO ≈ 107 Hz 及其 2-4 倍谐波成串出现，几乎没有转频边带，"
         "是四类里最干净的一类。"),
    ]
    data = [header] + [[Paragraph(a, S_TT), Paragraph(b, S_TD),
                        Paragraph(c, S_TD)] for a, b, c in rows]
    t = Table(data, colWidths=[62, 130, 301], hAlign="CENTER")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("BACKGROUND", (0, 1), (0, -1), LIGHT),
    ]))
    return t


def intro():
    return [
        Paragraph("阅读说明", S_H1),
        Paragraph(
            "本图册按模块分组，共 37 个可可视化接口，每个接口配一段中文说明"
            "和四个文件的 2x2 对比图。另有 5 个接口不产生图像: "
            "pipeline.read_meta / load_signal 是读数据，"
            "pipeline.report_peaks / band_power_summary 是打印文本，"
            "pipeline.analyze 的完整流水线图单独列在第九节。", S_INTRO),
        Paragraph(
            "四个文件取自 CWRU 12k 驱动端，同一颗 6205 深沟球轴承、"
            "同一工况(0 HP，约 1796 rpm，统一 12 kHz)，三个故障件都是 "
            "0.007 in 缺陷。因此四个文件之间的差异基本只来自故障位置本身。",
            S_INTRO),
        Paragraph(
            "“0.007”是缺陷直径，单位英寸，等于 7 mil、约 0.178 mm。"
            "CWRU 用 EDM(电火花加工)在轴承零件上人为打出单点损伤，"
            "并提供 0.007 / 0.014 / 0.021 英寸三档尺寸。本图册选用 "
            "0.007 这一最小、最弱档，能在这一档识别出故障更有说服力。",
            S_INTRO),
        Paragraph("四种工况说明", S_IFACE),
        Spacer(1, 3 * mm),
        fault_table(),
        Spacer(1, 3 * mm),
        Paragraph(
            "所有谱图的纵轴都是相对最高峰的 dB 数(最高峰为 0 dB)。"
            "最高峰是在整条频谱上取的，不限于显示窗口。", S_INTRO),
        Paragraph("常用术语", S_IFACE),
        Spacer(1, 3 * mm),
        glossary_table(),
        Spacer(1, 3 * mm),
        PageBreak(),
    ]


def math_notes():
    groups = [
        ("基础谱分析", [
            "DFT：X[k] = Σ x[n]·e^(-j2πkn/N)，k = 0…N-1",
            "FFT 蝶形：X[k] = E[k] + W^k·O[k]，X[k+N/2] = E[k] - W^k·O[k]，"
            "W = e^(-j2π/N)",
            "窗：Hann 0.5 - 0.5·cos(2πn/(N-1))；Hamming 0.54 - 0.46·cos(2πn/(N-1))；"
            "Blackman 0.42 - 0.5·cos(2πn/(N-1)) + 0.08·cos(4πn/(N-1))",
            "功率谱：P[k] = |X[k]|² / (fs·Σw[n]²)",
            "STFT：X[m,k] = Σ x[n]·w[n-mH]·e^(-j2πkn/N)",
            "自相关：r[τ] = Σ x[n]·x[n+τ] = F^-1(|F(x)|²)",
            "Welch：P_avg(k) = (1/L)·Σ P_l(k)",
        ]),
        ("滤波 · 插值 · 峰值", [
            "FIR：y[n] = Σ b[k]·x[n-k]",
            "IIR：y[n] = Σ b_k·x[n-k] - Σ a_k·y[n-k]",
            "零相位 filtfilt：正滤 → 时间反转 → 再滤 → 再反转",
            "线性插值：y = f0 + (f1-f0)/(x1-x0)·(x-x0)",
            "三次样条：S_i(x) = a + b·Δx + c·Δx² + d·Δx³，由二阶导数连续解三对角方程",
            "峰值：x[i] > x[i-1] 且 x[i] > x[i+1]，加 height / distance 约束",
        ]),
        ("去噪与预处理", [
            "去趋势：减均值，再减去最小二乘直线 at+b",
            "Hampel：|x-median| > nσ·1.4826·MAD 时用局部中位数替换",
            "Butterworth：|H(jω)|² = 1 / (1 + (ω/ωc)^(2n))",
            "SVD：轨迹矩阵 H = U·Σ·V^T，保留前 r 个奇异值再对角平均",
            "小波：软阈值 w' = sign(w)·max(|w| - λ, 0)；λ = σ·√(2lnN)，"
            "σ = median(|c|)/0.6745",
            "SSA：嵌入 → SVD → 分组 → 对角平均",
        ]),
        ("谱增强与解调", [
            "Hilbert：z = x + j·H[x]，包络 |z| = √(x² + H[x]²)",
            "包络谱：E(f) = |F(|z| - mean(|z|))|",
            "实倒谱：c[n] = F^-1(log|X(f)|)",
            "谱峭度：K = E[(X - μ)⁴] / σ⁴",
            "Kurtogram：best band = argmax K(band)",
        ]),
        ("分解与时频", [
            "CWT：W(a,b) = (1/√a)·∫ x(t)·ψ*((t-b)/a) dt",
            "EMD：Sifting 迭代，x = Σ IMF_i + r",
            "VMD：约束 Σu_k = x 下最小化带限模态，ADMM 迭代",
            "EWT：按频谱峰划分频带，构造 Meyer 小波滤波",
            "SST：瞬时频率 ω(a,b) = d(arg W)/db，能量沿频率重排",
        ]),
        ("阶比与特征", [
            "角域重采样：θ(t) = ∫ rpm(τ)/60 dτ",
            "阶次：O = f·60/rpm",
            "特征：26 维 = 时域 12 + 频域 9 + 包络谱 4 + 样本熵 1",
        ]),
    ]
    items = [
        Paragraph("数学推导要点", S_H1),
        Paragraph("以下公式提炼自 notes/算法数学推导/，与图册中各接口一一对应。",
                  S_INTRO),
    ]
    for title, lines in groups:
        block = [Paragraph(title, S_IFACE), Spacer(1, 6 * mm)]
        block += [Paragraph(ln, S_MATH) for ln in lines]
        items.append(KeepTogether(block))
        items.append(Spacer(1, 6 * mm))
    items.append(PageBreak())
    return items


def overview():
    return [
        Paragraph("总览图", S_H1),
        Paragraph(
            "这里两张图是整份材料的导读，先把四个文件在同一套处理流程下的"
            "差异看明白，后面每个接口的细节图就更好理解。", S_INTRO),

        KeepTogether([
            Paragraph("图 0-1 · 四文件完整处理概览", S_IFACE),
            Spacer(1, 9 * mm),
            Paragraph(
                "每行一个文件(97 正常、105 内圈、118 滚动体、130 外圈)，"
                "四列对应处理链路的四个步骤: 时域波形、Welch 功率谱、"
                "自适应带通后的包络谱、固定 2-5 kHz 带通后的包络谱。"
                "功率谱中的黄色阴影是谱峭度自动选出的共振频带。", S_DESC),
            Spacer(1, 9 * mm),
            Paragraph(
                '<font name="CJK-B" color="#2F5A2F">逐列怎么看</font>　'
                "第 1 列看冲击是否明显: 130 冲击最强最规律，105 次之且有调制，"
                "118 较弱，97 基本是噪声。第 2 列看能量集中在哪: 故障文件在 "
                "1-5 kHz 有共振峰，正常 97 较平。第 3 列看自动选带下故障频率"
                "是否出现。第 4 列用统一频带做对照，判断自动选带有没有选错。", S_DIFF),
        ]),
        Spacer(1, 4 * mm),
        img(os.path.join(VERIFY_DIR, "cwru_4files_overview.png"), 470, 322),
        Paragraph("图 0-1  四文件处理概览", S_CAP_C),
        Spacer(1, 4 * mm),
        Paragraph(
            '<font name="CJK-B" color="#C55A11">逐文件读图</font>　'
            "97: 时域小振幅噪声，PSD 较平，两列包络谱主峰都是转频谐波，"
            "没有 BPFO/BPFI 主峰。105: 时域有调制冲击，PSD 宽带抬升，"
            "包络谱 BPFI 162 Hz 为主峰并带边带。118: 冲击弱，PSD 中频窄峰，"
            "自适应带里 BSF 不明显，固定带能看到 71 Hz、12 Hz 小峰但主峰是 "
            "2×BPFO。130: 时域冲击最强，PSD 在 1-4 kHz 共振最强，包络谱 "
            "BPFO 107 Hz 及其 2-4 倍谐波最干净。", S_NOTE),

        Spacer(1, 6 * mm),
        KeepTogether([
            Paragraph("图 0-2 · 包络谱放大图(Welch 平滑)", S_IFACE),
            Spacer(1, 9 * mm),
            Paragraph(
                "把包络谱用 Welch 平均平滑后放大到 0-300 Hz，比全长 FFT 的细密"
                "谱线更易读。右上角黄框标注了每行使用的带通频带。四条虚线是这颗 "
                "6205 轴承的理论故障特征频率: 红 BPFO 约 107 Hz、绿 BPFI 约 162 Hz、"
                "紫 BSF 约 70.6 Hz、橙 FTF 约 11.9 Hz。", S_DESC),
            Spacer(1, 9 * mm),
            Paragraph(
                '<font name="CJK-B" color="#2F5A2F">逐文件读图</font>　'
                "97: 主峰在 26-30 Hz 转频及其谐波，故障频率虚线处没有突出峰。"
                "105: 绿色 BPFI 线 162 Hz 正好压在主峰上，两侧有 60、102 Hz 边带。"
                "118: BSF 70.6 Hz 与 FTF 11.9 Hz 处只有小峰，主峰是转频和 107 Hz "
                "附近成分，证据不足。130: 红色 BPFO 线 107 Hz 为主峰，215 Hz 二次"
                "谐波清晰，几乎没有转频边带，外圈故障最典型。", S_DIFF),
        ]),
        Spacer(1, 4 * mm),
        img(os.path.join(VERIFY_DIR, "cwru_envelope_welch_zoom.png"), 470, 434),
        Paragraph("图 0-2  包络谱放大图", S_CAP_C),
        PageBreak(),
    ]


def module_section(title, intro_text, interfaces):
    items = [Paragraph(title, S_H1), Paragraph(intro_text, S_INTRO)]
    for name, ititle, desc in interfaces:
        block = [
            Paragraph("%s · %s" % (name, ititle), S_IFACE),
            Spacer(1, 9 * mm),
            Paragraph(
                '<font name="CJK-B" color="#C55A11">接口说明</font>　%s' % desc,
                S_DESC),
            Spacer(1, 9 * mm),
            Paragraph(
                '<font name="CJK-B" color="#1F3864">图像解读</font>　%s'
                % ANALYSIS.get(name, "—"),
                S_ANA),
            Spacer(1, 9 * mm),
            Paragraph(
                '<font name="CJK-B" color="#2F5A2F">四文件差异</font>　%s'
                % DIFF.get(name, "—"),
                S_DIFF),
            Spacer(1, 6 * mm),
            figure_grid(name),
        ]
        items.append(KeepTogether(block))
        items.append(Spacer(1, 6 * mm))
    items.append(PageBreak())
    return items


def pipeline_analyze_section():
    items = [
        Paragraph("九、pipeline 流水线(续)", S_H1),
        Paragraph(
            "pipeline.analyze 是唯一内部自带的完整出图接口，每个文件一张: "
            "时域波形、对数/线性 PSD、包络谱、包络倒谱与选带摘要。", S_INTRO),
    ]
    for no, label in [(97, "97 正常"), (105, "105 内圈"),
                      (118, "118 滚动体"), (130, "130 外圈")]:
        items.append(KeepTogether([
            Paragraph("%d · %s" % (no, label), S_IFACE),
            Spacer(1, 2 * mm),
            img(os.path.join(RESULT_DIR, "%d.png" % no), 470, 352),
        ]))
        items.append(Spacer(1, 3 * mm))
    items.append(Spacer(1, 9 * mm))
    items.append(Paragraph(
        '<font name="CJK-B" color="#1F3864">图像解读</font>　'
        "97 的包络谱与选带未出现轴承故障特征；105 的 BPFI、130 的 BPFO "
        "在包络谱中为 0 dB 主峰并带谐波族；118 的滚动体特征较弱。", S_ANA))
    items.append(Spacer(1, 9 * mm))
    items.append(Paragraph(
        '<font name="CJK-B" color="#2F5A2F">四文件差异</font>　'
        "97 各谱图无故障特征；105 BPFI 与 130 BPFO 均为主峰且带谐波，"
        "其中 130 谐波族最干净；118 的滚动体特征最弱，最易漏判。", S_DIFF))
    items.append(Spacer(1, 9 * mm))
    items.append(Paragraph(
        "未出图接口: read_meta / load_signal(读数据)，"
        "report_peaks / band_power_summary(打印文本)。", S_NOTE))
    return items


def first_page(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, A4[1] - 11 * mm, A4[0], 11 * mm, fill=1, stroke=0)
    canvas.restoreState()


def later_pages(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.6)
    canvas.line(18 * mm, A4[1] - 14 * mm, A4[0] - 18 * mm, A4[1] - 14 * mm)
    canvas.setFont("CJK", 8)
    canvas.setFillColor(GRAY)
    canvas.drawString(18 * mm, A4[1] - 12 * mm, "CWRU 轴承数据 · 42 个算法接口图册")
    canvas.line(18 * mm, 13 * mm, A4[0] - 18 * mm, 13 * mm)
    canvas.drawCentredString(A4[0] / 2.0, 8 * mm, "第 %d 页" % doc.page)
    canvas.restoreState()


def main():
    def make_story():
        story = cover() + toc() + intro() + math_notes() + overview()
        for title, intro_text, interfaces in MODULES:
            story += module_section(title, intro_text, interfaces)
        story += pipeline_analyze_section()
        return story

    def build_to(path):
        doc = SimpleDocTemplate(
            path, pagesize=A4,
            leftMargin=18 * mm, rightMargin=18 * mm,
            topMargin=18 * mm, bottomMargin=18 * mm,
            title="CWRU 42 接口图册",
        )
        doc.build(make_story(), onFirstPage=first_page,
                  onLaterPages=later_pages)
        return path

    try:
        target = build_to(OUT_PDF)
    except PermissionError:
        target = os.path.splitext(OUT_PDF)[0] + "_v2.pdf"
        target = build_to(target)
        print("原文件被占用，已写入:", target)
    print("PDF:", target)


if __name__ == "__main__":
    main()
