package config

import "testing"

func TestCovLoadDefaults(t *testing.T) {
	for _, k := range []string{"AI_ASSISTANT_PORT", "AI_ASSISTANT_DB", "LLM_GATEWAY_URL", "NL2SQL_URL", "SQL_GATEWAY_URL", "LLM_MODEL"} {
		t.Setenv(k, "")
	}
	c := Load()
	if c.Port != "18110" || c.SessionDBPath != "./data/ai-assistant.db" || c.LlmGatewayURL != "http://localhost:18085" ||
		c.Nl2SqlURL != "http://localhost:8093" || c.SQLGatewayURL != "http://localhost:18081" || c.LlmModel != "mock-gpt-4" {
		t.Fatalf("unexpected defaults: %+v", c)
	}
}

func TestCovLoadEnvOverrides(t *testing.T) {
	t.Setenv("AI_ASSISTANT_PORT", "9999")
	t.Setenv("AI_ASSISTANT_DB", "/tmp/x.db")
	t.Setenv("LLM_GATEWAY_URL", "http://llm:1")
	t.Setenv("NL2SQL_URL", "http://nl:2")
	t.Setenv("SQL_GATEWAY_URL", "http://sql:3")
	t.Setenv("LLM_MODEL", "real-model")
	c := Load()
	if c.Port != "9999" || c.SessionDBPath != "/tmp/x.db" || c.LlmGatewayURL != "http://llm:1" ||
		c.Nl2SqlURL != "http://nl:2" || c.SQLGatewayURL != "http://sql:3" || c.LlmModel != "real-model" {
		t.Fatalf("overrides not applied: %+v", c)
	}
}
