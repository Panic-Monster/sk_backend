from pathlib import Path

from jinja2 import Template

from app.utils import fmtUtil

BASE_DIR = Path(__file__).resolve().parents[2]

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



def _cfg_get(cfg: dict, dotted: str, default=None):
    """
    同时兼容：
    1) 嵌套 dict：cfg = {"owl": {"prompts": {"dir": "..."}}}
    2) 扁平化键：   cfg = {"owl.prompts.dir": "..."}
    """
    # 先尝试“扁平化”完整键
    if dotted in cfg:
        return cfg[dotted]

    # 再尝试逐级下钻
    cur = cfg
    for k in dotted.split('.'):
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return default
    return cur

def render_prompt_from_cfg(cfg: dict, name: str, ctx: dict) -> str:
    def G(key, default=None):
        return (_cfg_get(cfg, f"owl.{key}") if _cfg_get(cfg, f"owl.{key}") is not None
                else _cfg_get(cfg, key, default))

    dir_ = G("prompts.dir", "configs/prompts")
    default_ver = G(f"prompts.{name}.default_version", "v1")
    use_ver = G(f"prompts.{name}.use_version", default_ver)

    #直接拼版本名去取文件
    tpl_file = (G(f"prompts.{name}.versions.{use_ver}"))
    if not tpl_file:
        raise KeyError(f"未找到模板版本：prompts.{name}.versions.{use_ver}")

    path = (BASE_DIR / dir_ / tpl_file).resolve()
    text = path.read_text(encoding="utf-8")
    return Template(text).render(**ctx)

