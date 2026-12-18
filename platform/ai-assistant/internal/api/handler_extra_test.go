package api

import (
	"encoding/json"
	"net/http"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestCreateSession_OK(t *testing.T) {
	router := buildTestRouter(t, nil)
	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", makeTestToken(t, "tenant-a"), `{"locale":"zh"}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "id")
}

func TestGetSession_OK(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")

	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", token, `{"locale":"zh"}`)
	var sess map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &sess))
	id, _ := sess["id"].(string)

	w = doJSON(router, http.MethodGet,
		"/api/v1/ai-assistant/sessions/"+id, token, "")
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	var got map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &got))
	assert.Equal(t, id, got["session"].(map[string]interface{})["id"])
}

func TestDeleteSession_OK(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")
	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", token, `{"locale":"zh"}`)
	var sess map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &sess))
	id, _ := sess["id"].(string)

	w = doJSON(router, http.MethodDelete,
		"/api/v1/ai-assistant/sessions/"+id, token, "")
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "deleted")
}

func TestPinSession_OK(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")
	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", token, `{"locale":"zh"}`)
	var sess map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &sess))
	id, _ := sess["id"].(string)

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions/"+id+"/pin", token, `{"pinned":true}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "ok")
}

func TestRenameSession_OK(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")
	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", token, `{"locale":"zh"}`)
	var sess map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &sess))
	id, _ := sess["id"].(string)

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions/"+id+"/rename", token, `{"title":"新标题"}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "ok")

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions/"+id+"/rename", token, `{"title":""}`)
	assert.Equal(t, http.StatusBadRequest, w.Code)
}

func TestMessageFeedback(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")

	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", token, `{"locale":"zh"}`)
	var sess map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &sess))
	id, _ := sess["id"].(string)

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/chat", token,
		`{"message":"hi","sessionId":"`+id+`"}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())

	w = doJSON(router, http.MethodGet,
		"/api/v1/ai-assistant/sessions/"+id, token, "")
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	var got map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &got))
	msgs := got["messages"].([]interface{})
	require.NotEmpty(t, msgs)
	msgID := msgs[0].(map[string]interface{})["id"].(string)

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/messages/"+msgID+"/feedback",
		token, `{"feedback":"like"}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "ok")

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/messages/"+msgID+"/feedback",
		token, `{"feedback":"bogus"}`)
	assert.Equal(t, http.StatusBadRequest, w.Code)
}

func TestExamplePrompts(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")

	w := doJSON(router, http.MethodGet,
		"/api/v1/ai-assistant/example-prompts?locale=zh", token, "")
	require.Equal(t, http.StatusOK, w.Code)
	var zh []string
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &zh))
	assert.NotEmpty(t, zh)

	w = doJSON(router, http.MethodGet,
		"/api/v1/ai-assistant/example-prompts?locale=en", token, "")
	require.Equal(t, http.StatusOK, w.Code)
	var en []string
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &en))
	assert.Len(t, en, 4)
}

func TestListSupersetDatasources(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")
	w := doJSON(router, http.MethodGet,
		"/api/v1/ai-assistant/superset/datasources", token, "")
	require.Equal(t, http.StatusOK, w.Code)
	var arr []map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &arr))
	assert.Len(t, arr, 4)
}

func TestRecommendChart_Summarize_Dashboard(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "tenant-a")

	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/recommend-chart", token, `{}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "bar")

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/summarize", token, `{}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "summary")

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/dashboard", token, `{}`)
	require.Equal(t, http.StatusOK, w.Code, w.Body.String())
	assert.Contains(t, w.Body.String(), "dashboardId")
}

func TestSessionRoutes_NoTenant_403(t *testing.T) {
	router := buildTestRouter(t, nil)
	token := makeTestToken(t, "")

	w := doJSON(router, http.MethodGet,
		"/api/v1/ai-assistant/sessions", token, "")
	assert.Equal(t, http.StatusForbidden, w.Code)

	w = doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", token, `{"locale":"zh"}`)
	assert.Equal(t, http.StatusForbidden, w.Code)
}

func TestSessionRoutes_TenantMismatch(t *testing.T) {
	router := buildTestRouter(t, nil)

	w := doJSON(router, http.MethodPost,
		"/api/v1/ai-assistant/sessions", makeTestToken(t, "tenant-a"), `{"locale":"zh"}`)
	var sess map[string]interface{}
	require.NoError(t, json.Unmarshal(w.Body.Bytes(), &sess))
	id, _ := sess["id"].(string)

	w = doJSON(router, http.MethodGet,
		"/api/v1/ai-assistant/sessions/"+id, makeTestToken(t, "tenant-b"), "")
	assert.Equal(t, http.StatusNotFound, w.Code)

	w = doJSON(router, http.MethodDelete,
		"/api/v1/ai-assistant/sessions/"+id, makeTestToken(t, "tenant-b"), "")
	assert.Equal(t, http.StatusInternalServerError, w.Code)
}
