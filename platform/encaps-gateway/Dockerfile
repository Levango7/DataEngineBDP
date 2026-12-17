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

# 内部依赖链：common-security → encaps-layer → encaps-data（encaps-gateway 三者都依赖）
COPY platform/common-security/pom.xml ./platform/common-security/pom.xml
COPY platform/common-security/src ./platform/common-security/src
RUN mvn -B -q -f platform/common-security/pom.xml install -DskipTests
# encaps-shared-model：encaps-layer 的依赖，必须显式安装（本构建只带 -f 单个 pom）
COPY platform/encaps-shared-model/pom.xml ./platform/encaps-shared-model/pom.xml
COPY platform/encaps-shared-model/src ./platform/encaps-shared-model/src
RUN mvn -B -q -f platform/encaps-shared-model/pom.xml install -DskipTests
COPY platform/encaps-layer/pom.xml ./platform/encaps-layer/pom.xml
COPY platform/encaps-layer/src ./platform/encaps-layer/src
RUN mvn -B -q -f platform/encaps-layer/pom.xml install -DskipTests
COPY platform/encaps-data/pom.xml ./platform/encaps-data/pom.xml
COPY platform/encaps-data/src ./platform/encaps-data/src
RUN mvn -B -q -f platform/encaps-data/pom.xml install -DskipTests

# 复制模块 pom 与源码并构建（跳过测试以加速镜像构建）
COPY platform/encaps-gateway/pom.xml ./
RUN mvn -B -q dependency:go-offline -f pom.xml
COPY platform/encaps-gateway/src ./src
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

RUN addgroup -S -g 1001 appgroup \
    && adduser -S -u 1001 -G appgroup -h /app appuser

# 本模块 spring-boot-maven-plugin 未设 classifier ⇒ 可执行 jar 即主产物（无 -exec 后缀）
COPY --from=builder /workspace/target/encaps-gateway-0.1.0-SNAPSHOT.jar /app/app.jar

# /app/data：H2 文件库（application.yml 默认 ./data/encaps-gateway-db）；/app/logs：日志目录
RUN mkdir -p /app/data /app/logs && chown -R appuser:appgroup /app

EXPOSE 8082

USER appuser

ENV JAVA_OPTS="-XX:MaxRAMPercentage=75.0 -XX:+ExitOnOutOfMemoryError"

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar /app/app.jar"]
