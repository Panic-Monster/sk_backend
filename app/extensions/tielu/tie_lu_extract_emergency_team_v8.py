# -*- coding: utf-8 -*-
"""
提取"现场应急处置方案"中的人员信息（组长/副组长/组员）和应急号码。
优先：表格 → 若表格提不到任何人员，再走段落兜底。
只使用标准库，直接解析 docx 的 word/document.xml。

运行示例：
python shu_dian_extract_emergency_team_v8.py --dir "D:/docs" --max_members 10 --vice_mode drop_rest

vice_mode：
- drop_rest（默认）：只保留首位副组长，其余忽略；
- demote_rest：首位为副组长，其余并入组员前部；
- keep_all：保留所有副组长（mapping_ext 未在此版输出，如需可加）。
"""
import os, re, json, sys, zipfile
from xml.etree import ElementTree as ET

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

# ========== 基础正则/常量 ==========
NAME_TOKEN = re.compile(r"[一-龥·]{2,8}")
PHONE_STRICT = re.compile(r"(?:\+?86[- ]?)?(?:1[3-9]\d{9}|0\d{2,3}-?\d{7,8})")
PHONE_FLEX = re.compile(r"(?:\+?86[- ]?)?(?:1[3-9]\d{9}|0\d{2,3}-?\d{7,8}|(?<!\d)\d{7,12}(?!\d))")

SURNAMES = set(list(
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻"
    "柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐费廉岑薛雷贺倪汤"
    "滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和穆萧尹姚邵湛汪祁毛禹狄"
    "米贝明臧计成戴宋茅庞熊纪舒屈项祝董粱杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛"
    "林刁钟徐邱骆高夏蔡田樊胡凌霍虞柯管卢经房裘干解应宗丁宣邓郁单杭洪包诸左石"
    "崔吉钮龚程邢滑裴陆荣翁荀羊惠甄曲家封芮储靳汲邴糜松井段富巫乌焦巴弓牧隗山"
    "谷车侯伊宁仇祖武符刘詹叶幸司韶郜黎薄印宿白怀蒲尚温庄晏柴瞿阎充慕连茹宦艾"
    "鱼向古易慎廖庾居步耿匡文寇广阙欧曾关查后荆游竺权逯盖桓万俟司马上官欧阳夏"
    "侯诸葛闻人东方赫连皇甫尉迟公羊澹台公冶宗政濮阳淳于单于太叔申屠公孙仲孙轩"
    "辕令狐钟离宇文长孙慕容鲜于闾丘司徒司空丌官司寇仉督子车端木巫马公西漆雕乐"
    "正壤驷公良拓跋夹谷宰父谷梁段干百里东郭南宫海闫岳"
))
SURNAMES.update(list("卢"))  # 保底确保包含"卢"

NOT_NAME_HINTS = ("协助", "负责", "开展", "组织", "通知", "报告", "启动", "应急", "工作", "相关", "系统", "日常")
ROLE_STOP = {"组长", "副组长", "成员", "组员"}


def _norm(s):
    return re.sub(r"\s+", "", s or "")


def is_name(tok: str) -> bool:
    if not tok: return False
    if tok in ROLE_STOP: return False
    if not NAME_TOKEN.fullmatch(tok): return False
    if tok[0] not in SURNAMES: return False
    if tok[0] in "在由与为把对并及或即": return False
    if len(tok) > 4 and "·" not in tok: return False
    for h in NOT_NAME_HINTS:
        if h in tok: return False
    if tok.endswith(("部", "队", "科", "室", "组", "站", "局", "院", "所", "处", "班", "厂", "司")):
        return False
    STOP = {"项目", "项目部", "施工", "施工队", "公司", "单位", "工程", "电话", "联系方式",
            "应急", "医院", "急救电话", "火警", "交通事故", "报警", "报警电话",
            "项目经理", "副经理", "项目总工", "管理员", "专责", "质量", "信息",
            "综合", "供应", "技术", "施工单位"}
    if tok in STOP: return False
    return True


# ========== 读取 DOCX：段落/表格块 ==========
def _text_from_run(el):
    return "".join((t.text or "") for t in el.findall(".//w:t", NS))


