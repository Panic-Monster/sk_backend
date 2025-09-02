# -*- coding: utf-8 -*-
import os, re, json, zipfile
from xml.etree import ElementTree as ET

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

# ====== 基础模式 ======
NAME_TOKEN = re.compile(r"[一-龥·]{2,8}")
PHONE_RE   = re.compile(r"(?:\+?86[- ]?)?(?:1[3-9]\d{9}|0\d{2,3}-?\d{7,8})")
ROLE_WORDS = ("组长", "副组长", "总指挥", "副总指挥", "成员", "成 员")

# 常见姓氏（含复姓的首字），用作快速过滤“像名字的词”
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
    "正壤驷公良拓跋夹谷宰父谷梁段干百里东郭南宫户"
))

NOT_NAME_HINTS = ("协助", "负责", "开展", "组织", "通知", "报告", "启动", "应急", "工作", "相关", "系统", "日常")
ROLE_STOP = set(ROLE_WORDS) | {"成员"}  # 杜绝把“成员/组长/副组长”当人名

def norm(s):  # 去除空白
    return re.sub(r"\s+", "", s or "")

def is_name(tok: str) -> bool:
    """更严格的人名判断：长度、姓氏、避开术语、避开岗位/标签等。"""
    if not tok: return False
    if tok in ROLE_STOP: return False
    if not NAME_TOKEN.fullmatch(tok): return False
    if tok[0] not in SURNAMES: return False
    if tok[0] in "在由与为把对并及或即": return False
    if len(tok) > 4 and "·" not in tok: return False
    for h in NOT_NAME_HINTS:
        if h in tok: return False
    if tok.endswith(("部","队","科","室","组","站","局","院","所","处","班","厂","司")):
        return False
    STOP = {"项目","项目部","施工","施工队","公司","单位","工程","电话","联系方式","医院",
            "急救电话","火警","交通事故","报警","报警电话","项目经理","副经理","项目总工",
            "管理员","专责","质量","信息","综合","供应","技术","人员","施工单位"}
    if tok in STOP: return False
    return True

# ====== DOCX 解析 ======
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
                yield {"type":"p","text":txt}
        elif tag.endswith("}tbl"):
            rows=[]
            for tr in el.findall(".//w:tr", NS):
                cells=[]
                for tc in tr.findall(".//w:tc", NS):
                    cells.append(_text_from_run(tc).strip())
                if any(cells):
                    rows.append(cells)
            if rows:
                yield {"type":"tbl","rows":rows}

def looks_people_table_fuzzy(rows):
    """表格级快速判断：出现角色词 + 像人名 + 电话"""
    for r in rows:
        row_text="".join(r)
        if (any(w in row_text for w in ROLE_WORDS) and
            any(NAME_TOKEN.search(norm(c or "")) for c in r) and
            any(PHONE_RE.search(c or "") for c in r)):
            return True
    return False

# ====== 主提取逻辑（表格优先 + 列检测 + 纵向继承）======

