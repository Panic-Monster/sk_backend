import re
from bs4 import BeautifulSoup

def segment_html(html_content):
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # 遍历所有标签
    # del_attrs = ['style', 'border']
    # for tag in soup.find_all(True):  # True 表示所有标签
    #     for attr in del_attrs:
    #         if attr in tag.attrs:
    #             del tag[attr]  # 删除 style 属性
    #     # 遍历子节点
    #     for child in list(tag.children):
    #         if child.name is None and child.strip() == '':
    #             child.extract()  # 删除空白文本节点
    
    # # 遍历所有文本节点
    # for text in soup.find_all(text=True):
    #     if text.parent.name not in ['script', 'style']:  # 忽略 script 和 style 中的文本
    #         # 删除前后空格
    #         stripped = text.strip()
    #         # 删除多余空白字符
    #         stripped = re.sub(r'(?:\s|&nbsp;?)+', ' ', stripped)
    #         if stripped:
    #             text.replace_with(stripped)

    # 获取 body 标签下的所有直接子节点
    body = soup.find('body')
    if body:
        # recursive=False 表示只取直接子节点
        res = [str(a) for a in body.find_all(recursive=False)]
        return res

    # 遍历 body 的所有直接子节点
    res = [str(a) for a in soup.find_all(recursive=False)]
    return res

def segment_text(text):
    """
    将文本分段处理：
    - 如果是HTML，按照根标签进行分段（排除html和body标签）
    - 如果是普通文本，按照标点符号 ，。,.!;；进行分段
    
    参数:
        text (str): 输入的文本内容
        
    返回:
        list: 分段后的文本列表
    """
    # 检查是否是HTML（通过检查是否包含HTML标签）
    if re.search(r'<[^>]+>', text):
        try:
            return segment_html(text)
        except Exception as e:
            print(f"HTML解析错误，将按普通文本处理: {e}")
            # HTML解析失败，回退到普通文本处理
            return segment_plain_text(text)
    else:
        return segment_plain_text(text)

def segment_plain_text(text):
    """
    普通文本分段处理，按照标点符号 ，。,.!;；进行分段
    
    参数:
        text (str): 输入的文本内容
        
    返回:
        list: 分段后的文本列表
    """
    # 使用正则表达式按标点符号分割
    segments = re.split(r'([，。,.!;；])', text)
    
    # 合并分割后的片段和标点符号
    result = []
    current_segment = ""
    for i, seg in enumerate(segments):
        if seg in '，。,.!;；':
            if current_segment:
                result.append(current_segment + seg)
                current_segment = ""
        else:
            if seg.strip():
                current_segment += seg
    
    # 添加最后一个未完成的段落（如果有）
    if current_segment:
        result.append(current_segment)
    
    # 过滤空段落
    return [seg.strip() for seg in result if seg.strip()]

def del_element(html_content: str):
    # 删除属性
    html_content = re.sub(r'\s*(?:style|border)\s*=\s*(["\']).*?\1', '', html_content)
    
    # 删除标签
    html_content = re.sub(r'</?(?:(?!table|tr|td|th)[^>])*>', '', html_content)
    
    # 删除空格：使用负向预查删除非标签空白字符（保留标签属性内的空格）    
    pattern = re.compile(r'''
        (?<!\w)          # 负向回顾，确保前面不是单词字符
        (?:\s|\r|\n|\t|&nbsp;|&ensp;)+              # 匹配空白字符
        (?![^<>]*>)      # 负向预查，确保后面没有>（即不在标签内）
    ''', re.VERBOSE)
    html_content = pattern.sub('', html_content)
    
    return html_content