def iter_docx_blocks(docx_path):
    with zipfile.ZipFile(docx_path) as z:
        xml = z.read("word/document.xml")
    root = ET.fromstring(xml)
    body = root.find(".//w:body", NS)
    for el in list(body):
        tag = el.tag
        if tag.endswith("}p"):
            txt = _text_from_run(el).strip()
            if txt:
                yield {"type": "p", "text": txt}
        elif tag.endswith("}tbl"):
            rows = []
            for tr in el.findall(".//w:tr", NS):
                cells = []
                for tc in tr.findall(".//w:tc", NS):
                    cells.append(_text_from_run(tc).strip())
                if any(cells):
                    rows.append(cells)
            if rows:
                yield {"type": "tbl", "rows": rows}


# ========== 表格启发：是否人员表 ==========
ROLE_WORDS = ("组长", "副组长", "总指挥", "副总指挥", "指挥长", "副指挥长", "成员", "成 员")


def looks_people_table_fuzzy(rows):
    for r in rows:
        row_text = "".join(r)
        if (any(w in row_text for w in ROLE_WORDS) and
                any(NAME_TOKEN.search(_norm(c or "")) for c in r) and
                any(PHONE_STRICT.search(c or "") or PHONE_FLEX.search(c or "") for c in r)):
            return True
    return False


# ========== 新增：判断是否为应急车辆配置表 ==========
VEHICLE_TABLE_KEYWORDS = ("车牌", "车牌号", "车牌号码", "车辆", "司机姓名", "驾驶员", "应急车辆",
                          "施工项目部车辆管理负责人")


def looks_vehicle_table(rows):
    """判断表格是否为应急车辆配置表"""
    for r in rows:
        row_text = "".join(r)
        # 检查是否包含车辆相关的关键词
        if any(keyword in row_text for keyword in VEHICLE_TABLE_KEYWORDS):
            return True
    return False


# ========== 新增：判断是否为医院信息表 ==========
HOSPITAL_TABLE_KEYWORDS = ("医院", "医院名称", "医院电话", "医疗机构", "急救医院", "定点医院", "联系电话")


def looks_hospital_table(rows):
    """判断表格是否为医院信息表"""
    for r in rows:
        row_text = "".join(r)
        # 检查是否包含医院相关的关键词
        if any(keyword in row_text for keyword in HOSPITAL_TABLE_KEYWORDS):
            return True
    return False


# ========== 新增：从表格中提取应急车辆信息 ==========
def extract_vehicle_from_table(rows):
    """从表格中提取应急车辆信息"""
    emergency_driver = ""
    emergency_driver_phone = ""
    emergency_vehicle_plate = ""

    # 列分析：找出车牌、司机、电话所在的列
    ncols = max(len(r) for r in rows)
    col_plate = [0] * ncols
    col_driver = [0] * ncols
    col_phone = [0] * ncols

    for r in rows:
        for j, c in enumerate(r):
            cell_text = c.lower()
            if any(keyword in cell_text for keyword in ["车牌", "车牌号", "车牌号码", "车辆"]):
                col_plate[j] += 1
            if any(keyword in cell_text for keyword in
                   ["司机", "驾驶员", "姓名", "司机姓名", "施工项目部车辆管理负责人"]):
                col_driver[j] += 1
            if any(keyword in cell_text for keyword in ["电话", "联系电话", "手机", "应急车辆司机名称及联系方式"]):
                col_phone[j] += 1

    # 确定各信息所在的列
    plate_col = col_plate.index(max(col_plate)) if max(col_plate) > 0 else None
    driver_col = col_driver.index(max(col_driver)) if max(col_driver) > 0 else None
    phone_col = col_phone.index(max(col_phone)) if max(col_phone) > 0 else None

    # 遍历行提取信息
    for r in rows:
        # 车牌号提取
        if plate_col is not None and plate_col < len(r):
            plate_text = r[plate_col]
            plate_match = re.search(
                r"([京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领A-Z]{1}[A-Z]{1}[A-Z0-9]{4}[A-Z0-9挂学警港澳]{1})",
                plate_text)
            if plate_match and not emergency_vehicle_plate:
                emergency_vehicle_plate = plate_match.group(1)

                # 司机姓名提取 - 改进逻辑
                if driver_col is not None and driver_col < len(r):
                    driver_text = r[driver_col]
                    # 先尝试提取中文姓名
                    driver_match = re.search(r"([一-龥·]{2,8})", driver_text)
                    if driver_match:
                        candidate_name = driver_match.group(1)
                        # 使用更宽松的姓名判断
                        if len(candidate_name) >= 2 and candidate_name[0] in SURNAMES:
                            if not emergency_driver:
                                emergency_driver = candidate_name
                                print(f"找到司机姓名: {emergency_driver}")  # 调试信息

                # 如果司机列没找到，尝试在整个行中寻找姓名
                if not emergency_driver:
                    for j, cell in enumerate(r):
                        if j == plate_col:  # 跳过车牌列
                            continue
                        driver_match = re.search(r"([一-龥·]{2,8})", cell)
                        if driver_match:
                            candidate_name = driver_match.group(1)
                            if len(candidate_name) >= 2 and candidate_name[0] in SURNAMES:
                                if not emergency_driver:
                                    emergency_driver = candidate_name
                                    print(f"从其他列找到司机姓名: {emergency_driver}")

        # 联系电话提取
        if phone_col is not None and phone_col < len(r):
            phone_text = r[phone_col]
            phone_match = PHONE_FLEX.search(phone_text)
            if phone_match and not emergency_driver_phone:
                emergency_driver_phone = phone_match.group(0)

    return emergency_driver, emergency_driver_phone, emergency_vehicle_plate


