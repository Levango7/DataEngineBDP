package config

import (
	"testing"

	"github.com/stretchr/testify/assert"
)

func TestLoad_Defaults(t *testing.T) {
	cfg := Load()
	assert.Equal(t, "18110", cfg.Port)
	assert.Equal(t, "./data/ai-assistant.db", cfg.SessionDBPath)
	assert.Equal(t, "http://localhost:18085", cfg.LlmGatewayURL)
	assert.Equal(t, "http://localhost:8093", cfg.Nl2SqlURL)
	assert.Equal(t, "http://localhost:18081", cfg.SQLGatewayURL)
	assert.Equal(t, "mock-gpt-4", cfg.LlmModel)
}

func TestLoad_EnvOverride(t *testing.T) {
	t.Setenv("AI_ASSISTANT_PORT", "9999")
	t.Setenv("AI_ASSISTANT_DB", "/tmp/aa-test.db")
	t.Setenv("LLM_GATEWAY_URL", "http://gw:18085")
	t.Setenv("NL2SQL_URL", "http://nl:8093")
	t.Setenv("SQL_GATEWAY_URL", "http://sg:18081")
	t.Setenv("LLM_MODEL", "real-model")

	cfg := Load()
	assert.Equal(t, "9999", cfg.Port)
	assert.Equal(t, "/tmp/aa-test.db", cfg.SessionDBPath)
	assert.Equal(t, "http://gw:18085", cfg.LlmGatewayURL)
	assert.Equal(t, "http://nl:8093", cfg.Nl2SqlURL)
	assert.Equal(t, "http://sg:18081", cfg.SQLGatewayURL)
	assert.Equal(t, "real-model", cfg.LlmModel)
}
