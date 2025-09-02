# bench_read_files.py
import os, time, threading, statistics
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.utils.workflow_scripts import read_files_v8, read_files_v7

# === 可调参数 ===
FILE_PATH = r"templates/跨输电线/跨输电线.docx"  # 任意一个较大的 docx，本地路径更稳
N_FILES = 20          # 单请求里文件数量（可把同一文件重复 N 次）
USERS = 10            # 并发用户数（并发请求数）
RUNS = 3              # 每组重复次数，取中位数
USE_V8 = True         # True 测 v8，False 测 v7

# ==================
# 不改你的业务模块，只 import 使用


try:
    import psutil
except Exception:
    psutil = None

def make_files_list(path, n):
    # 用同一个文件重复 N 次来模拟“多文件”
    return [os.path.abspath(path)] * n

def measure_memory_peak(interval=0.1):
    """
    采样主进程 + 子进程 RSS 峰值（需要 psutil），返回 (stop_fn, get_peak_fn)
    """
    if not psutil:
        return (lambda: None, lambda: None)

    proc = psutil.Process(os.getpid())
    peak = {"rss": 0, "alive": True}

    def sampler():
        while peak["alive"]:
            try:
                rss = proc.memory_info().rss
                for c in proc.children(recursive=True):
                    try:
                        rss += c.memory_info().rss
                    except Exception:
                        pass
                if rss > peak["rss"]:
                    peak["rss"] = rss
            except Exception:
                pass
            time.sleep(interval)

    t = threading.Thread(target=sampler, daemon=True)
    t.start()

    def stop():
        peak["alive"] = False
        t.join(timeout=1)

    def get_peak():
        return peak["rss"]

    return stop, get_peak

def run_once(files, use_v8=True):
    t0 = time.perf_counter()
    if use_v8:
        _ = read_files_v8(files, progress_callback=None, opts={})
    else:
        _ = read_files_v7(files, progress_callback=None, opts={})
    return time.perf_counter() - t0

def bench_single_request(files, use_v8=True, runs=3):
    times = [run_once(files, use_v8) for _ in range(runs)]
    return {
        "runs": times,
        "p50": statistics.median(times),
        "p95": sorted(times)[max(0, int(0.95 * (len(times)-1)))],
    }

def bench_concurrent(files, users=10, use_v8=True):
    """
    同时发起 users 个请求，统计总耗时与单请求耗时分布。
    """
    stop, get_peak = measure_memory_peak()
    t0 = time.perf_counter()
    latencies = []
    with ThreadPoolExecutor(max_workers=users) as ex:
        futs = [ex.submit(run_once, files, use_v8) for _ in range(users)]
        for f in as_completed(futs):
            latencies.append(f.result())
    total = time.perf_counter() - t0
    stop()
    peak = get_peak() if get_peak else None
    return {
        "total_wall": total,
        "latencies": latencies,
        "p50": statistics.median(latencies),
        "p95": sorted(latencies)[max(0, int(0.95 * (len(latencies)-1)))],
        "throughput_rps": users / total if total > 0 else None,
        "peak_rss_mb": round(peak / (1024**2), 1) if peak else None,
    }

def pretty(title, res):
    print(f"\n=== {title} ===")
    for k, v in res.items():
        if isinstance(v, float):
            print(f"{k}: {v:.3f}")
        else:
            print(f"{k}: {v}")

def bench_read_file():
    files = make_files_list(FILE_PATH, N_FILES)
    print(f"模式: {'v8(全局池+落盘路径)' if USE_V8 else 'v7(每请求多进程+BytesIO)'}")
    print(f"文件: {FILE_PATH} × {N_FILES}, 并发用户: {USERS}, 重复: {RUNS}")

    # 单请求（多文件）基准
    single = bench_single_request(files, use_v8=USE_V8, runs=RUNS)
    pretty("单请求多文件（耗时，秒）", single)

    # 并发 users 请求基准
    conc = bench_concurrent(files, users=USERS, use_v8=USE_V8)
    pretty("并发请求（总耗时/吞吐/内存）", conc)

