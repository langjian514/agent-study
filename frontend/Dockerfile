# 构建阶段
FROM docker.m.daocloud.io/library/node:18-alpine AS builder

WORKDIR /app

# alpine系统源替换阿里国内源
RUN sed -i 's/dl-cdn.alpinelinux.org/mirrors.aliyun.com/g' /etc/apk/repositories

# 复制依赖文件
COPY package*.json ./

# npm切换淘宝镜像再安装依赖
RUN npm config set registry https://registry.npmmirror.com && npm install

# 复制源代码
COPY . .

# 构建打包
RUN npm run build

# 生产阶段 nginx
FROM docker.m.daocloud.io/library/nginx:alpine

# nginx alpine 换国内源
RUN sed -i 's/dl-cdn.alpinelinux.org/mirrors.aliyun.com/g' /etc/apk/repositories

# 复制打包产物
COPY --from=builder /app/dist /usr/share/nginx/html

# 复制自定义nginx配置
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
