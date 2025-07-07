mkdir -p /home/nsc/sk_backend/configs
mkdir -p /home/nsc/sk_backend/static
将 configs.zip 和 static.zip 移动到对应文件夹下解压

测试环境启动：docker run -it --name sk_backend -p 5000:5000 -v /home/nsc/sk_backend/static:/app/app/static -v /home/nsc/sk_backend/configs:/app/configs -e FLASK_DEBUG=test sk_backend
正式环境启动：docker run -it --name sk_backend -p 5000:5000 -v /home/nsc/sk_backend/static:/app/app/static -v /home/nsc/sk_backend/configs:/app/configs -e FLASK_DEBUG=test sk_backend
小马本地启动：docker run -it --name sk_backend -p 5000:5000 -v C:/Users/Administrator/Desktop/sk_backend/app/static:/app/app/static -v C:/Users/Administrator/Desktop/sk_backend/configs:/app/configs -e FLASK_DEBUG=dev sk_backend

重启：
docker restart sk_backend

停止：
docker stop sk_backend

数据库创建缺少的表:
1. 启动docker容器
2. docker exec sk_backend flask init-db