# ========== 新增：从表格中提取医院信息 ==========
def extract_hospital_from_table(rows):
    """从表格中提取医院信息"""
    hospitals = []

    # 列分析：找出医院名称和电话所在的列
    ncols = max(len(r) for r in rows)
    col_hospital_name = [0] * ncols
    col_hospital_phone = [0] * ncols

    for r in rows:
        for j, c in enumerate(r):
            cell_text = c.lower()
            # 医院名称列判断
            if any(keyword in cell_text for keyword in ["医院", "医院名称", "医疗机构", "急救医院", "定点医院"]):
                col_hospital_name[j] += 1
            # 医院电话列判断
            if any(keyword in cell_text for keyword in ["电话", "联系电话", "联系方式", "急救电话"]):
                col_hospital_phone[j] += 1

    # 确定各信息所在的列
    name_col = col_hospital_name.index(max(col_hospital_name)) if max(col_hospital_name) > 0 else None
    phone_col = col_hospital_phone.index(max(col_hospital_phone)) if max(col_hospital_phone) > 0 else None

    # 遍历行提取医院信息
    for r in rows:
        hospital_name = ""
        hospital_phone = ""

        # 提取医院名称
        if name_col is not None and name_col < len(r):
            name_text = r[name_col]
            # 使用正则匹配医院名称（包含"医院"的中文字符串）
            name_match = re.search(r"([一-龥]+医院)", name_text)
            if name_match:
                hospital_name = name_match.group(1)

        # 如果名称列没找到，尝试在整个行中寻找医院名称
        if not hospital_name:
            for j, cell in enumerate(r):
                name_match = re.search(r"([一-龥]+医院)", cell)
                if name_match:
                    hospital_name = name_match.group(1)
                    break

        # 提取医院电话
        if phone_col is not None and phone_col < len(r):
            phone_text = r[phone_col]
            phone_match = PHONE_FLEX.search(phone_text)
            if phone_match:
                hospital_phone = phone_match.group(0)

        # 如果电话列没找到，尝试在整个行中寻找电话号码
        if not hospital_phone:
            for j, cell in enumerate(r):
                if j == name_col:  # 跳过名称列
                    continue
                phone_match = PHONE_FLEX.search(cell)
                if phone_match:
                    hospital_phone = phone_match.group(0)
                    break

        # 如果找到了医院名称，添加到结果中
        if hospital_name:
            # 检查是否已存在相同的医院信息，避免重复添加
            is_duplicate = False
            for h in hospitals:
                if h[0] == hospital_name or (hospital_phone and h[1] == hospital_phone):
                    is_duplicate = True
                    break

            if not is_duplicate:
                hospitals.append([hospital_name, hospital_phone])

    return hospitals


