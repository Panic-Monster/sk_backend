import ast
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
import builtins

from app.utils.baseUtil import bimports, bpath

# 定义全局和局部作用域
fn_scope = bimports(bpath('app/utils/drawings.py'), bpath('app/utils/newmath.py'))

# 定义一个任务类
class Task:
    def __init__(self, func: int | float | str, astType = 'Constant', args=(), data={}):
        self.func = func
        self.astType = astType
        self.args = args
        self.result = None
        self.data = data

    def execute(self, *args):
        try:
            # 如果 args 为空，则使用 self.args
            if not args:
                args = self.args
            if self.astType == 'Constant':
                self.result = self.func
            elif self.astType == 'Call':
                fn = None
                if self.func in fn_scope:
                    fn = fn_scope[self.func]
                elif hasattr(builtins, self.func):
                    fn = getattr(builtins, self.func)
                else:
                    raise Exception(f'{self.func} is not defined function')
                # 如果参数是 Task 对象，则取其结果
                resolved_args = [arg.result if isinstance(arg, Task) else arg for arg in args]

                if self.func == 'inference_based_on_history':
                    self.result = fn(*resolved_args, self.data)
                else:
                    self.result = fn(*resolved_args)
            else:
                raise Exception(f'{self.astType} is not defined astType')
        except Exception as e:
            print(e)
        return self.result


# 解析表达式并构建任务依赖图
def parse_expression(expression):
    try:
        if isinstance(expression, str):
            expression = re.sub('\s+', '', expression)
            # expression = expression.replace(' ', '')
            tree = ast.parse(expression, mode='eval')
            return tree.body
    except Exception as e:
        print(e)
    return None


# 递归构建任务依赖图
def build_task_graph(node, data: dict):
    if node is None:
        return None
    if isinstance(node, ast.Call):  # 如果是函数调用
        function_name = ast.unparse(node.func)

        # try:
        #     if function_name in fn_scope:
        #         # 递归构建参数任务
        #         arg_tasks = [build_task_graph(arg, data) for arg in node.args]
        #         if function_name == 'inference_based_on_history':
        #             return Task(function_name, 'Call', arg_tasks, data)
        #         else:
        #             return Task(function_name, 'Call', arg_tasks)
        #     elif hasattr(builtins, function_name):
        #         # 递归构建参数任务
        #         arg_tasks = [build_task_graph(arg, data) for arg in node.args]
        #         return Task(function_name, 'Call', arg_tasks)
        #     else:
        #         # raise ValueError(f"Unknown function: {function_name}")
        #         print(f"Unknown function: {function_name}")
        # except Exception as e:
        #     # raise e
        #     print(e)
        arg_tasks = [build_task_graph(arg, data) for arg in node.args]
        if function_name == 'inference_based_on_history':
            return Task(function_name, 'Call', arg_tasks, data)
        else:
            return Task(function_name, 'Call', arg_tasks)
    elif isinstance(node, ast.BinOp):  # 如果是二元运算（如加法）
        left_task = build_task_graph(node.left, data)
        right_task = build_task_graph(node.right, data)
        if isinstance(node.op, ast.Add):  # 如果是加法
            return Task('Add', 'Call', [left_task, right_task])
        elif isinstance(node.op, ast.Sub):  # 如果是减法
            return Task('Sub', 'Call', [left_task, right_task])
        elif isinstance(node.op, ast.Mult):  # 如果是乘法
            return Task('Mult', 'Call', [left_task, right_task])
        elif isinstance(node.op, ast.Div):  # 如果是除法
            return Task('Div', 'Call', [left_task, right_task])
        else:
            raise ValueError(f"Unsupported operation: {type(node.op)}")
    elif isinstance(node, ast.Constant):  # 如果是常量
        return Task(node.value)
    elif isinstance(node, ast.Name):  # 自定义变量
        if node.id in data:
            return Task(data.get(node.id, node.id))
        else:
            return None
            # raise ValueError(f"Unknown Value: {node.id}")
    elif isinstance(node, ast.Subscript):
        value = build_task_graph(node.value, data)
        slice_value = build_task_graph(node.slice, data)
        # value = evaluate(node.value, env)
        # slice_value = evaluate(node.slice, env)
        # value[slice_value]
        return Task('Subscript', 'Call', [value, slice_value])
    elif isinstance(node, ast.Slice):
        lower = build_task_graph(node.lower, data)
        upper = build_task_graph(node.upper, data)
        # lower = evaluate(node.lower, env) if node.lower else None
        # upper = evaluate(node.upper, env) if node.upper else None
        # return slice(lower, upper)
        return Task('Slice', 'Call', [lower, upper])
    else:
        raise ValueError(f"Unsupported node type: {type(node)}")


# 执行任务依赖图
def execute_task_graph(task, executor):
    if isinstance(task.args, list) or isinstance(task.args, tuple):
        # 递归执行参数任务
        futures = []
        for arg_task in task.args:
            if isinstance(arg_task, Task):
                if arg_task.astType == 'Constant':
                    arg_task.result = arg_task.func
                else:
                    futures.append(executor.submit(execute_task_graph, arg_task, executor))
        # 等待所有参数任务完成
        for future in as_completed(futures):
            future.result()  # 确保任务完成
    # 执行当前任务
    return task.execute()

def worker(task_tuple: dict, executor):
    origin_key, task = task_tuple
    result = execute_task_graph(task, executor)
    return origin_key, result


def process_tasks(task_tuples):
    """
        子进程执行的任务函数。
        动态创建线程池，限制线程数为 3，并执行任务。
        """
    results = []
    # print('task_list = ', task_list)
    with ThreadPoolExecutor(max_workers=6) as executor:  # 限制线程数为 3
        # 提交任务到线程池
        futures = {executor.submit(worker, task_tuple, executor): task_tuple for task_tuple in task_tuples}
        print('features')
        # 等待所有任务完成
        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                print(f"Task {futures[future]} generated an exception: {e}")
    return results
