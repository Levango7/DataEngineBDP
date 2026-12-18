package service

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/Levango7/DataEngineBDP/ai-assistant/internal/config"
)

func TestCovBuildReplyAndExamples(t *testing.T) {
	a := &AssistantService{}
	got := a.buildReply("hi", "SELECT 1", false)
	if !strings.Contains(got, "SELECT 1") || strings.Contains(got, "查询已执行") {
		t.Errorf("bad reply: %s", got)
	}
	got = a.buildReply("hi", "SELECT 1", true)
	if !strings.Contains(got, "查询已执行") {
		t.Errorf("bad executed reply: %s", got)
	}
	got = a.buildReply("hello", "", false)
	if !strings.Contains(got, "收到：hello") {
		t.Errorf("bad fallback reply: %s", got)
	}
	if len(a.ExamplePrompts("en")) != 4 {
		t.Errorf("en prompts=%d", len(a.ExamplePrompts("en")))
	}
	if len(a.ExamplePrompts("zh")) < 4 {
		t.Errorf("zh prompts=%d", len(a.ExamplePrompts("zh")))
	}
}

func covChatService(t *testing.T, h http.HandlerFunc) (*AssistantService, *SessionStore) {
	t.Helper()
	srv := httptest.NewServer(http.HandlerFunc(h))
	t.Cleanup(srv.Close)
	cfg := &config.Config{
		LlmGatewayURL: srv.URL, Nl2SqlURL: srv.URL, SQLGatewayURL: srv.URL, LlmModel: "m",
		SessionDBPath: t.TempDir() + "/a.db",
	}
	store := covNewStore(t)
	return NewAssistantService(store, NewDownstreamProxy(cfg), cfg), store
}

func covDownstreamOk(w http.ResponseWriter, r *http.Request) {
	switch r.URL.Path {
	case "/api/v1/nl2sql/convert":
		_, _ = w.Write([]byte(`{"sql":"SELECT 1","dialect":"ANSI","tables":[],"confidence":0.9}`))
	case "/api/v1/sql/execute":
		_, _ = w.Write([]byte(`{"status":"ok","columns":["a"],"rows":[[1]]}`))
	case "/api/v1/chat/completions":
		_, _ = w.Write([]byte(`{"choices":[{"message":{"content":"LLM reply"}}]}`))
	default:
		w.WriteHeader(http.StatusNotFound)
	}
}

func TestCovChatFullChain(t *testing.T) {
	svc, _ := covChatService(t, covDownstreamOk)
	resp, err := svc.Chat(context.Background(), &ChatRequest{Message: "hi", TenantID: "t1", EnableNl2Sql: true, EnableExec: true})
	if err != nil {
		t.Fatal(err)
	}
	if resp.SessionID == "" || resp.SQL != "SELECT 1" || !resp.Executed || resp.Reply != "LLM reply" {
		t.Fatalf("resp=%+v", resp)
	}
	// 会话与两条消息都已落库
	sess, msgs, err := svc.GetSession("t1", resp.SessionID)
	if err != nil || sess == nil || len(msgs) != 2 {
		t.Fatalf("sess=%v msgs=%d err=%v", sess, len(msgs), err)
	}
}

func TestCovChatInvalidSQLRejected(t *testing.T) {
	svc, _ := covChatService(t, func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"sql":"DROP TABLE users","dialect":"ANSI","tables":[],"confidence":0.9}`))
	})
	resp, err := svc.Chat(context.Background(), &ChatRequest{Message: "hi", TenantID: "t1", EnableNl2Sql: true, EnableExec: true})
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(resp.Reply, "未通过只读校验") || resp.Executed {
		t.Fatalf("resp=%+v", resp)
	}
}

func TestCovChatFallbackWhenLLMFails(t *testing.T) {
	svc, _ := covChatService(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
	})
	resp, err := svc.Chat(context.Background(), &ChatRequest{Message: "hi", TenantID: "t1", EnableNl2Sql: true, EnableExec: true})
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(resp.Reply, "收到：hi") || resp.SQL != "" || resp.Executed {
		t.Fatalf("resp=%+v", resp)
	}
}

func TestCovChatExecFailsIsNonFatal(t *testing.T) {
	svc, _ := covChatService(t, func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/api/v1/nl2sql/convert":
			_, _ = w.Write([]byte(`{"sql":"SELECT 1","dialect":"ANSI","tables":[],"confidence":0.9}`))
		case "/api/v1/sql/execute":
			w.WriteHeader(http.StatusInternalServerError)
		case "/api/v1/chat/completions":
			_, _ = w.Write([]byte(`{"choices":[{"message":{"content":"llm"}}]}`))
		}
	})
	resp, err := svc.Chat(context.Background(), &ChatRequest{Message: "hi", TenantID: "t1", EnableNl2Sql: true, EnableExec: true})
	if err != nil {
		t.Fatal(err)
	}
	if resp.Executed || resp.SQL != "SELECT 1" || resp.Reply != "llm" {
		t.Fatalf("resp=%+v", resp)
	}
}

func TestCovChatNoNl2Sql(t *testing.T) {
	svc, _ := covChatService(t, covDownstreamOk)
	resp, err := svc.Chat(context.Background(), &ChatRequest{Message: "hi", TenantID: "t1", EnableNl2Sql: false, EnableExec: false})
	if err != nil {
		t.Fatal(err)
	}
	if resp.SQL != "" || resp.Executed || resp.Reply != "LLM reply" {
		t.Fatalf("resp=%+v", resp)
	}
}

func TestCovChatExistingSession(t *testing.T) {
	svc, _ := covChatService(t, covDownstreamOk)
	sess, _ := svc.CreateSession("t1", "zh")
	resp, err := svc.Chat(context.Background(), &ChatRequest{SessionID: sess.ID, Message: "hi", TenantID: "t1"})
	if err != nil || resp.SessionID != sess.ID {
		t.Fatalf("resp=%+v err=%v", resp, err)
	}
	// 跨租户给已有会话发消息 → AddMessage 失败 → 报错
	if _, err := svc.Chat(context.Background(), &ChatRequest{SessionID: sess.ID, Message: "x", TenantID: "t2"}); err == nil {
		t.Fatal("cross-tenant chat should fail")
	}
}

func TestCovAssistantDelegation(t *testing.T) {
	svc, _ := covChatService(t, covDownstreamOk)
	s, err := svc.CreateSession("t1", "zh")
	if err != nil || s == nil {
		t.Fatal(err)
	}
	if _, err := svc.ListSessions("t1", 10); err != nil {
		t.Fatal(err)
	}
	if err := svc.PinSession("t1", s.ID, true); err != nil {
		t.Fatal(err)
	}
	if err := svc.RenameSession("t1", s.ID, "x"); err != nil {
		t.Fatal(err)
	}
	msg, err := svc.sessions.AddMessage("t1", s.ID, RoleUser, StatusDone, "m")
	if err != nil {
		t.Fatal(err)
	}
	if err := svc.SetMessageFeedback("t1", msg.ID, "like"); err != nil {
		t.Fatal(err)
	}
	if err := svc.DeleteSession("t1", s.ID); err != nil {
		t.Fatal(err)
	}
	if _, _, err := svc.GetSession("t1", s.ID); err == nil {
		t.Fatal("session should be gone")
	}
}
