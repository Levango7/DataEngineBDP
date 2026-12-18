package cmd

import (
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestLoadConfig_Fallback_Overrides(t *testing.T) {
	prevCfg := globalCfg
	prevFlagConfig, prevFlagTenant, prevFlagVerbose, prevFlagOutput :=
		flagConfig, flagTenant, flagVerbose, flagOutput
	t.Cleanup(func() {
		globalCfg = prevCfg
		flagConfig, flagTenant, flagVerbose, flagOutput =
			prevFlagConfig, prevFlagTenant, prevFlagVerbose, prevFlagOutput
	})

	// 指向不存在的配置文件 → 走空配置降级分支。
	flagConfig = "nonexistent-config.yaml"
	flagTenant = "tenant-override"
	flagVerbose = true
	flagOutput = "json"

	require.NoError(t, loadConfig())
	require.NotNil(t, globalCfg)
	assert.Equal(t, "tenant-override", globalCfg.TenantID)
	assert.Equal(t, "json", globalCfg.Output)
}
