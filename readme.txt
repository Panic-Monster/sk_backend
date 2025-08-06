mkdir -p /home/nsc/sk_backend/configs
mkdir -p /home/nsc/sk_backend/static
将 configs.zip 和 static.zip 移动到对应文件夹下解压

测试环境启动：docker run -it --name sk_backend -p 5000:5000 -v /home/nsc/sk_backend/static:/app/app/static -v /home/nsc/sk_backend/configs:/app/configs -e FLASK_DEBUG=test sk_backend
测试环境24启动：docker run -it --name sk_backend -p 5000:5000 -v /data/sk/sk_backend/static:/app/app/static -v /data/sk/sk_backend/configs:/app/configs -e FLASK_DEBUG=test24 sk_backend
正式环境启动：docker run -it --name sk_backend -p 5000:5000 -v /home/nsc/sk_backend/static:/app/app/static -v /home/nsc/sk_backend/configs:/app/configs -e FLASK_DEBUG=test sk_backend
小马本地启动：docker run -it --name sk_backend -p 5000:5000 -v C:/Users/Administrator/Desktop/sk_backend/app/static:/app/app/static -v C:/Users/Administrator/Desktop/sk_backend/configs:/app/configs -e FLASK_DEBUG=dev sk_backend

若依版sk_backend启动：
docker run -d \
  --name sk_backend \
  --net sk_network \
  -p 5000:5000 \
  -v /home/nsc/sk_backend/static:/app/app/static \
  -v /home/nsc/sk_backend/configs:/app/configs \
  -e FLASK_DEBUG=test \
  -e PYTHONUNBUFFERED=1 \
  -e APP_ENV=test \
  --restart=always \
  --dns 25.215.16.9 \
  --dns 25.215.16.10 \
  sk_backend:latest
msql启动：docker run -d --name sk_mysql --net sk_network -e MYSQL_ROOT_PASSWORD=123456 -p 13306:3306 -v /data/sk/mysql_data:/var/lib/mysql mysql:latest
redis启动：docker run --name sk_redis --net sk_network -p 6379:6379 -e REDIS_PASSWORD=123456 -d redis:7.0.14-alpine --requirepass "123456"
sk_cal启动：docker run -d --name sk_cal -p 10051:10051 --restart=always --network=sk_network sk_cal:latest


重启：
docker restart sk_backend

停止：
docker stop sk_backend

数据库创建缺少的表:
1. 启动docker容器
2. docker exec sk_backend flask init-db
