from app import create_app
from app.extensions.process_pool_extension import init_process_pool_extension

if __name__ == '__main__':
    app = create_app()
    # 初始化资源池
    init_process_pool_extension(
        app,
        lambda: app.run(host='0.0.0.0', port=app.config.get('PORT'), debug=app.config.get('DEBUG'), use_reloader=False)
    )