import math

from app.utils.baseUtil import bfloats, parse_degree_minute_concat_flexible
from app.utils.baseUtil import convert_value

# 1. 跨越点处导地线风偏计算

# 跨越架待放线单位长度重量 = calculate_weight_length(跨越架承载索直径)
def calculate_weight_length(d):
    """
    计算单位长度风荷载 ω4(10)
    :param d: 导线外径 (mm) 
    :param K: 风载体型系数 
    :return: 单位长度风荷载 ω4(10) (N/m)
    """
    # 确保导线外径的单位是毫米
    converted_value, unit = convert_value(d, "导线外径")
 
    converted_value, = bfloats(converted_value)
    # 根据导线外径确定风载体形系数K
    if converted_value <= 17:
        K = 1.2
    else:
        K = 1.1
        
    omega4_10 = 0.0613 * K * converted_value
    print(f"omega4_10={omega4_10}")
    return round(omega4_10, 2)


# 风偏 = calculate_wind_deflection(
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度 
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d         # 导线外径
#)
def calculate_wind_deflection(omega1, lambda_, l, x, H, d):
    """
    计算风偏（向上取整）
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param K: 风载体型系数 
    :return: 风偏 Zx (m)，向上取整
    """
    omega1, unit = convert_value(omega1, "单位长度的自重力")
    lambda_, unit = convert_value(lambda_, "导线的施工线路跨越档两端绝缘子串长度")
    l, unit = convert_value(l, "跨越档档距")
    x, unit = convert_value(x, "高速公路中心距近跨越铁塔中心的距离")
    H, unit = convert_value(H, "水平放线张力")
    d, unit = convert_value(d, "导线外径")
    omega1, lambda_, l, x, H, d = bfloats(omega1, lambda_, l, x, H, d)
    # 计算单位长度风荷载
    omega4_10 = calculate_weight_length(d)
    # 计算风偏 Zx
    Zx = omega4_10 * (lambda_ / omega1 + (x * (l - x)) / (2 * H))
    result = str(round(Zx, 2)) + " m"
    print(f"风偏 = {result}")
    return result

# 2. 架体宽度计算
# 架体宽度计算 = calculate_frame_width(
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度 
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d,        # 导线外径
# b,        # 跨越档内侧导线挂点与外侧光缆挂点间距
# C         # 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离
#)
def calculate_frame_width_3(omega1, lambda_, l, x, H, d, b, C):
    """
    计算架体宽度B
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :return: 架体宽度 B (m)
    """
    omega1, unit = convert_value(omega1, "单位长度的自重力")
    lambda_, unit = convert_value(lambda_, "导线的施工线路跨越档两端绝缘子串长度")
    l, unit = convert_value(l, "跨越档档距")
    x, unit = convert_value(x, "高速公路中心距近跨越铁塔中心的距离")
    H, unit = convert_value(H, "水平放线张力")
    d, unit = convert_value(d, "导线外径")
    b, unit = convert_value(b, "跨越档内侧导线挂点与外侧光缆挂点间距")
    C, unit = convert_value(C, "跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离")
    omega1, lambda_, l, x, H, d, b, C = bfloats(omega1, lambda_, l, x, H, d, b, C)
    
    # 计算导线风偏值Zx
    Zx = calculate_wind_deflection(omega1, lambda_, l, x, H, d)
    Zx, = bfloats(Zx)
    
    # 计算架体宽度B，使用新公式 B≥(2Z_X+b)+C
    B = (2 * Zx + b) + C
    
    result = str(round(B, 2)) + " m"
    print(f"架体宽度 = {result}")
    return result

# 3. 封网长度计算
# 封网长度 = calculate_minimum_Lw(
# Bk,       # 被跨高速公路宽度
# Bw,       # 架面与被跨越物水平安全距离
# alpha,    # 施工线路与被跨高速公路的夹角
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d,        # 导线外径
# b,        # 跨越档内侧导线挂点与外侧光缆挂点间距
# C         # 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离

def calculate_minimum_Lw_3(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C):
    """
    计算封网长度Lw
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :return: 封网长度Lw (m)
    """
    # 将所有参数转换为浮点数
    Bk, Bw, omega1, lambda_, l, x, H, d, b, C = bfloats(Bk, Bw, omega1, lambda_, l, x, H, d, b, C)
    alpha = parse_degree_minute_concat_flexible(alpha)
    # 计算架体宽度B
    B = calculate_frame_width_3(omega1, lambda_, l, x, H, d, b, C)
    B, = bfloats(B)
    
    # 计算L_b = B/(2*tan(α))
    alpha_rad = math.radians(alpha)
    Lb = B / (2 * math.tan(alpha_rad))
    
    # 根据公式 Lw = (Bk/sin(α)) + (Bw/tan(α)) + 2×Lb 计算封网长度
    Lw = (Bk / math.sin(alpha_rad)) + (Bw / math.tan(alpha_rad)) + 2 * Lb

    result = str(round(Lw, 2)) + " m"
    return result

