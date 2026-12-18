package service

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/Levango7/DataEngineBDP/ai-assistant/internal/config"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestDownstreamProxy_ExecuteSQL_Success(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		assert.Equal(t, "/api/v1/sql/execute", r.URL.Path)
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"status":"SUCCESS","columns":["c1"],"rows":[["v1"]]}`)
	}))
	defer srv.Close()

	p := NewDownstreamProxy(&config.Config{SQLGatewayURL: srv.URL})
	out, err := p.ExecuteSQL(context.Background(), "SELECT 1", "ANSI", "t1")
	require.NoError(t, err)
	assert.Equal(t, "SUCCESS", out.Status)
	assert.Equal(t, []string{"c1"}, out.Columns)
	assert.Len(t, out.Rows, 1)
}

func TestDownstreamProxy_ExecuteSQL_Non200(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
	}))
	defer srv.Close()

	p := NewDownstreamProxy(&config.Config{SQLGatewayURL: srv.URL})
	_, err := p.ExecuteSQL(context.Background(), "SELECT 1", "ANSI", "t1")
	require.Error(t, err)
	assert.Contains(t, err.Error(), "500")
}

func TestDownstreamProxy_LlmChat_EmptyContent(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"choices":[{"message":{"content":""}}]}`)
	}))
	defer srv.Close()

	p := NewDownstreamProxy(&config.Config{LlmGatewayURL: srv.URL})
	_, err := p.LlmChat(context.Background(),
		[]ChatMessageIn{{Role: "user", Content: "hi"}}, "m")
	require.Error(t, err)
	assert.Contains(t, err.Error(), "缺少 choices[0].message.content")
}

func TestDownstreamProxy_LlmChat_BadJSON(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `not-json`)
	}))
	defer srv.Close()

	p := NewDownstreamProxy(&config.Config{LlmGatewayURL: srv.URL})
	_, err := p.LlmChat(context.Background(),
		[]ChatMessageIn{{Role: "user", Content: "hi"}}, "m")
	require.Error(t, err)
}

func TestChatResult_reply_FromJSON(t *testing.T) {
	var r ChatResult
	err := json.Unmarshal([]byte(`{"choices":[{"message":{"content":"hi"}}]}`), &r)
	require.NoError(t, err)
	assert.Equal(t, "hi", r.reply())

	var empty ChatResult
	assert.Equal(t, "", empty.reply())
}

func TestDownstreamProxy_Nl2Sql_TenantHeader(t *testing.T) {
	var hdr, bodyTenant string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hdr = r.Header.Get("X-Tenant-Id")
		var payload map[string]string
		_ = json.NewDecoder(r.Body).Decode(&payload)
		bodyTenant = payload["tenantId"]
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"sql":"SELECT 1","dialect":"ANSI","tables":[],"confidence":0.5}`)
	}))
	defer srv.Close()

	p := NewDownstreamProxy(&config.Config{Nl2SqlURL: srv.URL})
	out, err := p.Nl2Sql(context.Background(), "查询订单", "ANSI", "tenant-z")
	require.NoError(t, err)
	assert.Equal(t, "SELECT 1", out.SQL)
	assert.Equal(t, "tenant-z", hdr)
	assert.Equal(t, "tenant-z", bodyTenant)
}
