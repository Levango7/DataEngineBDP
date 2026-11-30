package com.levango7.dataenginebdp.sqlgateway.virtual;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** maskAuthTokenMerge 脱敏合并行为对账（台账 #142 补审：掩码保留原值/非掩码走正常校验）。 */
class VirtualTableServiceMaskTest {

    @Test
    void maskedTokenPreservesOriginalValue() {
        String oldConfig = "{\"baseUrl\":\"http://a\",\"authToken\":\"real-secret\"}";
        String newConfig = "{\"baseUrl\":\"http://b\",\"authToken\":\"********\"}";
        String merged = VirtualTableService.maskAuthTokenMerge(oldConfig, newConfig);
        assertNotNull(merged);
        assertTrue(merged.contains("\"authToken\":\"real-secret\""));
        assertTrue(merged.contains("\"baseUrl\":\"http://b\""));
    }

    @Test
    void maskedTokenWithoutOriginalRemovesField() {
        String oldConfig = "{\"baseUrl\":\"http://a\"}";
        String newConfig = "{\"baseUrl\":\"http://b\",\"authToken\":\"********\"}";
        String merged = VirtualTableService.maskAuthTokenMerge(oldConfig, newConfig);
        assertNotNull(merged);
        assertFalse(merged.contains("authToken"));
    }

    @Test
    void realTokenReturnsNullForNormalValidation() {
        String merged = VirtualTableService.maskAuthTokenMerge(
            "{\"baseUrl\":\"http://a\",\"authToken\":\"real-secret\"}",
            "{\"baseUrl\":\"http://b\",\"authToken\":\"new-real\"}");
        assertNull(merged);
    }

    @Test
    void missingTokenFieldReturnsNull() {
        String merged = VirtualTableService.maskAuthTokenMerge(
            "{\"baseUrl\":\"http://a\",\"authToken\":\"real-secret\"}",
            "{\"baseUrl\":\"http://b\"}");
        assertNull(merged);
    }

    @Test
    void invalidJsonReturnsNull() {
        String merged = VirtualTableService.maskAuthTokenMerge("not-json", "{\"authToken\":\"********\"}");
        assertNull(merged);
    }
}
