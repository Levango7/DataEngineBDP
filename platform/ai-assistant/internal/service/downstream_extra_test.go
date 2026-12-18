package service

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/Levango7/DataEngineBDP/ai-assistant/internal/config"
)

func covProxy(t *testing.T, handler http.HandlerFunc) (*DownstreamProxy, *httptest.Server) {
	t.Helper()
	srv := httptest.NewServer(handler)
	t.Cleanup(srv.Close)
	cfg := &config.Config{LlmGatewayURL: srv.URL, Nl2SqlURL: srv.URL, SQLGatewayURL: srv.URL, LlmModel: "m"}
	return NewDownstreamProxy(cfg), srv
}

func TestCovLlmChatSuccess(t *testing.T) {
	p, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/chat/completions" {
			t.Errorf("path=%s", r.URL.Path)
		}
		_, _ = w.Write([]byte(`{"choices":[{"message":{"content":"hello back"}}]}`))
	})
	if got, err := p.LlmChat(context.Background(), []ChatMessageIn{{Role: "user", Content: "hi"}}, "m"); err != nil || got != "hello back" {
		t.Fatalf("got=%q err=%v", got, err)
	}
}

func TestCovLlmChatErrors(t *testing.T) {
	p, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusBadGateway)
	})
	if _, err := p.LlmChat(context.Background(), nil, "m"); err == nil || !strings.Contains(err.Error(), "llm-gateway 返回 502") {
		t.Fatalf("want 502 error, got %v", err)
	}

	p2, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) { _, _ = w.Write([]byte("not-json")) })
	if _, err := p2.LlmChat(context.Background(), nil, "m"); err == nil || !strings.Contains(err.Error(), "解析 llm-gateway 响应失败") {
		t.Fatalf("want decode error, got %v", err)
	}

	p3, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) { _, _ = w.Write([]byte(`{"choices":[]}`)) })
	if _, err := p3.LlmChat(context.Background(), nil, "m"); err == nil || !strings.Contains(err.Error(), "缺少 choices") {
		t.Fatalf("want missing content error, got %v", err)
	}
}

func TestCovNl2SqlSuccessAndHeaders(t *testing.T) {
	var gotTenantHeader, gotBody string
	p, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/nl2sql/convert" {
			t.Errorf("path=%s", r.URL.Path)
		}
		gotTenantHeader = r.Header.Get("X-Tenant-Id")
		raw, _ := io.ReadAll(r.Body)
		gotBody = string(raw)
		_, _ = w.Write([]byte(`{"sql":"SELECT 1","dialect":"ANSI","tables":["t"],"confidence":0.9}`))
	})
	out, err := p.Nl2Sql(context.Background(), "q", "ANSI", "tenant-a")
	if err != nil || out.SQL != "SELECT 1" || out.Confidence != 0.9 {
		t.Fatalf("out=%+v err=%v", out, err)
	}
	if gotTenantHeader != "tenant-a" || !strings.Contains(gotBody, "tenant-a") {
		t.Fatalf("tenant not propagated: header=%q body=%s", gotTenantHeader, gotBody)
	}
}

func TestCovNl2SqlErrors(t *testing.T) {
	p, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
	})
	if _, err := p.Nl2Sql(context.Background(), "q", "", "t"); err == nil || !strings.Contains(err.Error(), "nl2sql 返回 500") {
		t.Fatalf("want 500 error, got %v", err)
	}
	p2, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) { _, _ = w.Write([]byte("bad")) })
	if _, err := p2.Nl2Sql(context.Background(), "q", "", "t"); err == nil || !strings.Contains(err.Error(), "解析 nl2sql 响应失败") {
		t.Fatalf("want decode error, got %v", err)
	}
}

func TestCovExecuteSQLSuccess(t *testing.T) {
	var gotBody string
	p, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/sql/execute" {
			t.Errorf("path=%s", r.URL.Path)
		}
		raw, _ := io.ReadAll(r.Body)
		gotBody = string(raw)
		_, _ = w.Write([]byte(`{"status":"ok","columns":["a"],"rows":[[1]]}`))
	})
	out, err := p.ExecuteSQL(context.Background(), "SELECT 1", "ANSI", "t1")
	if err != nil || out.Status != "ok" || len(out.Columns) != 1 {
		t.Fatalf("out=%+v err=%v", out, err)
	}
	if !strings.Contains(gotBody, "SELECT 1") || !strings.Contains(gotBody, "t1") {
		t.Fatalf("body=%s", gotBody)
	}
}

func TestCovExecuteSQLErrors(t *testing.T) {
	p, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusTeapot)
	})
	if _, err := p.ExecuteSQL(context.Background(), "SELECT 1", "", ""); err == nil || !strings.Contains(err.Error(), "sql-gateway 返回 418") {
		t.Fatalf("want 418 error, got %v", err)
	}
	p2, _ := covProxy(t, func(w http.ResponseWriter, r *http.Request) { _, _ = w.Write([]byte("bad")) })
	if _, err := p2.ExecuteSQL(context.Background(), "SELECT 1", "", ""); err == nil || !strings.Contains(err.Error(), "解析 sql-gateway 响应失败") {
		t.Fatalf("want decode error, got %v", err)
	}
}

func TestCovDownstreamUnreachable(t *testing.T) {
	cfg := &config.Config{LlmGatewayURL: "http://127.0.0.1:1", Nl2SqlURL: "http://127.0.0.1:1", SQLGatewayURL: "http://127.0.0.1:1"}
	p := NewDownstreamProxy(cfg)
	if _, err := p.LlmChat(context.Background(), nil, "m"); err == nil || !strings.Contains(err.Error(), "不可达") {
		t.Fatalf("llm err=%v", err)
	}
	if _, err := p.Nl2Sql(context.Background(), "q", "", "t"); err == nil || !strings.Contains(err.Error(), "不可达") {
		t.Fatalf("nl2sql err=%v", err)
	}
	if _, err := p.ExecuteSQL(context.Background(), "SELECT 1", "", "t"); err == nil || !strings.Contains(err.Error(), "不可达") {
		t.Fatalf("sql err=%v", err)
	}
}

func TestCovChatResultReply(t *testing.T) {
	var r ChatResult
	if r.reply() != "" {
		t.Fatal("empty choices should return empty")
	}
}
