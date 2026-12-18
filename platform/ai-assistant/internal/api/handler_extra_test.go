package api

import (
	"encoding/json"
	"net/http"
	"strings"
	"testing"
)

func covParseID(t *testing.T, body []byte) string {
	t.Helper()
	var m map[string]interface{}
	if err := json.Unmarshal(body, &m); err != nil {
		t.Fatalf("parse session: %v body=%s", err, body)
	}
	id, _ := m["id"].(string)
	if id == "" {
		t.Fatalf("no id in %s", body)
	}
	return id
}

func TestCovSessionsCrudAndManage(t *testing.T) {
	router := buildTestRouter(t, nil)
	tok := makeTestToken(t, "tenant-a")

	w := doJSON(router, http.MethodPost, "/api/v1/ai-assistant/sessions", tok, `{"locale":"en"}`)
	if w.Code != http.StatusOK {
		t.Fatalf("create=%d %s", w.Code, w.Body.String())
	}
	id := covParseID(t, w.Body.Bytes())

	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/sessions", tok, "")
	if w.Code != http.StatusOK || !strings.Contains(w.Body.String(), id) {
		t.Fatalf("list=%d %s", w.Code, w.Body.String())
	}
	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/sessions/"+id, tok, "")
	if w.Code != http.StatusOK || !strings.Contains(w.Body.String(), "messages") {
		t.Fatalf("get=%d %s", w.Code, w.Body.String())
	}
	// 跨租户不可见
	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/sessions/"+id, makeTestToken(t, "tenant-b"), "")
	if w.Code != http.StatusNotFound {
		t.Fatalf("cross-tenant get=%d", w.Code)
	}

	w = doJSON(router, http.MethodPost, "/api/v1/ai-assistant/sessions/"+id+"/pin", tok, `{"pinned":true}`)
	if w.Code != http.StatusOK {
		t.Fatalf("pin=%d %s", w.Code, w.Body.String())
	}
	w = doJSON(router, http.MethodPost, "/api/v1/ai-assistant/sessions/"+id+"/rename", tok, `{"title":"新标题"}`)
	if w.Code != http.StatusOK {
		t.Fatalf("rename=%d", w.Code)
	}
	w = doJSON(router, http.MethodPost, "/api/v1/ai-assistant/sessions/"+id+"/rename", tok, `{"title":""}`)
	if w.Code != http.StatusBadRequest {
		t.Fatalf("rename empty=%d", w.Code)
	}
	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/sessions/"+id, tok, "")
	if !strings.Contains(w.Body.String(), "新标题") {
		t.Fatalf("title not persisted: %s", w.Body.String())
	}

	w = doJSON(router, http.MethodDelete, "/api/v1/ai-assistant/sessions/"+id, tok, "")
	if w.Code != http.StatusOK {
		t.Fatalf("delete=%d", w.Code)
	}
	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/sessions/"+id, tok, "")
	if w.Code != http.StatusNotFound {
		t.Fatalf("get after delete=%d", w.Code)
	}
}

func TestCovSessionsNoTenant403(t *testing.T) {
	router := buildTestRouter(t, nil)
	tok := makeTestToken(t, "")
	for _, c := range []struct{ method, path, body string }{
		{http.MethodGet, "/api/v1/ai-assistant/sessions", ""},
		{http.MethodPost, "/api/v1/ai-assistant/sessions", "{}"},
		{http.MethodGet, "/api/v1/ai-assistant/sessions/x", ""},
		{http.MethodDelete, "/api/v1/ai-assistant/sessions/x", ""},
		{http.MethodPost, "/api/v1/ai-assistant/sessions/x/pin", `{"pinned":true}`},
		{http.MethodPost, "/api/v1/ai-assistant/sessions/x/rename", `{"title":"t"}`},
		{http.MethodPost, "/api/v1/ai-assistant/messages/x/feedback", `{"feedback":"like"}`},
		{http.MethodPost, "/api/v1/ai-assistant/nl2sql", `{"query":"q"}`},
	} {
		w := doJSON(router, c.method, c.path, tok, c.body)
		if w.Code != http.StatusForbidden {
			t.Errorf("%s %s → %d", c.method, c.path, w.Code)
		}
	}
}