# ========== 段落兜底 ==========
def parse_paragraph_fallback(blocks, prefer_last_leader=False):
    """
    段落兜底（表格抓不到时才启用）：
      - 识别更多别名：组长/总指挥/指挥长/现场总指挥/项目负责人/项目经理；副组长/副总指挥/副指挥长/项目副经理/副项目经理等
      - 支持"角色在前"或"姓名(角色)"两种写法；允许"角色在一段、姓名在下一段"的情况（pending 继承）
      - 默认"第一个项目经理"为组长（若 prefer_last_leader=True 则取最后一个）
      - 其他岗位（安全专责/总监/监理工程师/安全员/技术/质检/材料等）一律当组员
    """
    leader = "";
    vice = "";
    members = [];
    phones = {};
    emergency = {}
    emergency_driver = ""
    emergency_driver_phone = ""
    emergency_vehicle_plate = ""
    hospitals = []

    LEADER_KEYS = ("组长", "总指挥", "指挥长", "现场总指挥", "应急领导小组组长", "项目负责人", "项目经理")
    VICE_KEYS = ("副组长", "副总指挥", "副指挥长", "副现场总指挥", "项目副经理", "副项目经理", "副负责人")
    MEMBER_KEYS = ("成员", "组员", "安全专责", "安全员", "安全监理工程师", "监理工程师", "总监",
                   "安全总监", "技术员", "技术负责人", "质检员", "材料员", "采购员", "仓库管理员", "驾驶员")
    ALL_KEYS = LEADER_KEYS + VICE_KEYS + MEMBER_KEYS

    rx_role_first = re.compile(rf'(?P<role>{"|".join(map(re.escape, ALL_KEYS))})[：:\-]\s*(?P<tail>.+)')
    rx_name_first = re.compile(
        rf'(?P<name>[一-龥·]{{2,8}}).*?(?:（(?P<role>{"|".join(map(re.escape, ALL_KEYS))})）|\((?P=role)\))')

    def _c(s):
        return re.sub(r'\s+', '', s or '')

    # 应急号码先扫一遍
    for blk in blocks:
        if blk["type"] != "p": continue
        raw = blk["text"]
        for lab in ("火警", "匪警", "急救", "交通急救", "气象", "森林消防"):
            m = re.search(lab + r"[：:\s]\s*(\d{3,6})", raw)
            if m: emergency[lab] = m.group(1)

    pending_role = None
    for blk in blocks:
        if blk["type"] != "p": continue
        raw = blk["text"]
        s = _c(raw)

        role = None;
        names = [];
        phone = None
        # 1) 角色在前
        m = rx_role_first.search(raw) or rx_role_first.search(s)
        if m:
            role = m.group("role")
            tail = m.group("tail")
            names = [n for n in re.findall(r"[一-龥·]{2,8}", _c(tail)) if is_name(n)]
            pm = PHONE_FLEX.search(tail) or PHONE_FLEX.search(raw)
            if pm: phone = pm.group(0)
            pending_role = role if not names else None
        else:
            # 2) 姓名在前（括号标注角色）
            m2 = rx_name_first.search(raw) or rx_name_first.search(s)
            if m2:
                role = m2.group("role")
                names = [n for n in re.findall(r"[一-龥·]{2,8}", _c(m2.group(0))) if is_name(n)]
                pm = PHONE_FLEX.search(raw)
                if pm: phone = pm.group(0)
                pending_role = None
            elif pending_role:
                # 3) 上一段有角色，本段"姓名 手机"
                names = [n for n in re.findall(r"[一-龥·]{2,8}", _c(raw)) if is_name(n)]
                pm = PHONE_FLEX.search(raw)
                if pm: phone = pm.group(0)
                role = pending_role
                pending_role = None

        if not role or not names or not phone:
            continue

        # 分类
        def put_leader(n):
            nonlocal leader
            if not leader or prefer_last_leader:
                leader = n

        def put_vice(n):
            nonlocal vice
            if not vice:
                vice = n

        def put_member(n):
            if n not in (leader, vice) and n not in members:
                members.append(n)

        if role in LEADER_KEYS:
            # 增加逻辑：已有领导且prefer_last_leader为False时，后续的项目经理放入组员队列
            if leader and not prefer_last_leader:
                put_member(names[0])
                if phone: phones.setdefault(names[0], phone)
            else:
                put_leader(names[0])
                if phone: phones.setdefault(leader, phone)
        elif role in VICE_KEYS:
            put_vice(names[0])
            if phone: phones.setdefault(vice, phone)
        else:
            for n in names:
                put_member(n)
                if phone: phones.setdefault(n, phone)

    # 遍历所有段落，专门提取应急车辆及司机信息
    for blk in blocks:
        if blk["type"] != "p": continue
        raw = blk["text"]

        emergency_driver, emergency_driver_phone, emergency_vehicle_plate, hospitals = get_emergency_data(raw)

    # 修改返回值，添加应急司机信息
    return {"leader": leader, "vice": vice, "members": members,
            "phones": phones, "emergency": emergency,
            "emergency_driver": emergency_driver,
            "emergency_driver_phone": emergency_driver_phone,
            "emergency_vehicle_plate": emergency_vehicle_plate,
            "hospitals": hospitals}


