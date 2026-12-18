# syntax=docker/dockerfile:1.6

# 基础镜像仓库 ARG，便于在内网/国内切换镜像源
# 默认使用 DaoCloud 公共加速，国外环境可传 --build-arg BASE_REGISTRY=docker.io/library
ARG BASE_REGISTRY=docker.m.daocloud.io

# ---------- Stage 1: Build ----------
FROM ${BASE_REGISTRY}/library/maven:3.9-eclipse-temurin-17 AS builder
WORKDIR /workspace

# 先复制 pom.xml，利用层缓存加速依赖下载
COPY pom.xml ./pom.xml
RUN mvn -B -q install -N
# 安装内部依赖库 common-security
COPY platform/common-security/pom.xml ./platform/common-security/pom.xml
COPY platform/common-security/src ./platform/common-security/src
RUN mvn -B -q -f platform/common-security/pom.xml install -DskipTests
COPY platform/infra-provider-xinchang/pom.xml ./
RUN mvn -B -q dependency:go-offline -f pom.xml

# 复制源码并构建（跳过测试以加速镜像构建）
COPY platform/infra-provider-xinchang/src ./src
RUN mvn -B -q clean package -f pom.xml -DskipTests

# ---------- Stage 2: Runtime ----------
# 基础镜像：Eclipse Temurin 17 JRE Alpine（轻量，约 80MB）
FROM ${BASE_REGISTRY}/library/eclipse-temurin:17-jre-alpine AS runtime
# 基座当前自带 libexpat 2.8.5-r0（CVE-2026-77214），Alpine 仓库已有 2.9.0-r0。
# 镜像门禁扫的是基座引用本身（见 docs/trivy-image-ignore.yaml），
# 出货镜像必须在这里升到修复版，不能只靠豁免账。
RUN apk upgrade --no-cache libexpat brotli-libs busybox busybox-binsh ssl_client sqlite-libs

WORKDIR /app

# 创建非 root 用户运行应用（Alpine 使用 addgroup/adduser）
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

# 从构建阶段复制产物
COPY --from=builder /workspace/target/infra-provider-xinchang-*.jar /app/app.jar

# 创建数据目录并赋权，确保 appuser 可写（H2 文件库 / 日志落盘）
RUN mkdir -p /app/data && chown -R appuser:appgroup /app

# 暴露服务端口（与 application.yml server.port 对齐）
EXPOSE 8081

# 切换非 root 用户
USER appuser

# JVM 参数：容器感知，限制堆内存
ENV JAVA_OPTS="-XX:MaxRAMPercentage=75.0 -XX:+ExitOnOutOfMemoryError"

HEALTHCHECK --start-period=30s --interval=10s --timeout=5s --retries=3 CMD wget --spider -q http://localhost:8081/actuator/health

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar /app/app.jar"]