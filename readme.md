# 本地环境
进入目录：cd sk_backend
构建镜像：docker build -t sk_backend .
启动容器：docker run -it --name sk_backend -p 5000:5000 -v $(pwd)/static:/app/app/static -v $(pwd)/configs:/app/configs -e FLASK_DEBUG=dev sk_backend
重启：docker restart sk_backend
查看日志：docker logs -f -n 100 sk_backend
停止：docker stop sk_backend
保存tar文件：docker save -o sk_backend.tar sk_backend
授权：chmod 777 sk_backend.tar


# 生产环境
创建文件夹：
* mkdir -p /home/nsc/sk_backend/configs
* mkdir -p /home/nsc/sk_backend/static
将 configs.zip 和 static.zip 移动到对应文件夹下解压

测试环境启动：docker run -it --name sk_backend -p 5000:5000 -v /home/nsc/sk_backend/static:/app/app/static -v /home/nsc/sk_backend/configs:/app/configs -e FLASK_DEBUG=test sk_backend
正式环境启动：docker run -it --name sk_backend -p 5000:5000 -v /home/nsc/sk_backend/static:/app/app/static -v /home/nsc/sk_backend/configs:/app/configs -e FLASK_DEBUG=prod sk_backend

重启：docker restart sk_backend
查看日志：docker logs -f -n 100 sk_backend
停止：docker stop sk_backend


# 数据库
名称：db_sk
字符集：utf8
排序规则：utf8_general_ci

## 初始化数据库表
1. 启动docker容器
2. docker exec sk_backend flask init-db