def get_emergency_data(raw):
    emergency_driver = ""
    emergency_driver_phone = ""
    emergency_vehicle_plate = ""
    hospitals = []

    hospital_matches = re.finditer(r"(\S+医院).*?(\d{3,4}-\d{7,8})", raw)
    for match in hospital_matches:
        hospital_name = match.group(1).strip()
        hospital_phone = match.group(2).strip()

        # 确保医院名称有效（至少包含"医院"和一个汉字）
        if hospital_name and "医院" in hospital_name and any(
                '\u4e00' <= char <= '\u9fff' for char in hospital_name):
            # 检查是否已存在相同的医院信息，避免重复添加
            is_duplicate = False
            for h in hospitals:
                if h[0] == hospital_name or h[1] == hospital_phone:
                    is_duplicate = True
                    break

            if not is_duplicate:
                hospitals.append([hospital_name, hospital_phone])
    license_plate_match = re.search(
        r"(?:应急车辆车牌|车牌号码|车牌号|应急车辆)[：:]\s*([京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领A-Z]{1}[A-Z]{1}[A-Z0-9]{4}[A-Z0-9挂学警港澳]{1})",
        raw)
    if license_plate_match:
        emergency_vehicle_plate = license_plate_match.group(1)
    driver_match = re.search(r"(?:应急司机姓名|司机姓名|驾驶员|施工项目部车辆管理负责人)[：:]\s*([一-龥·]{2,8})", raw)
    if driver_match:
        emergency_driver = driver_match.group(1)
    driver_phone_match = re.search(
        r"(?:应急司机联系电话|司机联系电话|驾驶员电话|司机电话)[：:]\s*((?:\+?86[- ]?)?(?:1[3-9]\d{9}|0\d{2,3}-?\d{7,8}|(?<!\d)\d{7,12}(?!\d)))",
        raw)
    if driver_phone_match:
        emergency_driver_phone = driver_phone_match.group(1)
    return emergency_driver, emergency_driver_phone, emergency_vehicle_plate, hospitals


