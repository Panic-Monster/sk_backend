# 按照表头获取xlsx中的参数
import logging
from pathlib import Path
import pandas as pd
from app.utils.xlsxUtil import read_xlsx, read_xlsx_v8

logger = logging.getLogger(__name__)

def get_sankua_config(filename, *row_keys):
    """
    从Excel文件中按照指定表头获取参数
    
    参数:
        file: 上传的Excel文件对象
        headers: 需要获取的表头列表
        
    返回:
        dict: 包含参数名和值的字典
    """
    current_dir = Path(__file__).parent
    # 构造同级文件的绝对路径
    file_path = current_dir / filename

    col_keys = ['参数名称','参数性质','默认值', '类型', '格式化', '提取', '推理', '计算', '绘图', '表格', '推理规则', '父文本格式']
    loop_include_keys = ['推理', '计算', '绘图', '表格']
    data = read_xlsx(file_path, col_keys = col_keys)
    data = [a for a in data if a.get('参数名称') is not None]

    logger.info(f"文件名：{filename},总参数：{len(data)}")

    if not row_keys:
        return data

    # names = set()
    # names.update(row_keys)
    # data_dict = {a.get('参数名称'): a for a in data}
    # loop_get_names(names, data_dict, loop_include_keys, row_keys)
    #
    # # 2) ★ 包含自身有“表格表达式”的行
    # self_table_nodes = {a['参数名称'] for a in data if a.get('表格')}
    # names.update(self_table_nodes)
    # # 3) ★ 包含自身有“默认值”的行，
    # self_table_nodes = {a['参数名称'] for a in data if a.get('类型') == 'default'}
    # names.update(self_table_nodes)
    #
    # # 4) ★ 包含提取有，并且类型为default的，
    # self_table_nodes = {a['参数名称'] for a in data if a.get('类型') == 'function' and a.get('提取')}
    # names.update(self_table_nodes)
    #
    # result = [a for a in data if a.get('参数名称') in names]
    return data
    
def get_sankua_tuili_db_data(*sheet_names: str):
    """
    从Excel文件中按照指定表头获取参数
    
    参数:
        file: 上传的Excel文件对象
        headers: 需要获取的表头列表
        
    返回:
        dict: 包含参数名和值的字典
    """
    current_dir = Path(__file__).parent
    # 构造同级文件的绝对路径
    sibling_file = current_dir / "sankua_tuili_data.xlsx"

    # 验证路径是否存在
    if not sibling_file.exists():
        print(f"文件不存在: {sibling_file}")
        return None
    
    # 使用pandas读取Excel文件
    df = pd.read_excel(sibling_file)
    
    # 检查是否有数据
    if df.empty:
        print(f"文件内容为空")
        return None
        
    result = {}
    for sheet_name in sheet_names:   
        try:
            # 读取指定 Sheet，header=0 表示第一行为表头
            df = pd.read_excel(sibling_file, sheet_name=sheet_name, header=0)
            
            # 处理可能的空值（默认将 NaN 替换为 None）
            df = df.where(pd.notnull(df), None)
            
            # 转换为 List[dict]，每行一个字典
            data =  df.to_dict("records")
            result[sheet_name] = data
        except Exception as e:
            pass
    return result

'''
通过content过滤 names 中包含的参数
'''
def filter_names(content, names: set[str]):
    """
    通过位置和长度精确匹配参数名
    :param content: 待分析的文本
    :return: 包含的参数名列表
    """
    # 存储找到的参数及其位置信息
    found_names = []
    
    for name in names:
        start = 0
        while True:
            # 查找参数出现的位置
            if content is None or name is None:
                print(111)
            start_index = content.find(name, start)
            if start_index == -1:
                break
            
            # 记录参数信息
            found_names.append({
                'name': name,
                'start_index': start_index,
                'end_index': start_index + len(name)
            })
            start = start_index + 1
    
    # 去重处理：移除被包含的短参数
    final_names = set()
    for i, p1 in enumerate(found_names):
        keep = True
        for j, p2 in enumerate(found_names):
            if i != j and p2['start_index'] <= p1['start_index'] and p2['end_index'] >= p1['end_index']:
                keep = False
                break
        if keep:
            final_names.add(p1['name'])
    
    return final_names

'''
循环获取参数名
'''
def loop_get_names(result: set[str], data: dict, content_keys: list[str], parent_names: set[str]):
    seen = set()  # 内部维护已处理的名称，防止重复处理

    def _loop(parents: set[str]):
        if not parents:
            return

        next_parents = set()
        data_keys = set(data.keys())

        for parent_name in parents:
            if parent_name in seen:
                continue
            seen.add(parent_name)

            item = data.get(parent_name)
            if not isinstance(item, dict):
                continue

            for content_key in content_keys:
                content = item.get(content_key)
                if not isinstance(content, str):
                    continue

                child_names = filter_names(content, data_keys)
                child_names = [name for name in child_names if name != parent_name]
                next_parents.update(child_names)

        new_names = next_parents - result
        result.update(new_names)
        _loop(new_names)

    _loop(parent_names)

if __name__ == '__main__':
    pass