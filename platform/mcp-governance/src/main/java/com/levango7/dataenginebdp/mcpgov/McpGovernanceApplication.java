package com.levango7.dataenginebdp.mcpgov;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * MCP 治理层启动类。
 *
 * <p>职责：MCP 服务器注册/计量/限流的治理与编排层，
 * 自身不是 agent，不实现 ReAct/agent 运行时。</p>
 */
@SpringBootApplication
public class McpGovernanceApplication {

    public static void main(String[] args) {
        SpringApplication.run(McpGovernanceApplication.class, args);
    }
}