# ========== 主提取（表格优先） ==========
def extract_from_docx(docx_path, vice_mode="drop_rest", max_members=10, prefer_last_leader=False):
    blocks = list(iter_docx_blocks(docx_path))

    cand = {"leader": {}, "vice": {}, "members_core": {}, "members_other": {}, "phones": {}}

    def bump(bucket, name, score):
        if is_name(name):
            bucket[name] = bucket.get(name, 0) + score

    emergency_driver = ""
    emergency_driver_phone = ""
    emergency_vehicle_plate = ""
    hospitals = []

    # 先表格
    for blk in blocks:
        if blk["type"] != "tbl":
            continue
        rows = blk["rows"]

        # 判断是否为应急车辆配置表
        if looks_vehicle_table(rows):
            driver, driver_phone, plate = extract_vehicle_from_table(rows)
            if driver and not emergency_driver:
                emergency_driver = driver
            if driver_phone and not emergency_driver_phone:
                emergency_driver_phone = driver_phone
            if plate and not emergency_vehicle_plate:
                emergency_vehicle_plate = plate

        # 判断是否为医院信息表
        if looks_hospital_table(rows):
            table_hospitals = extract_hospital_from_table(rows)
            if table_hospitals and not hospitals:
                hospitals = table_hospitals

        if not looks_people_table_fuzzy(rows):
            # 粗略兜底：首列多为"组长/副组长/成员"，且出现姓名+电话也当作人员表
            role_col_like = any(len(r) > 0 and any(w in r[0] for w in ROLE_WORDS) for r in rows[:6])
            has_name = any(NAME_TOKEN.search(_norm(c or "")) for r in rows for c in r)
            has_phone = any(PHONE_STRICT.search(c or "") or PHONE_FLEX.search(c or "") for r in rows for c in r)
            if not (role_col_like and has_name and has_phone):
                continue

        # 列打分：哪个列最像 角色/姓名/电话
        ncols = max(len(r) for r in rows)
        col_role = [0] * ncols;
        col_name = [0] * ncols;
        col_phone = [0] * ncols
        for r in rows:
            for j, c in enumerate(r):
                if any(w in c for w in ROLE_WORDS): col_role[j] += 1
                if NAME_TOKEN.search(_norm(c or "")): col_name[j] += 1
                if PHONE_STRICT.search(c or "") or PHONE_FLEX.search(c or ""): col_phone[j] += 1
        role_col = col_role.index(max(col_role)) if max(col_role) > 0 else 0
        name_col = col_name.index(max(col_name)) if max(col_name) > 0 else None
        phone_col = col_phone.index(max(col_phone)) if max(col_phone) > 0 else None

        role_fill = ""
        for r in rows:
            # 调用get_emergency_data方法获取应急数据
            for raw in r:
                if raw:
                    try:
                        emergency_driver, emergency_driver_phone, emergency_vehicle_plate, hospitals = get_emergency_data(
                            raw)
                    except Exception as e:
                        # 忽略可能的错误，继续处理下一列
                        print(f"Error processing emergency data: {e}")

            # 角色
            role_text = ""
            for c in r:
                if any(w in c for w in ROLE_WORDS):
                    role_text = c;
                    break
            if not _norm(role_text) and role_col < len(r) and _norm(r[role_col]):
                role_text = r[role_col]
            role_text = role_text if _norm(role_text) else role_fill
            if _norm(role_text): role_fill = role_text
            nrole = _norm(role_text)

            # 姓名（跳过角色列）
            name = None
            if name_col is not None and name_col < len(r):
                m = NAME_TOKEN.search(_norm(r[name_col] or ""))
                if m and is_name(m.group(0)): name = m.group(0)
            if not name:
                for j, c in enumerate(r):
                    if j == role_col: continue
                    m = NAME_TOKEN.search(_norm(c or ""))
                    if m and is_name(m.group(0)): name = m.group(0); break

            # 电话
            phone = None
            if phone_col is not None and phone_col < len(r):
                m = PHONE_STRICT.search(r[phone_col] or "") or PHONE_FLEX.search(r[phone_col] or "")
                if m: phone = m.group(0)
            if not phone:
                for j, c in enumerate(r):
                    if j == role_col: continue
                    m = PHONE_STRICT.search(c or "") or PHONE_FLEX.search(c or "")
                    if m: phone = m.group(0); break

            if not name:
                continue

            # 分类：成员块优先
            if "组长" in nrole and "副组长" not in nrole:
                bump(cand["leader"], name, 5)
                if phone: cand["phones"].setdefault(name, phone)
            elif "副组长" in nrole or ("副" in nrole and "总指挥" in nrole):
                bump(cand["vice"], name, 5)
                if phone: cand["phones"].setdefault(name, phone)
            elif ("成员" in nrole) or ("组员" in nrole):
                bump(cand["members_core"], name, 4)
                if phone: cand["phones"].setdefault(name, phone)
            else:
                bump(cand["members_other"], name, 4)
                if phone: cand["phones"].setdefault(name, phone)

    fb = parse_paragraph_fallback(blocks, prefer_last_leader=prefer_last_leader)
    # 若表格完全没抓到人员，再走段落兜底
    if not (cand["leader"] or cand["vice"] or cand["members_core"] or cand["members_other"]):
        if fb["leader"]:
            cand["leader"][fb["leader"]] = 3
        if fb["vice"]:
            cand["vice"][fb["vice"]] = 3
        for n in fb["members"]:
            cand["members_core"][n] = cand["members_core"].get(n, 0) + 2
        for n, ph in fb["phones"].items():
            cand["phones"].setdefault(n, ph)
        extras_emergency = fb["emergency"]
    else:
        extras_emergency = {}

    # 获取应急司机信息
    if not emergency_driver:
        emergency_driver = fb.get("emergency_driver", "")
    if not emergency_driver_phone:
        emergency_driver_phone = fb.get("emergency_driver_phone", "")
    if not emergency_vehicle_plate:
        emergency_vehicle_plate = fb.get("emergency_vehicle_plate", "")
    # 合并医院信息：优先表格提取的，其次段落提取的
    if not hospitals:
        hospitals = fb.get("hospitals", [])

    # 汇总
    def _sort_bucket(d):
        return [k for k, _ in sorted(d.items(), key=lambda kv: -kv[1])]

    leader = _sort_bucket(cand["leader"])[0] if cand["leader"] else ""
    v_sorted = _sort_bucket(cand["vice"])
    vice_first = v_sorted[0] if v_sorted else ""
    vice_second = v_sorted[1] if v_sorted else ""

    core = _sort_bucket(cand["members_core"])
    other = _sort_bucket(cand["members_other"])

    extra_vice = v_sorted[1:] if len(v_sorted) > 1 else []
    if vice_mode == "demote_rest":
        other = extra_vice + other
    elif vice_mode == "drop_rest":
        extra_vice = []
    # keep_all：不动

    memb_sorted = core + other
    seen = set();
    members = []
    for n in memb_sorted:
        if n and n not in seen and n not in (leader, vice_first):
            seen.add(n);
            members.append(n)

    mapping = {"组长": leader, "副组长1": vice_first, "副组长2": vice_second, "应急司机姓名": emergency_driver,
               "应急车辆车牌": emergency_vehicle_plate}
    for i in range(1, max_members + 1):
        mapping[f"组员{i}"] = members[i - 1] if i - 1 < len(members) else ""

    phones = {}
    if mapping["组长"]:
        phones["组长联系电话"] = cand["phones"].get(mapping["组长"], "")
    if mapping["副组长1"]:
        phones["副组长1联系电话"] = cand["phones"].get(mapping["副组长1"], "")
    if mapping["副组长2"]:
        phones["副组长2联系电话"] = cand["phones"].get(mapping["副组长2"], "")
    if mapping["应急司机姓名"]:
        phones["应急司机联系电话"] = emergency_driver_phone

    for i in range(1, max_members + 1):
        nm = mapping[f"组员{i}"]
        phones[f"组员{i}联系电话"] = cand["phones"].get(nm, "") if nm else ""

    # 从hospitals中任选一个医院信息（选择第一个）
    if hospitals and isinstance(hospitals, list) and len(hospitals) > 0:
        # 取第一个医院信息，格式为[医院名称, 医院电话]
        selected_hospital = hospitals[0]
        # 将医院名称放入mapping
        mapping["医院名称"] = selected_hospital[0] if len(selected_hospital) > 0 else ""
        # 将医院电话放入phones
        phones["医院联系电话"] = selected_hospital[1] if len(selected_hospital) > 1 else ""

    # 修改返回值，添加应急司机信息到extras中
    return {"file": os.path.basename(docx_path),
            "mapping": mapping,
            "phones": phones,
            "raw": cand,
            "extras": {"emergency_numbers": extras_emergency, "应急车辆车牌": emergency_vehicle_plate,
                       "hospitals": hospitals}}


