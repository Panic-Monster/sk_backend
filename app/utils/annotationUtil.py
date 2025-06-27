from functools import wraps
from typing import Any, Callable, Dict, List, Tuple

def my_fn_conf(result_name: str = None, *param_names: tuple[str]):
    """
    自定义测试注解
    :param param_name: 参数名称
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)
        wrapper._test_annotation = True
        wrapper._result_name = result_name
        wrapper._param_names = param_names
        return wrapper
    return decorator

def get_my_fn_config(module_name: str) -> List[Tuple[str, Dict[str, Any]]]:
    """
    获取指定模块中所有被test_annotation注解的函数信息
    :param module_name: 模块名称
    :return: 包含函数名和参数信息的列表
    """
    import importlib
    import inspect
    
    module = importlib.import_module(module_name)
    
    for name, obj in inspect.getmembers(module):
        if inspect.isfunction(obj) and hasattr(obj, '_test_annotation'):
            # 获取函数参数信息
            data = []
            sig = inspect.signature(obj)
            for param in sig.parameters.items():
                result_name = getattr(obj, "_result_name", None)
                param_names = getattr(obj, "_param_names", ())
                data.append((result_name, name, param_names))
    
    return data