def parse_paragraph_fallback(blocks, prefer_last_leader=False):
    """
    段落兜底：
      - 匹配更多“组长/副组长/成员”别名（可按需增删）
      - 支持“角色在前：组长：张三 138…”，也支持“姓名在前：张三（组长）138…”
      - prefer_last_leader=True 时，若后文又出现新的组长，则以最后出现者为准
    """
    import re
    leader = ""; vice = ""; members = []; phones = {}; emergency = {}

    # ① 在这里按需扩展“组长/副组长/成员”的别名
    LEADER_KEYS = ("组长","总指挥","指挥长","应急领导小组组长","项目负责人","项目经理")
    VICE_KEYS   = ("副组长","副总指挥","副指挥长","项目副经理","副项目经理","副负责人")
    MEMBER_KEYS = ("成员","组员")
    ALL_KEYS    = LEADER_KEYS + VICE_KEYS + MEMBER_KEYS

    # ② 两类通用行匹配
    rx_role_first = re.compile(rf'(?P<role>{"|".join(map(re.escape, ALL_KEYS))})[：:]\s*(?P<tail>.+)')
    rx_name_first = re.compile(rf'(?P<name>[一-龥·]{{2,8}}).*?(?:（(?P<role>{"|".join(map(re.escape, ALL_KEYS))})）|\((?P=role)\))')

    PHONE_RE = re.compile(r'(?:\+?86[- ]?)?(?:1[3-9]\d{9}|0\d{2,3}-?\d{7,8})')
    def _c(s): return re.sub(r'\s+','', s or '')

    em_labels = ["火警","匪警","急救","交通急救","气象","森林消防"]

    for blk in blocks:
        if blk["type"] != "p":
            continue
        raw = blk["text"]
        s = _c(raw)

        # 应急号码（原逻辑保留）
        for lab in em_labels:
            m = re.search(lab + r"[：:\s]\s*(\d{3,6})", raw)
            if m: emergency[lab] = m.group(1)

        # —— 先尝试：角色在前
        m = rx_role_first.search(raw) or rx_role_first.search(s)
        role = None; names = []; phone = None
        if m:
            role = m.group("role")
            tail = m.group("tail")
            names = [n for n in re.findall(r"[一-龥·]{2,8}", tail) if is_name(n)]
            phm = PHONE_RE.search(raw)
            if phm: phone = phm.group(0)
        else:
            # —— 其次：姓名在前，括号里标注角色
            m2 = rx_name_first.search(raw) or rx_name_first.search(s)
            if m2:
                role = m2.group("role")
                names = [n for n in re.findall(r"[一-龥·]{2,8}", m2.group(0)) if is_name(n)]
                phm = PHONE_RE.search(raw)
                if phm: phone = phm.group(0)

        if not role or not names:
            continue
        # 分类：组长/副组长/成员
        def put_leader(n):
            nonlocal leader
            if not leader or prefer_last_leader:
                leader = n
        def put_vice(n):
            nonlocal vice
            if not vice:
                vice = n

        if role in LEADER_KEYS:
            put_leader(names[0])
            if phone: phones.setdefault(leader, phone)
        elif role in VICE_KEYS:
            put_vice(names[0])
            if phone: phones.setdefault(vice, phone)
        else:  # 成员/组员/其它岗位
            for n in names:
                if n not in (leader, vice) and n not in members:
                    members.append(n)
                    if phone: phones.setdefault(n, phone)

    return {"leader": leader, "vice": vice, "members": members, "phones": phones, "emergency": emergency}


