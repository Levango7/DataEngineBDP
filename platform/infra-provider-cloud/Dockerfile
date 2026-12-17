# syntax=docker/dockerfile:1.6

# 基础镜像仓库 ARG，便于在内网/国内切换镜像源
ARG BASE_REGISTRY=docker.m.daocloud.io

# ============ 构建阶段 ============
FROM ${BASE_REGISTRY}/library/maven:3.9-eclipse-temurin-17 AS builder
WORKDIR /build
COPY pom.xml ./pom.xml
RUN mvn -B -q install -N
# 安装内部依赖库 common-security
COPY platform/common-security/pom.xml ./platform/common-security/pom.xml
COPY platform/common-security/src ./platform/common-security/src
RUN mvn -B -q -f platform/common-security/pom.xml install -DskipTests
# 先下载依赖（利用层缓存）
COPY platform/infra-provider-cloud/pom.xml ./
RUN mvn -B -e -DskipTests dependency:go-offline -f pom.xml
COPY platform/infra-provider-cloud/src ./src
RUN mvn -B -e -DskipTests clean package -f pom.xml

# ============ 运行阶段 ============
# 任务要求基础镜像：docker.m.daocloud.io/eclipse-temurin:17-jre-alpine
FROM ${BASE_REGISTRY}/library/eclipse-temurin:17-jre-alpine AS runtime
# 基座当前自带 libexpat 2.8.5-r0（CVE-2026-77214），Alpine 仓库已有 2.9.0-r0。
# 镜像门禁扫的是基座引用本身（见 docs/trivy-image-ignore.yaml），
# 出货镜像必须在这里升到修复版，不能只靠豁免账。
RUN apk upgrade --no-cache libexpat brotli-libs busybox busybox-binsh ssl_client sqlite-libs

WORKDIR /app

# 创建非 root 用户（与其他 Java 组件保持一致；alpine 使用 addgroup/adduser BusyBox 实现）
RUN addgroup -S appgroup && adduser -S -G appgroup appuser

# 从构建阶段复制产物
COPY --from=builder /build/target/*.jar /app/app.jar

# 创建数据目录并赋权，确保 appuser 可写（H2 文件库 / 日志落盘）
RUN mkdir -p /app/data && chown -R appuser:appgroup /app

# 暴露服务端口
EXPOSE 8084

# 切换非 root 用户
USER appuser

# JVM 参数：容器感知，限制堆内存
ENV JAVA_OPTS="-XX:MaxRAMPercentage=75.0 -XX:+ExitOnOutOfMemoryError"

HEALTHCHECK --start-period=30s --interval=10s --timeout=5s --retries=3 CMD wget --spider -q http://localhost:8084/actuator/health

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar /app/app.jar"]