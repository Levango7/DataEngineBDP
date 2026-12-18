package cmd

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"github.com/Levango7/DataEngineBDP/dqctl/internal/config"
)

// withClient 配置全局 platform_url 指向测试服务器，使 getClient() 返回真实客户端。
func withClient(t *testing.T, url string) {
	t.Helper()
	prev := globalCfg
	globalCfg = &config.Config{PlatformURL: url, TenantID: "tenant-001", Token: "test-token"}
	t.Cleanup(func() { globalCfg = prev })
}

func TestPrintQueryResult_WrappedData(t *testing.T) {
	out, err := captureOutput(t, func() error {
		printQueryResult([]byte(`{"data":{"cols":["a"],"rows":[[1]]}}`))
		return nil
	})
	require.NoError(t, err)
	assert.Contains(t, out, "结果: ")
	assert.Contains(t, out, "cols")
}

func TestPrintQueryResult_BareJSON(t *testing.T) {
	out, err := captureOutput(t, func() error {
		printQueryResult([]byte(`[1,2,3]`))
		return nil
	})
	require.NoError(t, err)
	assert.Contains(t, out, "[1,2,3]")
}

func TestPrintQueryResult_NonJSON(t *testing.T) {
	out, err := captureOutput(t, func() error {
		printQueryResult([]byte(`plain text response`))
		return nil
	})
	require.NoError(t, err)
	assert.Contains(t, out, "结果: plain text response")
}

func TestRunQuery_WithClient_Success(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		assert.Equal(t, http.MethodPost, r.Method)
		assert.Equal(t, "/api/v1/sql/execute", r.URL.Path)
		fmt.Fprint(w, `{"data":{"rows":[[1]]}}`)
	}))
	defer srv.Close()
	withClient(t, srv.URL)

	out, err := captureOutput(t, func() error {
		return runQuery(queryCmd, []string{"SELECT 1"})
	})
	require.NoError(t, err)
	assert.Contains(t, out, "结果: ")
	assert.Contains(t, out, "rows")
}

func TestRunQuery_GatewayError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
		fmt.Fprint(w, `{"error":"boom"}`)
	}))
	defer srv.Close()
	withClient(t, srv.URL)

	_, err := captureOutput(t, func() error {
		return runQuery(queryCmd, []string{"SELECT 1"})
	})
	require.Error(t, err)
	assert.Contains(t, err.Error(), "SQL 网关返回错误")
}

func TestRunQuery_Unreachable(t *testing.T) {
	withClient(t, "http://127.0.0.1:1")

	_, err := captureOutput(t, func() error {
		return runQuery(queryCmd, []string{"SELECT 1"})
	})
	require.Error(t, err)
	assert.Contains(t, err.Error(), "调用 SQL 网关失败")
}

func TestRunQuery_NoClient_Simulated(t *testing.T) {
	withClient(t, "")

	out, err := captureOutput(t, func() error {
		return runQuery(queryCmd, []string{"SELECT 1"})
	})
	require.NoError(t, err)
	assert.Contains(t, out, "模拟")
}