def extract_from_docx(docx_path, vice_mode="drop_rest", max_members=10):
    cand = {"leader":{}, "vice":{}, "members_core":{}, "members_other":{}, "phones":{}}
    extras_emergency = {}

    def bump(bucket, name, score):
        if is_name(name):
            bucket[name] = bucket.get(name, 0) + score

    blocks = list(iter_docx_blocks(docx_path))
    for blk in blocks:
        if blk["type"] != "tbl":
            continue
        rows = blk["rows"]

        # 不是“人名+电话+角色”的表格就跳过，但也给一条兜底：若首列经常出现“组长/副组长/成员”，也当人表
        if not looks_people_table_fuzzy(rows):
            role_col_like = any(len(r)>0 and any(w in r[0] for w in ROLE_WORDS) for r in rows[:6])
            has_name      = any(NAME_TOKEN.search(norm(c or "")) for r in rows for c in r)
            has_phone     = any(PHONE_RE.search(c or "") for r in rows for c in r)
            if not (role_col_like and has_name and has_phone):
                continue

        # 列打分：哪个列最像“角色列/姓名列/电话列”
        ncols = max(len(r) for r in rows)
        col_name = [0]*ncols
        col_phone= [0]*ncols
        col_role = [0]*ncols
        for r in rows:
            for j,c in enumerate(r):
                if NAME_TOKEN.search(norm(c or "")): col_name[j]+=1
                if PHONE_RE.search(c or ""):       col_phone[j]+=1
                if any(w in c for w in ROLE_WORDS):col_role[j]+=1

        role_col  = col_role.index(max(col_role)) if max(col_role)>0 else 0  # 没探测到就按第一列
        name_col  = col_name.index(max(col_name)) if max(col_name)>0 else None
        phone_col = col_phone.index(max(col_phone)) if max(col_phone)>0 else None

        role_fill = ""  # 纵向合并继承

        for r in rows:
            # —— 角色：优先“本行任意单元格出现角色词”，否则用 role_col，仍空则沿用上一行（纵向继承）
            role_text = ""
            for c in r:
                if any(w in c for w in ROLE_WORDS):
                    role_text = c; break
            if not norm(role_text) and role_col < len(r) and norm(r[role_col]):
                role_text = r[role_col]
            role_text = role_text if norm(role_text) else role_fill
            if norm(role_text): role_fill = role_text
            nrole = norm(role_text)

            # —— 姓名：先看“姓名列”，找不到再在其它列里找（但**不扫描角色列**，避免把“成员/组长”当姓名）
            name = None
            def find_name_in_cell(c):
                m=NAME_TOKEN.search(norm(c))
                if m:
                    n = m.group(0)
                    if is_name(n): return n
                return None

            if name_col is not None and name_col < len(r):
                name = find_name_in_cell(r[name_col])
            if not name:
                for j,c in enumerate(r):
                    if j == role_col:  # 跳过角色列，避免“成员”等被认作姓名
                        continue
                    name = find_name_in_cell(c)
                    if name: break

            # —— 电话：先电话列，再全行（同样跳过角色列）
            phone = None
            if phone_col is not None and phone_col < len(r):
                m = PHONE_RE.search(r[phone_col])
                if m: phone = m.group(0)
            if not phone:
                for j,c in enumerate(r):
                    if j == role_col: continue
                    m = PHONE_RE.search(c)
                    if m: phone = m.group(0); break

            if not name:
                continue

            # —— 归类（严格只在“副组长块”里加副组长分；否则都进成员）
            if "组长" in nrole and "副组长" not in nrole:
                bump(cand["leader"], name, 5)
            elif "副组长" in nrole or ("副" in nrole and "总指挥" in nrole):
                bump(cand["vice"], name, 5)
            elif ("成员" in nrole) or ("组员" in nrole):
                bump(cand["members_core"], name, 4)
            else:
                bump(cand["members_other"], name, 4)

            if phone:
                cand["phones"].setdefault(name, phone)

    # —— 若表格未提取到任何人员，则启用“段落兜底”
    if not (cand["leader"] or cand["vice"] or cand["members_core"] or cand["members_other"]):
        fb = parse_paragraph_fallback(blocks)
        if fb["leader"]:
            cand["leader"][fb["leader"]] = 3
        if fb["vice"]:
            cand["vice"][fb["vice"]] = 3
        for n in fb["members"]:
            cand["members_core"][n] = cand["members_core"].get(n, 0) + 2
        for n, ph in fb["phones"].items():
            cand["phones"].setdefault(n, ph)
        extras_emergency.update(fb["emergency"])

    # —— 汇总：选 leader + 选第一位副组长；处理多副组长策略
    def _sort_bucket(d):
        return [k for k,_ in sorted(d.items(), key=lambda kv: -kv[1])]

    leader = _sort_bucket(cand["leader"])[0] if cand["leader"] else ""
    v_sorted = _sort_bucket(cand["vice"])
    vice_first = v_sorted[0] if v_sorted else ""

    core  = _sort_bucket(cand["members_core"])
    other = _sort_bucket(cand["members_other"])

    extra_vice = v_sorted[1:] if len(v_sorted) > 1 else []
    if vice_mode == "demote_rest":
        other = extra_vice + other
    elif vice_mode == "drop_rest":
        extra_vice = []
    # keep_all: 不处理

    memb_sorted = core + other
    seen = set()
    members = []
    for n in memb_sorted:
        if n and n not in seen and n not in (leader, vice_first):
            seen.add(n); members.append(n)

    mapping = {"组长": leader, "副组长": vice_first}
    for i in range(1, max_members+1):
        mapping[f"组员{i}"] = members[i-1] if i-1 < len(members) else ""

    phones = {}

    if mapping["组长"]:
        phones["组长联系电话"] = cand["phones"].get(mapping["组长"], "")
    if mapping["副组长"]:
        phones["副组长联系电话"] = cand["phones"].get(mapping["副组长"], "")
    for i in range(1, max_members+1):
        nm = mapping[f"组员{i}"]
        phones[f"组员{i}联系电话"] = cand["phones"].get(nm, "") if nm else ""

    return {"mapping": mapping, "phones": phones, "raw": cand, "extras": {"emergency_numbers": extras_emergency}}

# ====== main ======
def main():
    # folder = sys.argv[1] if len(sys.argv) > 1 else "."
    # folder = r"E:\company\code\sk_backend\app\static\青豫线\现场应急处置"
    folder = r"E:\company\code\sk_backend\app\static\新版跨输电线路\现场应急管理方案"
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

if __name__ == "__main__":
    main()
