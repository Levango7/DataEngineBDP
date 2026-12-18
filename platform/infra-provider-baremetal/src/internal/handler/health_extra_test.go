package handler

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/sirupsen/logrus"

	"github.com/Levango7/DataEngineBDP/infra-provider-baremetal/src/internal/middleware"
)

func newHealthRouter(t *testing.T) *gin.Engine {
	t.Helper()
	gin.SetMode(gin.TestMode)
	logger := logrus.NewEntry(logrus.New())
	auth := middleware.NewJWTAuthenticator("test-secret", time.Hour, "test")
	h := NewHealthHandler(auth, nil, "v0.1.0", logger)
	engine := gin.New()
	v1 := engine.Group("/api/v1")
	protected := v1.Group("")
	protected.Use(auth.AuthMiddleware())
	h.RegisterRoutes(v1, protected, engine)
	return engine
}

func TestHealthz_OK(t *testing.T) {
	engine := newHealthRouter(t)
	w := httptest.NewRecorder()
	engine.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/healthz", nil))
	if w.Code != http.StatusOK {
		t.Fatalf("状态码: %d, body=%s", w.Code, w.Body.String())
	}
	if !strings.Contains(w.Body.String(), `"status":"ok"`) {
		t.Fatalf("应含 status=ok: %s", w.Body.String())
	}
}

func TestReadyz_OK(t *testing.T) {
	engine := newHealthRouter(t)
	w := httptest.NewRecorder()
	engine.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/readyz", nil))
	if w.Code != http.StatusOK {
		t.Fatalf("状态码: %d, body=%s", w.Code, w.Body.String())
	}
	if !strings.Contains(w.Body.String(), `"status":"ready"`) {
		t.Fatalf("应含 status=ready: %s", w.Body.String())
	}
}

func TestVersion_OK(t *testing.T) {
	engine := newHealthRouter(t)
	w := httptest.NewRecorder()
	engine.ServeHTTP(w, httptest.NewRequest(http.MethodGet, "/version", nil))
	if w.Code != http.StatusOK {
		t.Fatalf("状态码: %d, body=%s", w.Code, w.Body.String())
	}
	if !strings.Contains(w.Body.String(), `"version":"v0.1.0"`) {
		t.Fatalf("应含 version: %s", w.Body.String())
	}
}
