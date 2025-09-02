
import functools

# 标记废弃方法
def deprecated(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        print(
            f"{func.__name__} is deprecated and will be removed in a future version."
        )
        return func(*args, **kwargs)
    return wrapper