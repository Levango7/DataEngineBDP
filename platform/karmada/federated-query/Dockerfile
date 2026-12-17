# 数据引擎大数据平台 T034 - 跨集群查询路由与归并服务 Dockerfile
# ============================================================================
# 多阶段构建：
#   Stage 1: Maven 构建 fat jar
#   Stage 2: Eclipse Temurin JRE 17 运行
# ============================================================================
ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/maven:3.9-eclipse-temurin-17 AS builder
WORKDIR /build
COPY pom.xml ./pom.xml
RUN mvn -B -q install -N
# 安装内部依赖库 common-security（dependency:go-offline 需能从本地仓库解析）
COPY platform/common-security/pom.xml ./platform/common-security/pom.xml
COPY platform/common-security/src ./platform/common-security/src
RUN mvn -B -q -f platform/common-security/pom.xml install -DskipTests
# 先下载依赖（利用 Docker 层缓存）
COPY platform/karmada/federated-query/pom.xml ./
RUN mvn dependency:go-offline -f pom.xml -B
COPY platform/karmada/federated-query/src ./src
RUN mvn clean package -f pom.xml -DskipTests -B

FROM ${BASE_REGISTRY}/library/eclipse-temurin:17-jre-alpine
# 基座当前自带 libexpat 2.8.5-r0（CVE-2026-77214），Alpine 仓库已有 2.9.0-r0。
# 镜像门禁扫的是基座引用本身（见 docs/trivy-image-ignore.yaml），
# 出货镜像必须在这里升到修复版，不能只靠豁免账。
RUN apk upgrade --no-cache libexpat brotli-libs busybox busybox-binsh ssl_client sqlite-libs

# 创建非 root 用户（alpine 运行时使用 busybox 工具链，保持 root 执行）。
RUN addgroup -S app && adduser -S -G app app

WORKDIR /app
COPY --from=builder --chown=app:app /build/target/federated-query-0.1.0-exec.jar app.jar
EXPOSE 8094
ENV JAVA_OPTS="-Xms256m -Xmx512m -XX:+UseG1GC"

# 切换非 root 用户运行。
USER app

HEALTHCHECK --start-period=30s --interval=10s --timeout=5s --retries=3 CMD wget --spider -q http://localhost:8094/actuator/health

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar app.jar"]