func TestCovExamplePromptsAndDatasources(t *testing.T) {
	router := buildTestRouter(t, nil)
	tok := makeTestToken(t, "tenant-a")
	w := doJSON(router, http.MethodGet, "/api/v1/ai-assistant/example-prompts", tok, "")
	if w.Code != http.StatusOK || !strings.Contains(w.Body.String(), "订单") {
		t.Fatalf("zh prompts=%d %s", w.Code, w.Body.String())
	}
	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/example-prompts?locale=en", tok, "")
	if w.Code != http.StatusOK || !strings.Contains(w.Body.String(), "order volume") {
		t.Fatalf("en prompts=%d %s", w.Code, w.Body.String())
	}
	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/superset/datasources", tok, "")
	if w.Code != http.StatusOK || !strings.Contains(w.Body.String(), "ds-orders") {
		t.Fatalf("datasources=%d %s", w.Code, w.Body.String())
	}
}

func TestCovStaticEndpoints(t *testing.T) {
	router := buildTestRouter(t, nil)
	tok := makeTestToken(t, "tenant-a")
	for path, want := range map[string]string{
		"/api/v1/ai-assistant/recommend-chart": "recommendations",
		"/api/v1/ai-assistant/summarize":       "summary",
		"/api/v1/ai-assistant/dashboard":       "dashboardId",
	} {
		w := doJSON(router, http.MethodPost, path, tok, "{}")
		if w.Code != http.StatusOK || !strings.Contains(w.Body.String(), want) {
			t.Errorf("%s → %d %s", path, w.Code, w.Body.String())
		}
	}
}

func TestCovChatAndFeedback(t *testing.T) {
	router := buildTestRouter(t, nil)
	tok := makeTestToken(t, "tenant-a")
	w := doJSON(router, http.MethodPost, "/api/v1/ai-assistant/chat", tok,
		`{"message":"hi","enableNl2Sql":false,"enableExec":false}`)
	if w.Code != http.StatusOK {
		t.Fatalf("chat=%d %s", w.Code, w.Body.String())
	}
	var resp struct {
		SessionID string `json:"sessionId"`
		Reply     string `json:"reply"`
	}
	_ = json.Unmarshal(w.Body.Bytes(), &resp)
	if resp.SessionID == "" || resp.Reply == "" {
		t.Fatalf("chat resp=%s", w.Body.String())
	}
	w = doJSON(router, http.MethodGet, "/api/v1/ai-assistant/sessions/"+resp.SessionID, tok, "")
	if w.Code != http.StatusOK {
		t.Fatalf("get session=%d", w.Code)
	}
	var detail struct {
		Messages []struct {
			ID string `json:"id"`
		} `json:"messages"`
	}
	_ = json.Unmarshal(w.Body.Bytes(), &detail)
	if len(detail.Messages) != 2 {
		t.Fatalf("messages=%d body=%s", len(detail.Messages), w.Body.String())
	}
	msgID := detail.Messages[0].ID
	w = doJSON(router, http.MethodPost, "/api/v1/ai-assistant/messages/"+msgID+"/feedback", tok, `{"feedback":"like"}`)
	if w.Code != http.StatusOK {
		t.Fatalf("feedback=%d %s", w.Code, w.Body.String())
	}
	w = doJSON(router, http.MethodPost, "/api/v1/ai-assistant/messages/"+msgID+"/feedback", tok, `{"feedback":"bad"}`)
	if w.Code != http.StatusBadRequest {
		t.Fatalf("bad feedback=%d", w.Code)
	}
	w = doJSON(router, http.MethodPost, "/api/v1/ai-assistant/messages/"+msgID+"/feedback", makeTestToken(t, "tenant-b"), `{"feedback":"like"}`)
	if w.Code != http.StatusInternalServerError {
		t.Fatalf("cross-tenant feedback=%d %s", w.Code, w.Body.String())
	}
}

func TestCovChatBadJSONAndTenantMismatch(t *testing.T) {
	router := buildTestRouter(t, nil)
	tok := makeTestToken(t, "tenant-a")
	w := doJSON(router, http.MethodPost, "/api/v1/ai-assistant/chat", tok, "{")
	if w.Code != http.StatusBadRequest {
		t.Fatalf("bad json=%d", w.Code)
	}
	w = doJSON(router, http.MethodPost, "/api/v1/ai-assistant/chat", tok, `{"message":"hi","tenantId":"another"}`)
	if w.Code != http.StatusForbidden {
		t.Fatalf("tenant mismatch=%d", w.Code)
	}
}
