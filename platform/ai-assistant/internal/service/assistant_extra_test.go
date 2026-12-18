package service

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/Levango7/DataEngineBDP/ai-assistant/internal/config"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestAssistantService_ExamplePrompts(t *testing.T) {
	svc := NewAssistantService(nil, nil, nil)
	zh := svc.ExamplePrompts("zh")
	assert.NotEmpty(t, zh)
	en := svc.ExamplePrompts("en")
	assert.NotEmpty(t, en)
	assert.Len(t, en, 4)
	assert.NotEqual(t, zh, en)
}

func TestAssistantService_BuildReply(t *testing.T) {
	svc := NewAssistantService(nil, nil, nil)

	withSQL := svc.buildReply("q", "SELECT 1", true)
	assert.Contains(t, withSQL, "SELECT 1")
	assert.Contains(t, withSQL, "查询已执行")

	noExec := svc.buildReply("q", "SELECT 1", false)
	assert.Contains(t, noExec, "SELECT 1")
	assert.NotContains(t, noExec, "查询已执行")

	fallback := svc.buildReply("q", "", false)
	assert.Contains(t, fallback, "收到：")
}

func TestAssistantService_Delegates(t *testing.T) {
	store := newIsoStore(t)
	svc := NewAssistantService(store, nil, nil)

	sess, err := svc.CreateSession("tenant-d", "zh")
	require.NoError(t, err)

	list, err := svc.ListSessions("tenant-d", 10)
	require.NoError(t, err)
	assert.Len(t, list, 1)

	got, msgs, err := svc.GetSession("tenant-d", sess.ID)
	require.NoError(t, err)
	assert.Equal(t, sess.ID, got.ID)
	assert.Empty(t, msgs)

	require.NoError(t, svc.PinSession("tenant-d", sess.ID, true))
	require.NoError(t, svc.RenameSession("tenant-d", sess.ID, "标题"))
	require.NoError(t, svc.DeleteSession("tenant-d", sess.ID))
	_, _, err = svc.GetSession("tenant-d", sess.ID)
	assert.Error(t, err)
}

func TestAssistant_Chat_LlmGatewayReply(t *testing.T) {
	store := newIsoStore(t)
	llm := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"choices":[{"message":{"content":"LLM 润色回复"}}]}`)
	}))
	defer llm.Close()

	cfg := &config.Config{LlmGatewayURL: llm.URL}
	svc := NewAssistantService(store, NewDownstreamProxy(cfg), cfg)

	resp, err := svc.Chat(context.Background(), &ChatRequest{
		Message: "你好", TenantID: "tenant-llm",
		EnableNl2Sql: false, EnableExec: false,
	})
	require.NoError(t, err)
	assert.Equal(t, "LLM 润色回复", resp.Reply)
}

func TestAssistant_Chat_LlmEmpty_Fallback(t *testing.T) {
	store := newIsoStore(t)
	llm := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		fmt.Fprint(w, `{"choices":[{"message":{"content":""}}]}`)
	}))
	defer llm.Close()

	cfg := &config.Config{LlmGatewayURL: llm.URL}
	svc := NewAssistantService(store, NewDownstreamProxy(cfg), cfg)

	resp, err := svc.Chat(context.Background(), &ChatRequest{
		Message: "你好", TenantID: "tenant-llm",
		EnableNl2Sql: false, EnableExec: false,
	})
	require.NoError(t, err)
	assert.Contains(t, resp.Reply, "收到：")
}
