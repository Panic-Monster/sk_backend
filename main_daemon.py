# main.py
# 进程守护启动
from app import create_flask_app
import multiprocessing
import time
import signal
import logging
import argparse

# 配置日志
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# 使用 argparse 解析命令行参数
parser = argparse.ArgumentParser(description="Run a Flask web server")
parser.add_argument('--host', type=str, default='127.0.0.1', help='The host to run the server on')
parser.add_argument('--port', type=int, default=5000, help='The port to run the server on')
parser.add_argument('--debug', action='store_true', help='Run in debug mode')

# 解析命令行参数
args = parser.parse_args()

# 子进程运行Flask应用
def run_flask_app():
    app = create_flask_app()
    app.run(debug=args.debug, host='0.0.0.0', port=args.port)

# 守护进程监控子进程
def monitor_child_process(child_process):
    while True:
        if not child_process.is_alive():
            # logging.warning("Child process died, restarting...")
            print("Child process died, restarting...")
            child_process = multiprocessing.Process(target=run_flask_app)
            child_process.start()
        time.sleep(1)  # 每隔1秒检查一次子进程状态

# 信号处理函数
def signal_handler(signum, frame):
    # logging.info(f"Received signal {signum}, stopping child process...")
    print(f"Received signal {signum}, stopping child process...")
    child_process.terminate()
    child_process.join()
    # logging.info("Child process stopped.")
    print("Child process stopped.")
    exit(0)

# 主进程
def main():
    global child_process

    # 创建子进程运行Flask应用
    child_process = multiprocessing.Process(target=run_flask_app)
    child_process.start()

    # 注册信号处理函数
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # 启动守护进程监控子进程
    monitor_child_process(child_process)

if __name__ == "__main__":
    main()

