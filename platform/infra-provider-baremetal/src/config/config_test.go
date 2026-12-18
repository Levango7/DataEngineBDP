package config

import (
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestLoad_Defaults(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", "0123456789abcdef0123456789abcdef")
	cfg, err := Load("")
	require.NoError(t, err)
	assert.Equal(t, 8080, cfg.Server.Port)
	assert.Equal(t, "release", cfg.Server.Mode)
	assert.Equal(t, 30, cfg.Server.ReadTimeout)
	assert.Equal(t, 60, cfg.Server.WriteTimeout)
	assert.Equal(t, "0123456789abcdef0123456789abcdef", cfg.Auth.Secret)
	assert.Equal(t, 24, cfg.Auth.TokenTTL)
	assert.Equal(t, "infra-provider-baremetal", cfg.Auth.Issuer)
	assert.Equal(t, "sqlite", cfg.Database.Driver)
	assert.Equal(t, "./data/baremetal.db", cfg.Database.SqlitePath)
	assert.Equal(t, 20, cfg.Database.MaxOpenConns)
	assert.Equal(t, 5, cfg.Database.MaxIdleConns)
	assert.Equal(t, 30, cfg.Redfish.Timeout)
	assert.Equal(t, 6443, cfg.K8s.APIServerPort)
	assert.Equal(t, "info", cfg.Log.Level)
	assert.Equal(t, "json", cfg.Log.Format)
}

func TestLoad_YAML(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", "0123456789abcdef0123456789abcdef")
	dir := t.TempDir()
	path := filepath.Join(dir, "config.yaml")
	yaml := `
server:
  port: 9090
  mode: debug
auth:
  token_ttl: 2
  issuer: test-issuer
database:
  driver: postgres
  postgres_dsn: postgres://u:p@localhost/db
redfish:
  timeout: 10
k8s:
  api_server_port: 7443
log:
  level: debug
  format: text
`
	require.NoError(t, os.WriteFile(path, []byte(yaml), 0o600))

	cfg, err := Load(path)
	require.NoError(t, err)
	assert.Equal(t, 9090, cfg.Server.Port)
	assert.Equal(t, "debug", cfg.Server.Mode)
	assert.Equal(t, 2, cfg.Auth.TokenTTL)
	assert.Equal(t, "test-issuer", cfg.Auth.Issuer)
	assert.Equal(t, "postgres", cfg.Database.Driver)
	assert.Equal(t, 10, cfg.Redfish.Timeout)
	assert.Equal(t, 7443, cfg.K8s.APIServerPort)
	assert.Equal(t, "debug", cfg.Log.Level)
	assert.Equal(t, "text", cfg.Log.Format)
}

func TestLoad_EnvExpansion(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", "0123456789abcdef0123456789abcdef")
	t.Setenv("BM_DB_DSN", "postgres://injected")
	dir := t.TempDir()
	path := filepath.Join(dir, "config.yaml")
	yaml := `
database:
  postgres_dsn: ${BM_DB_DSN}
`
	require.NoError(t, os.WriteFile(path, []byte(yaml), 0o600))

	cfg, err := Load(path)
	require.NoError(t, err)
	assert.Equal(t, "postgres://injected", cfg.Database.PostgresDSN)
}

func TestLoad_MissingFile(t *testing.T) {
	_, err := Load(filepath.Join(t.TempDir(), "nope.yaml"))
	require.Error(t, err)
	assert.Contains(t, err.Error(), "读取配置文件失败")
}

func TestSetGlobal_Get(t *testing.T) {
	cfg := &Config{}
	SetGlobal(cfg)
	assert.Equal(t, cfg, Get())
}

func TestGet_LazyDefaults(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", "0123456789abcdef0123456789abcdef")
	globalConfig = nil
	cfg := Get()
	require.NotNil(t, cfg)
	assert.Equal(t, 8080, cfg.Server.Port)
}

func TestTokenTTLDuration(t *testing.T) {
	a := &AuthConfig{TokenTTL: 3}
	assert.Equal(t, 3*time.Hour, a.TokenTTLDuration())
}

func TestTimeoutDuration(t *testing.T) {
	r := &RedfishConfig{Timeout: 5}
	assert.Equal(t, 5*time.Second, r.TimeoutDuration())
}