# 4. 架体高度计算
# 架体高度 = calculate_crossing_height(
# Hmin,     # 跨越架封顶网距路面的最小高度
# HG,       # 高速公路路面相对第一排跨越架施工地面高度
# Bk,       # 被跨高速公路宽度
# Bw,       # 架面与被跨越物水平安全距离
# alpha,    # 施工线路与被跨高速公路的夹角
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d,        # 导线外径
# b,        # 跨越档内侧导线挂点与外侧光缆挂点间距
# C,        # 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离
# Wf,       # 单位长度上承载网片重量
# Wd,       # 落网导线折算单位长度重量
# H1,       # 网架安装后主绳水平张力
# phi       # 跨越架两侧高差角
# )
def calculate_crossing_height_3(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi):
    """
    计算跨越架高度
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :return: 架体高度 (m)
    """
    Hmin, HG, Bk, Bw, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi = bfloats(
        Hmin, HG, Bk, Bw, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi
    )
    alpha = parse_degree_minute_concat_flexible(alpha)

    f3 = calculate_sag_accident(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    f3,= bfloats(f3)
    HK_min = Hmin + HG + f3
    result = str(round(HK_min, 2)) + " m"
    return result

# 5. 落网导线长度计算
#落网导线长度 = calculate_mid_phase_fallen_wire_length(
# Bk,       # 被跨高速公路宽度
# Bw,       # 架面与被跨越物水平安全距离
# alpha,    # 施工线路与被跨高速公路的夹角
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d,        # 导线外径
# b,        # 跨越档内侧导线挂点与外侧光缆挂点间距
# C,        # 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离
# LG,       # 封网小号侧到跨越架架体的距离
# LG1       # 封网大号侧到跨越架架体的距离
def calculate_mid_phase_fallen_wire_length(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, LG, LG1):
    """
    计算落网导线长度
    :param Bk: 被跨高速公路宽度(m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param LG: 封网小号侧到跨越架架体的距离
    :param LG1: 封网大号侧到跨越架架体的距离
    :return: 落网导线长度 Lc (m)
    """
    Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, LG, LG1 = bfloats(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, LG, LG1)
    Lw = calculate_minimum_Lw_3(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C)
    Lw, = bfloats(Lw)
    # 计算中相导线落网长度
    Lc = (3 / 8) * (LG + LG1) + Lw
    result = str(round(Lc, 2)) + " m"
    return result

# 6. 跨越架封顶网计算
#(1)空载情况下主绳弧垂计算
#空载情况下主绳弧垂计算
# 主绳空载弧垂 = calculate_f1(
# Bk,       # 被跨高速公路宽度
# Bw,       # 架面与被跨越物水平安全距离
# alpha,    # 施工线路与被跨高速公路的夹角
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d,        # 导线外径
# b,        # 跨越档内侧导线挂点与外侧光缆挂点间距
# C,        # 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离
# Tp,       # 承载索拉破断力
# w1,       # 主绳空载状态的单位长度重量
# phi,      # 跨越架两侧高差角
# H0        # 主绳空载安装张力
# )
def calculate_f1(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Tp, w1, phi, H0):
    """
    计算f1
    :param Bk: 被跨高速公路宽度(m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Tp: 承载索拉破断力 (N)
    :param w1: 主绳空载状态的单位长度重量
    :param phi: 跨越架两侧高差角 (度) 
    :param H0: 主绳空载安装张力
    :return: f1值 (m)
    """
    # 将参数转换为浮点数
    Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Tp, w1, phi, H0 = bfloats(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Tp, w1, phi, H0)
    
    # 计算H0（调用之前的函数）

    Lw = calculate_minimum_Lw_3(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C)
    Lw, = bfloats(Lw)
    # 将角度转换为弧度
    phi_rad = math.radians(phi)
    
    # 计算cos(Φ)
    cos_phi = math.cos(phi_rad)
    
    # 计算f1 = ωλ²/(8H₀cosΦ)
    f1 = (w1 * Lw**2) / (8 * H0 * cos_phi)
    
    # 返回结果（保留3位小数）
    result = str(round(f1, 2)) + " m"
    return result

#(2).绳网安装完成后网架弧垂
#KZ = calculate_kz_components(
# wf,       # 封网装置折算单位长度重量
# w0,       # 承载索单位长度的重量
# m1,       # 网近端至小号侧杆塔距离
# m2,       # 网远端至小号侧杆塔距离
# l         # 跨越档档距
#)
def calculate_kz_components(wf, w0, m1, m2, l):
    """
    计算KZ1和KZ2
    :param wf: 封网装置折算单位长度重量 (N/m) 
    :param w0: 承载索单位长度的重量 (N/m) 
    :param m1: 网近端至小号侧杆塔距离 (m) 
    :param m2: 网远端至小号侧杆塔距离 (m) 
    :param l: 跨越档档距
    :return: KZ1, KZ2, KZ
    """
    wf, w0, m1, m2, l = bfloats(wf, w0, m1, m2, l)
    # 计算比率
    wf_w0_ratio = wf / w0
    m1_I_ratio = m1 / l
    m2_I_ratio = m2 / l

    # 计算KZ1
    KZ1 = (1 +
           6 * wf_w0_ratio * (m1_I_ratio) ** 2 +
           4 *((wf_w0_ratio) ** 2 - wf_w0_ratio) * (m1_I_ratio) ** 3 -
           3 * (wf_w0_ratio) ** 2 * (m1_I_ratio) ** 4)

    # 计算KZ2
    KZ2 = (1 +
           6 * wf_w0_ratio * (m2_I_ratio) ** 2 +
           4 * ((wf_w0_ratio) ** 2 - wf_w0_ratio) * (m2_I_ratio) ** 3 -
           3 * (wf_w0_ratio) ** 2 * (m2_I_ratio) ** 4)

    # 计算KZ
    KZ = KZ2 - KZ1
    print(f"KZ={KZ}")
    return KZ1, KZ2, KZ

# 绳网安装完成后网架弧垂f 
# 绳网安装完成后网架弧垂f = calculate_sag_wancheng(
# Wf,       # 单位长度上承载网片重量
# W1,       # 主绳空载状态的单位长度重量
# Bk,       # 被跨高速公路宽度
# Bw,       # 架面与被跨越物水平安全距离
# alpha,    # 施工线路与被跨高速公路的夹角
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d,        # 导线外径
# b,        # 跨越档内侧导线挂点与外侧光缆挂点间距
# C,        # 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离
# H1,       # 网架安装后主绳水平张力
# phi       # 跨越架两侧高差角
# )
def calculate_sag_wancheng(Wf, W1, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, H1, phi):
    """
    计算事故状态下的弧垂
    :param Wf: 单位长度上承载网片重量
    :param W1: 主绳空载状态的单位长度重量
    :param Bk: 被跨高速公路宽度(m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param H1: a网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :return: 绳网安装完成后网架弧垂 f2 (m)

    """
    Wf, W1, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, H1, phi = bfloats(
        Wf, W1, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, H1, phi
    )

    # 计算跨越架封网长度Lw
    Lw = calculate_minimum_Lw_3(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C)
    Lw, = bfloats(Lw)
    
    W2 = Wf + W1
    phi_rad = math.radians(phi)
    f2 = (W2 * Lw ** 2) / (8 * H1 * math.cos(phi_rad))
    result = str(round(f2, 2)) + " m"
    print(f"绳网安装完成后网架弧垂f={result}")
    return result

#(4)事故状态下网架弧垂
#Kz3 = calculate_kz3_components(
# wfd,      # 绝缘绳网和落网导线经折算后的单位长度重量
# w0,       # 承载索单位长度的重量
# m1,       # 网近端至小号侧杆塔距离
# m2,       # 网远端至小号侧杆塔距离
# l         # 跨越档档距
#)
def calculate_kz3_components(wfd, w0, m1, m2,l):
    """
    计算KZ31和KZ32
    :param wfd: 绝缘绳网和落网导线经折算后的单位长度重量
    :param w0: 承载索单位长度的重量
    :param m1: 网近端至小号侧杆塔距离
    :param m2: 网远端至小号侧杆塔距离
    :param l:跨越档档距
    :return: KZ31, KZ32, KZ3
    """
    wfd, w0, m1, m2, l = bfloats(wfd, w0, m1, m2, l)
    # 计算比率
    wfd_w0_ratio = wfd / w0
    m1_I_ratio = m1 / l
    m2_I_ratio = m2 / l

    # 计算KZ31
    KZ31 = (1 +
            6 * wfd_w0_ratio * (m1_I_ratio) ** 2 +
            4 * ((wfd_w0_ratio) ** 2 - wfd_w0_ratio) * (m1_I_ratio) ** 3 -
            3 * (wfd_w0_ratio) ** 2 * (m1_I_ratio) ** 4)

    # 计算KZ32
    KZ32 = (1 +
            6 * wfd_w0_ratio * (m2_I_ratio) ** 2 +
            4 * ((wfd_w0_ratio) ** 2 - wfd_w0_ratio) * (m2_I_ratio) ** 3 -
            3 * (wfd_w0_ratio) ** 2 * (m2_I_ratio) ** 4)

    # 计算KZ3
    KZ3 = KZ32 - KZ31
    return round(KZ31, 2), round(KZ32, 2), round(KZ3, 2)

#kz4 = calculate_kz4_components(
# m1,       # 网近端至小号侧杆塔距离
# m2,       # 网远端至小号侧杆塔距离
# LG,       # 封网小号侧到跨越架架体的距离
# LG1,      # 封网大号侧到跨越架架体的距离
# l,        # 跨越档档距
# w0        # 承载索单位长度的重量
#)
def calculate_kz4_components(m1, m2, LG, LG1, l, w0):
    """
    计算KZ41和KZ42
    :param m1: 网近端至小号侧杆塔距离
    :param m2: 网远端至小号侧杆塔距离
    LG:封网小号侧到跨越架架体的距离
    LG1:封网大号侧到跨越架架体的距离
    :param l: 跨越档档距
    :param w0:承载索单位长度的重量
    :return: KZ41, KZ42, KZ4
    """
    m1, m2, LG, LG1, l, w0 = bfloats(m1, m2, LG, LG1, l, w0)
    P1 = (3/8) *LG
    P2 = (3/8) *LG1

    # 计算KZ41
    KZ41 = 1 + 12 * (m1 * P1) / (l ** 2 * w0 ** 2) * (w0 + P1 / l) * (1 - m1 / l)

    # 计算KZ42
    KZ42 = 1 + 12 * (m2 * P2) / (l ** 2 * w0 ** 2) * (w0 + P2 / l) * (1 - m2 / l)

    # 计算KZ4
    KZ4 = KZ41 + KZ42
    return KZ41, KZ42, KZ4

# 事故状态下网架弧垂f = calculate_sag_accident(
# Bk,       # 被跨高速公路宽度
# Bw,       # 架面与被跨越物水平安全距离
# alpha,    # 施工线路与被跨高速公路的夹角
# omega1,   # 单位长度的自重力
# lambda_,  # 施工线路跨越档两端绝缘子串长度
# l,        # 跨越档档距
# x,        # 高速公路中心距近跨越铁塔中心的距离
# H,        # 水平放线张力
# d,        # 导线外径
# b,        # 跨越档内侧导线挂点与外侧光缆挂点间距
# C,        # 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离
# Wf,       # 单位长度上承载网片重量
# Wd,       # 落网导线折算单位长度重量
# H1,       # 事故状态时承载索的水平张力
# phi       # 跨越架两侧高差角
#)
def calculate_sag_accident(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi):
    """
    计算事故状态下的弧垂
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 事故状态时承载索的水平张力
    :param phi: 跨越架两侧高差角
    :return: 事故状态下网架弧垂 f3 (m) 
    """
    Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi = bfloats(
        Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi
    )

    # 计算跨越架封网长度Lw
    Lw = calculate_minimum_Lw_3(Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C)
    Lw, = bfloats(Lw)
    W3 = Wf+ Wd
    phi_rad = math.radians(phi)
    print(f"H1={H1}")
    f3 = (W3 * 28 ** 2) / (8 * H1 * math.cos(phi_rad))
    result = str(round(f3, 2)) + " m"
    return result
#8.跨越架拉线计算
# (一) 跨越架全面风压计算
#跨越架全面风压 = calculate_wind_pressure(
# k,        # 风载体系数
# V,        # 风速
# Ac        # 架面杆件整体投影面积
#)
def calculate_wind_pressure(k, V, Ac):
    """
    计算跨越架全面风压
    :param k: 风载体系数
    :param V: 风速 (m/s) 
    :param Ac: 架面杆件整体投影面积 (m²) 
    :return: 跨越架全面风压 HF (N)
    """
    k, V, Ac = bfloats(k, V, Ac)
    HF = 9.81 * k * (V ** 2 / 16) * Ac
    result = str(round(HF, 2)) + " N"
    return result
#（二）倾覆力矩计算
def calculate_vertical_impact_load(n, omega, beta):
    """
    计算导线落架后垂直冲击荷载 WJS
    :param n: 子导线数量 - 缺失参数
    :param omega: 单位长度的自重力 (N/m) 
    :param beta: 导线落网后水平荷载计算冲击系数 
    :return: 垂直冲击荷载 WJS (N)
    """
    n, omega, beta = bfloats(n, omega, beta)
    WJS = n * 200 * omega * beta
    result = str(round(WJS, 2)) + " N"
    return result


def calculate_horizontal_impact_load(n, omega, beta, epsilon):
    """
    计算导线落架后水平冲击荷载 PS
    :param n: 子导线数量 - 缺失参数
    :param omega: 单位长度的自重力 (N/m) 
    :param beta: 导线落网后水平荷载计算冲击系数 
    :param epsilon: 导线对跨越架横担的摩擦系数
    :return: 水平冲击荷载 PS (N)
    """
    n, omega, beta, epsilon = bfloats(n, omega, beta, epsilon)
    WJS = calculate_vertical_impact_load(n, omega, beta)
    WJS,=bfloats(WJS)
    PS = WJS * epsilon
    result = str(round(PS, 2)) + " N"
    return result

#倾覆力矩计算 =calculate_overturning_moment(
#子导线数量
#单位长度的自重力
#导线落网后水平荷载计算冲击系数
#导线对跨越架横担的摩擦系数
#风载体系数
#风速
#架面杆件整体投影面积
#跨越架封顶网距轨顶的最小高度
#高速公路路面相对第一排跨越架施工地面高度 
#被跨高速公路宽度
#架面与被跨越物水平安全距离
#施工线路与被跨高速公路的夹角
#网架伸出被跨越铁路的保护距离
#单位长度上承载网片重量
#落网导线折算单位长度重量
#网架安装后主绳水平张力；
#跨越架两侧高差角)
def calculate_overturning_moment(n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi):
    """
    计算倾覆力矩 Wmov
    :param n: 子导线数量 
    :param omega: 单位长度的自重力 (N/m) 
    :param beta: 导线落网后水平荷载计算冲击系数 
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²) 
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :return: 倾覆力矩 Wmov (N·m)
    """
    n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi = bfloats(n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    
    # 计算架体宽度B
    B = calculate_frame_width_3(omega1, lambda_, l, x, H, d, b, C)
    B, = bfloats(B)
    
    # 计算Lb = B/(2*tan(α))
    alpha_rad = math.radians(alpha)
    Lb = B / (2 * math.tan(alpha_rad))
    
    PS = calculate_horizontal_impact_load(n, omega, beta, epsilon)
    PS, = bfloats(PS)
    HF = calculate_wind_pressure(k, V, Ac)
    HF, = bfloats(HF)
    L = calculate_crossing_height_3(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    L, = bfloats(L)
    Wmov = PS * (L*(2/3)) + HF * L
    result = str(round(Wmov, 2)) + " N"
    print(f"倾覆力矩 = {Wmov}")
    return result
# (三) 倾覆力弯矩差计算
def calculate_resisting_moment(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi):
    """
    计算抗倾覆力矩
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param omega: 单位长度的自重力 (N/m)
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :return: 抗倾覆力矩 Wmr (N·m)
    """
    gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi = bfloats(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    
    # 计算架体宽度B
    B = calculate_frame_width_3(omega1, lambda_, l, x, H, d, b, C)
    B, = bfloats(B)
    
    Wmov = calculate_overturning_moment(n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    Wmov, = bfloats(Wmov)
    
    Wmr = gk * B - Wmov
    result = str(round(Wmr, 2)) + " N"
    
    return result


def calculate_moment_difference(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi):
    """
    计算倾覆力弯矩差
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param omega: 单位长度的自重力 (N/m)
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :return: 倾覆力弯矩差 ΔW (N·m)
    """
    gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi = bfloats(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    Wmr = calculate_resisting_moment(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    Wmr, = bfloats(Wmr)
    Wmov = calculate_overturning_moment(n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    Wmov, = bfloats(Wmov)
    delta_W = Wmr - Wmov
    result = str(round(delta_W, 2)) + " N"
    print(f"倾覆力弯矩差 = {delta_W}")
    return result

# (四) 拉线受力计算
def calculate_stay_line_force(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi):
    """
    计算正面拉线水平受力
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param omega: 单位长度的自重力 (N/m)
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :return: 正面拉线水平受力 T_sum (N)
    """
    gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi = bfloats(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    
    delta_W = calculate_moment_difference(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    delta_W, = bfloats(delta_W)
    
    h = calculate_crossing_height_3(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    h, = bfloats(h)
    
    T_sum = abs(delta_W) / h  # 取绝对值，因为我们需要的是力的大小
    result = str(round(T_sum, 2)) + " N"
    return result


# (五) 单根拉线受力计算
def calculate_single_stay_line_force(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1):
    """
    计算单根拉线受力
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param omega: 单位长度的自重力 (N/m)
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :param alpha_1: 拉线与水平面的夹角 (°)
    :param k1: 拉线安全系数
    :param n1: 单侧拉线根数
    :return: 单根拉线受力 Nz (N)
    """
    gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1 = bfloats(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1)
    
    T_sum = calculate_stay_line_force(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    T_sum, = bfloats(T_sum)
    
    # 将角度转换为弧度
    alpha_1_rad = math.radians(alpha_1)
    
    # 计算单根拉线受力
    Nz = T_sum / (n1 * math.cos(alpha_1_rad))
    
    # 返回结果（保留2位小数）
    result = str(round(Nz, 2)) + " N"
    return result

# (中间值)土壤抗拔体积 = calculate_anchor_volume(地锚宽度, 地锚长度, 地锚埋深, 土壤的计算抗拔角)
def calculate_anchor_volume(d, l, h, phi1):
    """
    计算地锚带动的土体体积
    :param d: 地锚宽度
    :param l: 地锚长度
    :param h: 地锚埋深
    :param phi1: 土壤的计算抗拔角 (度) - 缺失参数
    :return: 土壤抗拔体积 vb (m³)
    """
    d, l, h, phi1 = bfloats(d, l, h, phi1)


    # 转换角度为弧度并计算tan值
    phi1_rad = math.radians(phi1)
    tan_phi1 = math.tan(phi1_rad)

    # 计算土壤抗拔体积 vb，公式：v_b = [d×l + (d+l)×h×tan(φ_1) + 4/3×h²×tan(φ_1)]×h
    vb = (d * l + (d + l) * h * tan_phi1 + (4 / 3) * h ** 2 * tan_phi1) * h

    result = str(round(vb, 2)) + " m3"
    return result # 返回体积，保留6位小数
def calculate_max_anchor_force(d, l, h, phi1, gamma0, K, alpha1):
    """
    计算地锚最大允许拉力
    :param d: 地锚宽度 (m)
    :param l: 地锚长度 (m)
    :param h: 地锚埋深 (m)
    :param phi1: 土壤的计算抗拔角 (°)
    :param gamma0: 土壤密度 (kg/m³)
    :param K: 地锚抗拔安全系数
    :param alpha1: 地锚受力方向与地面夹角 (°)
    :return: 地锚最大允许拉力 P (kN)
    """
    # 将参数转换为浮点数
    d, l, h, phi1, gamma0, K, alpha1 = bfloats(d, l, h, phi1, gamma0, K, alpha1)
    
    # 计算Vb（土壤抗拔体积）
    Vb = calculate_anchor_volume(d, l, h, phi1)  # 转换为mm传入
    Vb, = bfloats(Vb)
    # 计算sin(α)
    alpha_rad = math.radians(alpha1)
    sin_alpha = math.sin(alpha_rad)
    
    # 计算P ≤ (0.00981×Vb×γ0)/(K×sinα)
    P_max = (0.00981 * Vb * gamma0) / (K * sin_alpha)
    
    # 返回结果（保留1位小数，单位转换为kN）
    result = str(round(P_max, 2)) + "N"
    return result

# 9. 跨越架强度稳定性能验算
#（一）施工荷载计算
def calculate_construction_load(omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1):
    """
    计算施工荷载
    :param omega: 单位长度的自重力 (N/m) 
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :param alpha_1: 拉线与水平面的夹角 (°)
    :param k1: 拉线安全系数
    :param n1: 单侧拉线根数
    :return: 施工荷载 W (N)
    """
    omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1 = bfloats(omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1)
    
    # 计算导线荷载部分：200m × ω × 4/2
    wire_load = 200 * omega * 4 / 2
    
    # 计算单根拉线受力
    T = calculate_single_stay_line_force(gk, n, omega, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1)
    T, = bfloats(T)
    
    # 计算拉线垂直分力：T × sin(45°)
    stay_line_load = T * math.sin(math.radians(45))

    # 总荷载
    W = wire_load + stay_line_load
    result = str(round(W, 2)) + "N"
    return result


# (二) 跨越架结构自重轴向力计算
def calculate_axial_force_structure(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1):
    """
    计算跨越架结构自重轴向力
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :param gk1: 单位长度立杆承受的结构自重标准值 (N/m)
    :return: 结构自重轴向力 NG1k (N)
    """
    Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1 = bfloats(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1)
    
    H_height = calculate_crossing_height_3(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi)
    H_height, = bfloats(H_height)
    
    NG1k = H_height * gk1
    result = str(round(NG1k, 2)) + "N"
    return result

# (三) 施工荷载轴向力计算
def calculate_axial_force_construction(omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1):
    """
    计算施工荷载轴向力
    :param omega: 单位长度的自重力 (N/m) 
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m) 
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :param alpha_1: 拉线与水平面的夹角 (°)
    :param k1: 拉线安全系数
    :param n1: 单侧拉线根数
    :return: 施工荷载轴向力 NQK (N)
    """
    omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1 = bfloats(omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1)
    
    W = calculate_construction_load(omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1)
    W, = bfloats(W)
    
    NQK = 0.5 * W
    result = str(round(NQK, 2)) + "N"
    return result

# (四) 立杆段轴向力计算
def calculate_total_axial_force(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1, NG2K, omega, gk, n, beta, epsilon, k, V, Ac, alpha_1, k1, n1):
    """
    计算立杆段轴向力
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m)
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :param gk1: 单位长度立杆承受的结构自重标准值 (N/m) 
    :param NG2K: 扣件自重 (N) 
    :param omega: 单位长度的自重力 (N/m) 
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param alpha_1: 拉线与水平面的夹角 (°)
    :param k1: 拉线安全系数
    :param n1: 单侧拉线根数
    :return: 总轴向力 N (N)
    """
    Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1, NG2K, omega, gk, n, beta, epsilon, k, V, Ac, alpha_1, k1, n1 = bfloats(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1, NG2K, omega, gk, n, beta, epsilon, k, V, Ac, alpha_1, k1, n1)
    
    NG1K = calculate_axial_force_structure(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1)
    NG1K, = bfloats(NG1K)
    
    NQK = calculate_axial_force_construction(omega, gk, n, beta, epsilon, k, V, Ac, Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, alpha_1, k1, n1)
    NQK, = bfloats(NQK)
    
    # 计算结构自重部分
    structural_force = 1.2 * (NG1K + NG2K)

    # 计算施工荷载部分
    construction_force = 0.9 * 1.4 * NQK

    # 计算总轴向力
    N = structural_force + construction_force
    result = str(round(N, 2)) + "N"
    return result

# (五) 钢管细长比计算
def calculate_effective_length(k, mu, h):
    """
    计算立杆计算长度
    :param k: 计算长度附加系数 - 缺失参数
    :param mu: 脚手架整体稳定因素的单杆计算长度系数 - 缺失参数
    :param h: 大横杆步距 (m) - 缺失参数
    :return: 立杆计算长度 l0 (m)
    """
    k, mu, h = bfloats(k, mu, h)
    l0 = k * mu * h
    result = str(round(l0, 2)) + "m"
    return result

def calculate_slenderness_ratio(k, mu, h, i):
    """
    计算钢管细长比
    :param l0: 立杆计算长度 (m) - 对应参数: 立杆计算长度 (m)
    :param i: 回转半径 
    :return: 细长比 λ
    """
    k, mu, h, i = bfloats(k, mu, h, i)
     # 将回转半径从cm转换为m
    l0 = calculate_effective_length(k, mu, h)
    l0, = bfloats(l0)
    lambda_ = l0 / i
    return lambda_
# (六) 钢材抗压强度计算值
def calculate_steel_compressive_strength(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1, NG2K, omega, gk, n, beta, epsilon, k, V, Ac, alpha_1, k1, n1, phi12, A):
    """
    计算钢材抗压强度计算值
    :param Hmin: 跨越架封顶网距路面的最小高度
    :param HG: 高速公路路面相对第一排跨越架施工地面高度
    :param Bk: 被跨高速公路宽度 (m)
    :param Bw: 架面与被跨越物水平安全距离 (m)    
    :param alpha: 施工线路与被跨高速公路的夹角 (°) 
    :param omega1: 单位长度的自重力 (N/m) 
    :param lambda_: 施工线路跨越档两端绝缘子串长度 (m)
    :param l: 跨越档档距 (m)
    :param x: 高速公路中心距近跨越铁塔中心的距离 (m)
    :param H: 水平放线张力 (N) 
    :param d: 导线外径 (mm) 
    :param b: 跨越档内侧导线挂点与外侧光缆挂点间距 (m)
    :param C: 跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离 (m)
    :param Wf: 单位长度上承载网片重量
    :param Wd: 落网导线折算单位长度重量
    :param H1: 网架安装后主绳水平张力
    :param phi: 跨越架两侧高差角
    :param gk1: 单位长度立杆承受的结构自重标准值 (N/m) 
    :param NG2K: 扣件自重 (N) 
    :param omega: 单位长度的自重力 (N/m) 
    :param gk: 跨越架自重 
    :param n: 子导线数量
    :param beta: 导线落网后水平荷载计算冲击系数
    :param epsilon: 导线对跨越架横担的摩擦系数
    :param k: 风载体系数
    :param V: 风速 (m/s)
    :param Ac: 架面杆件整体投影面积 (m²)
    :param alpha_1: 拉线与水平面的夹角 (°)
    :param k1: 拉线安全系数
    :param n1: 单侧拉线根数
    :param phi12: 稳定系数
    :param A: 单根钢管截面积 (mm²)
    :return: 钢材抗压强度计算值 (N/mm²)
    """
    Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1, NG2K, omega, gk, n, beta, epsilon, k, V, Ac, alpha_1, k1, n1, phi12, A = bfloats(Hmin, HG, Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1, NG2K, omega, gk, n, beta, epsilon, k, V, Ac, alpha_1, k1, n1, phi12, A)
    N = calculate_total_axial_force(Hmin, HG,Bk, Bw, alpha, omega1, lambda_, l, x, H, d, b, C, Wf, Wd, H1, phi, gk1, NG2K, omega, gk, n, beta, epsilon, k, V, Ac, alpha_1, k1, n1)
    N, = bfloats(N)
    sigma = N / (phi12 * A)
    result = str(round(sigma, 2)) + "N/mm²"
    return result
# (七) 钢管抗压强度允许值
def calculate_allowable_compressive_strength(FC, k1):
    """
    计算钢管抗压强度允许值
    :param FC: 钢管抗压强度设计值 (N/mm²) - 缺失参数
    :param k1: 安全系数 - 缺失参数
    :return: 钢管抗压强度允许值 0 (N/mm²)
    """
    FC, k1 = bfloats(FC, k1)
    sigma0 = FC / k1
    result = str(round(sigma0, 2)) + "N/mm²"
    return result


'''
# 施工方案计算
'''

def sgfa_calculate(d: dict):
    res_dict = {} 
    

    #(一）。风偏及网宽
    try:
       res_dict['风偏'] = calculate_wind_deflection(
            d['单位长度的自重力'], 
            d['施工线路跨越档两端绝缘子串长度'], 
            d['跨越档档距'], 
            d['高速公路中心距近跨越铁塔中心的距离'], 
            d['水平放线张力'], 
            d['导线外径'], 
        )

    except Exception as e:
        print(e)
    try:
        res_dict['架体宽度'] = calculate_frame_width_3(
            d['单位长度的自重力'], 
            d['施工线路跨越档两端绝缘子串长度'], 
            d['跨越档档距'], 
            d['高速公路中心距近跨越铁塔中心的距离'], 
            d['水平放线张力'], 
            d['导线外径'], 
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
        )

    except Exception as e:
        print(e)
    try:
        res_dict['封网长度'] = calculate_minimum_Lw_3(
            d['被跨高速公路宽度'], 
            d['架面与被跨越物水平安全距离'], 
            d['施工线路与被跨高速公路的夹角'], 
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
        )

    except Exception as e:
        print(e)  
    try:
        res_dict['事故状态下网架弧垂'] =calculate_sag_accident(
            d['被跨高速公路宽度'], 
            d['架面与被跨越物水平安全距离'], 
            d['施工线路与被跨高速公路的夹角'], 
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['事故状态时承载索的水平张力'],
            d['跨越架两侧高差角'],
        )

    except Exception as e:
        print(e) 
    try:
        res_dict['架体高度'] =calculate_crossing_height_3(
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'], 
            d['架面与被跨越物水平安全距离'], 
            d['施工线路与被跨高速公路的夹角'], 
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
        )

    except Exception as e:
        print(e)   
    try:
        res_dict['主绳空载弧垂 '] =calculate_f1(
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'], 
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['承载索拉破断力'], 
            d['主绳空载状态的单位长度重量'],
            d['跨越架两侧高差角'],
            d['主绳空载安装张力'],
        )

    except Exception as e:
        print(e)  
    try:
        res_dict['绳网安装完成后网架弧垂'] =calculate_sag_wancheng(
            d['单位长度上承载网片重量'],
            d['主绳空载状态的单位长度重量'],
            d['被跨高速公路宽度'], 
            d['架面与被跨越物水平安全距离'], 
            d['施工线路与被跨高速公路的夹角'], 
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
        )

    except Exception as e:
        print(e) 
    try:
        res_dict['安装封网装置后_承载索长度增加的增大系数'] =calculate_kz_components(
            d['封网装置折算单位长度重量'],
            d['承载索单位长度的重量'],
            d['网近端至小号侧杆塔距离'], 
            d['网远端至小号侧杆塔距离'], 
            d['跨越档档距'], 
        )

    except Exception as e:
        print(e) 
    try:
        res_dict['落网导线长度'] =calculate_mid_phase_fallen_wire_length(
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'], 
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['封网小号侧到跨越架架体的距离'], 
            d['封网大号侧到跨越架架体的距离'], 
        )

    except Exception as e:
        print(e) 
    try:
        res_dict['绝缘绳网长度范围内导线重量对跨越档承载索长度的增大系数'] =calculate_kz3_components(
            d['绝缘绳网和落网导线经折算后的单位长度重量'],
            d['承载索单位长度的重量'],
            d['网近端至小号侧杆塔距离'], 
            d['网远端至小号侧杆塔距离'], 
            d['跨越档档距'], 
        )

    except Exception as e:
        print(e) 
    try:
        res_dict['绝缘绳网起止点集中荷载对跨越档承载索长度的增大系数'] =calculate_kz4_components(
            d['网近端至小号侧杆塔距离'], 
            d['网远端至小号侧杆塔距离'], 
            d['封网小号侧到跨越架架体的距离'],
            d['封网大号侧到跨越架架体的距离'],
            d['跨越档档距'], 
            d['承载索单位长度的重量'],
        )

    except Exception as e:
        print(e) 
    try:
        res_dict['跨越架全面风压'] =calculate_wind_pressure(
            d['风载体系数'], 
            d['风速'], 
            d['架面杆件整体投影面积'],

        )

    except Exception as e:
        print(e) 
    try:
        res_dict['倾覆力矩计算'] =calculate_overturning_moment(
            d['子导线数量'], 
            d['单位长度的自重力'], 
            d['导线落网后水平荷载计算冲击系数'],
            d['导线对跨越架横担的摩擦系数'],
            d['风载体系数'],
            d['风速'],
            d['架面杆件整体投影面积'],
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
        ) 

    except Exception as e:
        print(e)

    
    try:
        res_dict['倾覆力弯矩差'] = calculate_moment_difference(
            d['跨越架自重'],
            d['子导线数量'], 
            d['单位长度的自重力'], 
            d['导线落网后水平荷载计算冲击系数'],
            d['导线对跨越架横担的摩擦系数'],
            d['风载体系数'],
            d['风速'],
            d['架面杆件整体投影面积'],
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'], 
            d['施工线路跨越档两端绝缘子串长度'], 
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'], 
            d['导线外径'], 
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
        )
    except Exception as e:
        print(e)


    try:
        res_dict['单根拉线受力'] = calculate_single_stay_line_force(
            d['跨越架自重'],
            d['子导线数量'], 
            d['单位长度的自重力'], 
            d['导线落网后水平荷载计算冲击系数'],
            d['导线对跨越架横担的摩擦系数'],
            d['风载体系数'],
            d['风速'],
            d['架面杆件整体投影面积'],
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'], 
            d['施工线路跨越档两端绝缘子串长度'], 
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'], 
            d['导线外径'], 
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
            d['拉线与地面夹角'],
            d['拉线不平衡系数'],
            d['正面拉线设置数量'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['地锚容许抗拔力'] = calculate_max_anchor_force(
            d['地锚宽度'],
            d['地锚长度'],
            d['地锚埋深'],
            d['土壤的计算抗拔角'],
            d['土壤密度'],
            d['地锚抗拔安全系数'],
            d['地锚受力方向与地面夹角'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['施工荷载'] = calculate_construction_load(
            d['单位长度的自重力'],
            d['跨越架自重'],
            d['子导线数量'], 
            d['导线落网后水平荷载计算冲击系数'],
            d['导线对跨越架横担的摩擦系数'],
            d['风载体系数'],
            d['风速'],
            d['架面杆件整体投影面积'],
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'], 
            d['施工线路跨越档两端绝缘子串长度'], 
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'], 
            d['导线外径'], 
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
            d['拉线与地面夹角'],
            d['拉线不平衡系数'],
            d['正面拉线设置数量'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['跨越架结构自重轴向力'] = calculate_axial_force_structure(
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
            d['单位长度立杆承受的结构自重标准值'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['施工荷载轴向力'] = calculate_axial_force_construction(
            d['单位长度的自重力'],
            d['跨越架自重'],
            d['子导线数量'], 
            d['导线落网后水平荷载计算冲击系数'],
            d['导线对跨越架横担的摩擦系数'],
            d['风载体系数'],
            d['风速'],
            d['架面杆件整体投影面积'],
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'], 
            d['施工线路跨越档两端绝缘子串长度'], 
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'], 
            d['导线外径'], 
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
            d['拉线与地面夹角'],
            d['拉线不平衡系数'],
            d['正面拉线设置数量'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['立杆段轴向力'] = calculate_total_axial_force(
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
            d['单位长度立杆承受的结构自重标准值'],
            d['扣件自重'],
            d['单位长度的自重力'],
            d['跨越架自重'],
            d['子导线数量'], 
            d['导线落网后水平荷载计算冲击系数'],
            d['导线对跨越架横担的摩擦系数'],
            d['风载体系数'],
            d['风速'],
            d['架面杆件整体投影面积'],
            d['拉线与地面夹角'],
            d['拉线不平衡系数'],
            d['正面拉线设置数量'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['立杆计算长度'] = calculate_effective_length(
            d['计算长度附加系数'],
            d['脚手架整体稳定因素的单杆计算长度系数'],
            d['大横杆步距'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['钢管细长比'] = calculate_slenderness_ratio(
            d['计算长度附加系数'],
            d['脚手架整体稳定因素的单杆计算长度系数'],
            d['大横杆步距'],
            d['回转半径'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['钢材抗压强度计算值'] = calculate_steel_compressive_strength(
            d['跨越架封顶网距路面的最小高度'],
            d['高速公路路面相对第一排跨越架施工地面高度'],
            d['被跨高速公路宽度'],
            d['架面与被跨越物水平安全距离'],
            d['施工线路与被跨高速公路的夹角'],
            d['单位长度的自重力'],
            d['施工线路跨越档两端绝缘子串长度'],
            d['跨越档档距'],
            d['高速公路中心距近跨越铁塔中心的距离'],
            d['水平放线张力'],
            d['导线外径'],
            d['跨越档内侧导线挂点与外侧光缆挂点间距'],
            d['跨越架架顶超出考虑风偏后施工线路最外侧导地线的距离'],
            d['单位长度上承载网片重量'],
            d['落网导线折算单位长度重量'],
            d['网架安装后主绳水平张力'],
            d['跨越架两侧高差角'],
            d['单位长度立杆承受的结构自重标准值'],
            d['扣件自重'],
            d['单位长度的自重力'],
            d['跨越架自重'],
            d['子导线数量'], 
            d['导线落网后水平荷载计算冲击系数'],
            d['导线对跨越架横担的摩擦系数'],
            d['风载体系数'],
            d['风速'],
            d['架面杆件整体投影面积'],
            d['拉线与地面夹角'],
            d['拉线不平衡系数'],
            d['正面拉线设置数量'],
            d['稳定系数'],
            d['单根钢管截面积'],
        )
    except Exception as e:
        print(e)

    try:
        res_dict['钢管抗压强度允许值'] = calculate_allowable_compressive_strength(
            d['钢管抗压强度设计值'],
            d['安全系数'],
        )
    except Exception as e:
        print(e)
            
    return res_dict
