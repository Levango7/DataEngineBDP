# syntax=docker/dockerfile:1.6

# 基础镜像仓库 ARG，便于在内网/国内切换镜像源
# 默认使用 DaoCloud 公共加速，国外环境可传 --build-arg BASE_REGISTRY=docker.io/library
ARG BASE_REGISTRY=docker.m.daocloud.io

# ---------- Stage 1: Build ----------
FROM ${BASE_REGISTRY}/library/maven:3.9-eclipse-temurin-17 AS builder
WORKDIR /workspace

# 安装父 POM 到本地仓库（multi-module 项目必需，build context 为项目根目录）
COPY pom.xml ./pom.xml
RUN mvn -B -q install -N

# 安装内部依赖库 common-security
COPY platform/common-security/pom.xml ./platform/common-security/pom.xml
COPY platform/common-security/src ./platform/common-security/src
RUN mvn -B -q -f platform/common-security/pom.xml install -DskipTests

# 安装内部依赖库 encaps-shared-model（Tenant / ProjectEntity 等跨服务共享实体）
# ⚠️ 必须显式安装：下面的构建只带 -f 单个 pom，不会构建 reactor 里的其它模块，
#    漏掉这步会报 "Could not find artifact ...:encaps-shared-model:jar:0.1.0-SNAPSHOT"
#    （2026-10-13 抽出该模块时 CI 的 ZAP DAST job 实测抓到的缺陷）
COPY platform/encaps-shared-model/pom.xml ./platform/encaps-shared-model/pom.xml
COPY platform/encaps-shared-model/src ./platform/encaps-shared-model/src
RUN mvn -B -q -f platform/encaps-shared-model/pom.xml install -DskipTests

# 复制模块 pom.xml 和源码
COPY platform/encaps-layer/pom.xml ./
RUN mvn -B -q dependency:go-offline -f pom.xml

# 复制源码并构建（跳过测试以加速镜像构建）
COPY platform/encaps-layer/src ./src
RUN mvn -B -q clean package -DskipTests

# ---------- Stage 2: Runtime ----------
FROM ${BASE_REGISTRY}/library/eclipse-temurin:17-jre-alpine AS runtime

# brotli-libs 基座为 1.2.0-r1（CVE-2026-111497），Alpine 仓库已有修复版 1.2.1-r0；
# libexpat 的豁免记的是 2.8.5-r0→2.9.0-r0，2026-11-02 新拉基座已随上游重建到
# 2.9.0-r0，但 CI 可能复用旧层，故一并列入升级。docs/trivy-image-ignore.yaml 的
# 豁免按 CVE 号全局生效，出货镜像仍须构建期自证修复（与已兜底的 8 个文件同口径）。
RUN apk upgrade --no-cache libexpat brotli-libs busybox busybox-binsh ssl_client sqlite-libs
# 运行层不需要基镜自带的 Bitnami 服务管理器 pebble：本镜像下面自己覆写了 ENTRYPOINT 跑 java -jar。
# 而 /usr/bin/pebble 带 4 条**尚无修复版**的 HIGH（CVE-2026-111943 / -78667 / -78669 / -97031，
# 全是 Go stdlib v1.27.1 构建，上游修在 1.26.10 / 1.27.3）。删它是真减攻击面，不是绕扫描：
# 本机 docker build 出同一基镜、用 CI 同参数 `trivy image --severity HIGH,CRITICAL --ignore-unfixed`
# 实扫 删除前 4 条 → 删除后 0 条，且 `java -version` 仍为 openjdk 17.0.20.1（17.0.20.1 未受影响）。
RUN rm -f /usr/bin/pebble
WORKDIR /app

# 创建非 root 用户运行应用。
# uid/gid 必须显式固化为 1001：/app/data 是镜像内目录（非卷），K8s 的 fsGroup 对它不生效，
# 若 Chart 的 runAsGroup/fsGroup 与此处 gid 不一致，进程就对 /app/data 无写权，
# H2 建库直接抛 java.nio.file.AccessDeniedException: /app/data/<svc>-db.mv.db。
# 三个 Java 服务统一为 1001，deploy/local/values-local-core.yaml 与之对齐。
RUN addgroup -S -g 1001 appgroup \
    && adduser -S -u 1001 -G appgroup -h /app appuser

# 从构建阶段复制产物
COPY --from=builder /workspace/target/encaps-layer-*-exec.jar /app/app.jar

# 创建数据目录并赋权，确保 appuser 可写（H2 文件库 / 日志落盘）
# 创建数据目录、日志目录并赋权：
#   /app/data  - H2 文件库（sql-gateway 的 sql-gateway-db.mv.db 等）
#   /app/logs  - Logback RollingFileAppender 的输出目录。
#                Logback 的 openFile() 不会创建父目录，若目录不存在会抛
#                FileNotFoundException -> 'Logback configuration error detected'
#                -> Spring 启动中止（见 platform/encaps-layer/src/main/resources/
#                   logback-spring.xml 的 <file>logs/encaps-layer.log</file>）。
RUN mkdir -p /app/data /app/logs && chown -R appuser:appgroup /app

# 暴露服务端口
EXPOSE 8080

# 切换非 root 用户
USER appuser

# JVM 参数：容器感知，限制堆内存
ENV JAVA_OPTS="-XX:MaxRAMPercentage=75.0 -XX:+ExitOnOutOfMemoryError"

HEALTHCHECK --start-period=30s --interval=10s --timeout=5s --retries=3 CMD wget --spider -q http://localhost:8080/actuator/health

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar /app/app.jar"]