# 数据引擎大数据平台 - T036 实时治理管道 Dockerfile
# 多阶段构建：Maven 编译 → JRE 运行

# ============ Stage 1: Maven 编译 ============
ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/maven:3.9-eclipse-temurin-17 AS builder

WORKDIR /build

# 先复制 pom.xml，利用 Docker 层缓存加速依赖下载
COPY pom.xml ./pom.xml
RUN mvn -B -q install -N
# 安装内部依赖库 common-security（dependency:go-offline 需能从本地仓库解析）
COPY platform/common-security/pom.xml ./platform/common-security/pom.xml
COPY platform/common-security/src ./platform/common-security/src
RUN mvn -B -q -f platform/common-security/pom.xml install -DskipTests
COPY platform/governance/real-time-pipeline/pom.xml ./
RUN mvn dependency:go-offline -f pom.xml -B

# 复制源码并编译
COPY platform/governance/real-time-pipeline/src ./src
RUN mvn clean package -f pom.xml -DskipTests -B

# ============ Stage 2: JRE 运行 ============
FROM ${BASE_REGISTRY}/library/eclipse-temurin:17-jre-alpine
# 基座当前自带 libexpat 2.8.5-r0（CVE-2026-77214），Alpine 仓库已有 2.9.0-r0。
# 镜像门禁扫的是基座引用本身（见 docs/trivy-image-ignore.yaml），
# 出货镜像必须在这里升到修复版，不能只靠豁免账。
RUN apk upgrade --no-cache libexpat brotli-libs busybox busybox-binsh ssl_client sqlite-libs

WORKDIR /app

# 复制编译产物
COPY --from=builder /build/target/real-time-governance-pipeline-0.1.0.jar app.jar

# 暴露端口（与 application.yml 一致）
EXPOSE 18090

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD wget -qO- http://localhost:18090/actuator/health | grep -q '"status":"UP"' || exit 1

# 非 root 用户运行
RUN addgroup -S appgroup && adduser -S appuser -G appgroup
USER appuser

# JVM 参数：容器感知内存限制，开启 GC 日志
ENV JAVA_OPTS="-XX:MaxRAMPercentage=75.0 -XX:+UseG1GC -XX:+ExitOnOutOfMemoryError"

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar app.jar"]