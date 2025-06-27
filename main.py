# main.py
import argparse

from app import create_flask_app

# 使用 argparse 解析命令行参数
parser = argparse.ArgumentParser(description="Run a Flask web server")
parser.add_argument('--host', type=str, default='127.0.0.1', help='The host to run the server on')
parser.add_argument('--port', type=int, default=5000, help='The port to run the server on')
parser.add_argument('--debug', action='store_true', help='Run in debug mode')

# 解析命令行参数
args = parser.parse_args()
args.debug = True

if __name__ == '__main__':
    app = create_flask_app()
    app.run(debug=args.debug, host='0.0.0.0', port=args.port)
