# word_reg = r'.'
# 逗号：可能为同一主语，导致属性缺失
# word_reg = r'(?:(?!\,|\.|\;|，|。|；|、|<t[dh][^>]*>[^<]*</t[dh]>\s*<t[dh][^>]*>[^<]*</t[dh]>).)'
import re

word_reg = r'(?:(?!\.|\;|。|；|、).)'
def get_disorder_reg(*args):
    reg = ''.join(rf'(?={word_reg}*{a})' for a in args) + rf'{word_reg}+'
    return reg

def get_order_reg(*args):
    reg = f'{word_reg}*?' + ''.join(rf'{a}{word_reg}*?' for a in args) + f'{word_reg}*'
    return reg

# reg_util.py
import re
from typing import Iterable, Optional, Union

# 通过指定的文件获取内容，适用于文件名固定的取值
def get_section_reg(
    start_pat: str,
    end_lookahead_pat: str,
    first_only: bool = True,
    include_start: bool = False,
    filename_regex: Optional[Union[str, Iterable[str]]] = None,  # 支持 str 或 [str, ...]
    section_name: str = "工程概况",
    drop_first_subheading: bool = True,
):
    # 统一把 filename_regex 变成一个 OR 正则
    rx = None
    if filename_regex:
        if isinstance(filename_regex, (list, tuple, set)):
            joined = "|".join(f"(?:{pat})" for pat in filename_regex)
            rx = re.compile(joined, re.I)
        elif isinstance(filename_regex, str):
            rx = re.compile(filename_regex, re.I)
        else:
            # 传进来就是 compiled pattern
            rx = filename_regex

    """
       章节级匹配：用起止锚点定位后切片（默认不包含起始标题）。
       - first_only: 命中一个文件后就不再匹配其它文件
       - include_start: 是否把起始标题一并包含进结果
       - filename_regex: 只有文件名 re.search 命中时才尝试匹配本章节
       - section_name: 存到 __sections 的键名
       - drop_first_subheading: 切出片段后，若第一行是“4.1/4.1.1 …”这类子标题，则丢掉
       """

    return {
        "__type__": "__SECTION__",
        "start": re.compile(start_pat, re.S | re.I),
        "end": re.compile(end_lookahead_pat, re.S | re.I),
        "first_only": bool(first_only),
        "include_start": bool(include_start),
        "filename_regex": rx,
        "section_name": section_name,
        "drop_first_subheading": bool(drop_first_subheading),
    }

