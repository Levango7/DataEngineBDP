package cmd

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"

	"github.com/Levango7/DataEngineBDP/dqctl/internal/client"
)

func TestQueryComponentHealth_StatusField(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, `{"status":"UP"}`)
	}))
	defer srv.Close()
	c := client.NewClient(srv.URL, "tenant-001", "test-token")

	status, err := queryComponentHealth(c, "/api/v1/health")
	require.NoError(t, err)
	assert.Equal(t, "UP", status)
}

func TestQueryComponentHealth_EmptyStatus_DefaultsHealthy(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, `{"status":""}`)
	}))
	defer srv.Close()
	c := client.NewClient(srv.URL, "tenant-001", "test-token")

	status, err := queryComponentHealth(c, "/api/v1/health")
	require.NoError(t, err)
	assert.Equal(t, "healthy", status)
}

func TestQueryComponentHealth_HTTPError(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusInternalServerError)
	}))
	defer srv.Close()
	c := client.NewClient(srv.URL, "tenant-001", "test-token")

	_, err := queryComponentHealth(c, "/api/v1/health")
	require.Error(t, err)
	assert.Contains(t, err.Error(), "HTTP 500")
}

func TestQueryComponentHealth_BadJSON(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, `not-json`)
	}))
	defer srv.Close()
	c := client.NewClient(srv.URL, "tenant-001", "test-token")

	_, err := queryComponentHealth(c, "/api/v1/health")
	require.Error(t, err)
	assert.Contains(t, err.Error(), "解析健康响应失败")
}

func TestRunStatus_WithClient(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, `{"status":"UP"}`)
	}))
	defer srv.Close()
	withClient(t, srv.URL)

	out, err := captureOutput(t, func() error {
		return runStatus(statusCmd, nil)
	})
	require.NoError(t, err)
	assert.Contains(t, out, "COMPONENT")
	assert.Contains(t, out, "UP")
}

func TestRunStatus_Unreachable(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	srv.Close()
	withClient(t, srv.URL)

	out, err := captureOutput(t, func() error {
		return runStatus(statusCmd, nil)
	})
	require.NoError(t, err)
	assert.Contains(t, out, "unreachable")
}
