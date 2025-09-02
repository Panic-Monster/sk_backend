from app.utils import fmtUtil

# 一次性加载fmtUtil中的函数
_FMT_FUNCS = {
    name: func
    for name, func in vars(fmtUtil).items()
    if callable(func) and not name.startswith("_")
}

def apply_formula(formula: str, value):
    """
    生产环境：使用静态白名单执行
    公式示例: "fmt_pick(value, 'left')"
    """
    safe_globals = {"__builtins__": {}}
    safe_globals.update(_FMT_FUNCS)

    try:
        return eval(formula, safe_globals, {"value": value})
    except Exception:
        print(f"apply_formula failed: {formula}")
        return value