# ========== 目录批量与 CLI ==========
def run(input_dir, max_members=10, vice_mode="drop_rest", prefer_last_leader=False):
    files = [fn for fn in os.listdir(input_dir) if fn.lower().endswith(".docx")]
    files.sort()
    results = []
    for fn in files:
        fp = os.path.join(input_dir, fn)
        try:
            results.append(extract_from_docx(fp, vice_mode=vice_mode, max_members=max_members,
                                             prefer_last_leader=prefer_last_leader))
        except Exception as e:
            results.append({"file": fn, "error": str(e)})
    return results


if __name__ == "__main__":
    # folder = sys.argv[1] if len(sys.argv) > 1 else "."
    folder = r"E:\company\code\sk_backend\app\static\青豫线\现场应急处置"
    # folder = r"E:\company\code\sk_backend\app\static\新版跨输电线路\现场应急管理方案"
    vice_mode = "drop_rest"  # 只取第一个副组长，其它自动并入组员
    results = []
    # 业务规则：如同名传了多份，以第一份为准 —— 直接按文件名排序保证稳定性
    # 按文件名排序并排除临时文件
    files = [fn for fn in sorted(os.listdir(folder))
             if fn.lower().endswith(".docx") and not fn.startswith("~$")]
    for fn in files:
        path = os.path.join(folder, fn)
        try:
            out = extract_from_docx(path, vice_mode=vice_mode)
            results.append({"file": fn, **out})
        except Exception as e:
            results.append({"file": fn, "error": str(e)})
    print(json.dumps(results, ensure_ascii=False, indent=2))