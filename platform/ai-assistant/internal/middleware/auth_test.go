package middleware

import (
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/golang-jwt/jwt/v5"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

const mwSecret = "middleware-test-signing-key-32b!"

func mwToken(t *testing.T, claims jwt.MapClaims) string {
	t.Helper()
	tok, err := jwt.NewWithClaims(jwt.SigningMethodHS256, claims).
		SignedString([]byte(mwSecret))
	require.NoError(t, err)
	return tok
}

func mwRouter() (*gin.Engine, *string, *string) {
	gin.SetMode(gin.TestMode)
	var tenant, user string
	r := gin.New()
	r.Use(AuthMiddleware())
	r.GET("/ping", func(c *gin.Context) {
		tenant = c.GetString("tenantId")
		user = c.GetString("userId")
		c.Status(http.StatusOK)
	})
	return r, &tenant, &user
}

func TestAuthMiddleware_ValidToken_SetsClaims(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", mwSecret)
	t.Setenv("JWT_ISSUER", "shuqing-bigdata")
	r, tenant, user := mwRouter()

	tok := mwToken(t, jwt.MapClaims{
		"sub":      "user-1",
		"tenantId": "tenant-a",
		"iss":      "shuqing-bigdata",
		"iat":      time.Now().Unix(),
		"exp":      time.Now().Add(time.Hour).Unix(),
	})

	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("Authorization", "Bearer "+tok)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)

	require.Equal(t, http.StatusOK, w.Code)
	assert.Equal(t, "tenant-a", *tenant)
	assert.Equal(t, "user-1", *user)
}

func TestAuthMiddleware_MissingHeader_401(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", mwSecret)
	t.Setenv("JWT_ISSUER", "shuqing-bigdata")
	r, _, _ := mwRouter()

	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestAuthMiddleware_NonBearer_401(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", mwSecret)
	t.Setenv("JWT_ISSUER", "shuqing-bigdata")
	r, _, _ := mwRouter()

	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("Authorization", "Basic abc")
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestAuthMiddleware_InvalidToken_401(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", mwSecret)
	t.Setenv("JWT_ISSUER", "shuqing-bigdata")
	r, _, _ := mwRouter()

	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("Authorization", "Bearer not-a-jwt")
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestAuthMiddleware_ExpiredToken_401(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", mwSecret)
	t.Setenv("JWT_ISSUER", "shuqing-bigdata")
	r, _, _ := mwRouter()

	tok := mwToken(t, jwt.MapClaims{
		"sub":      "user-1",
		"tenantId": "tenant-a",
		"iss":      "shuqing-bigdata",
		"iat":      time.Now().Add(-2 * time.Hour).Unix(),
		"exp":      time.Now().Add(-time.Hour).Unix(),
	})
	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("Authorization", "Bearer "+tok)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestAuthMiddleware_NonHMACAlg_401(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", mwSecret)
	t.Setenv("JWT_ISSUER", "shuqing-bigdata")
	r, _, _ := mwRouter()

	tok, err := jwt.NewWithClaims(jwt.SigningMethodNone, jwt.MapClaims{
		"sub":      "user-1",
		"tenantId": "tenant-a",
		"iss":      "shuqing-bigdata",
		"iat":      time.Now().Unix(),
		"exp":      time.Now().Add(time.Hour).Unix(),
	}).SignedString(jwt.UnsafeAllowNoneSignatureType)
	require.NoError(t, err)

	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("Authorization", "Bearer "+tok)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}

func TestAuthMiddleware_WrongIssuer_401(t *testing.T) {
	t.Setenv("JWT_SIGNING_KEY", mwSecret)
	t.Setenv("JWT_ISSUER", "shuqing-bigdata")
	r, _, _ := mwRouter()

	tok := mwToken(t, jwt.MapClaims{
		"sub":      "user-1",
		"tenantId": "tenant-a",
		"iss":      "other-issuer",
		"iat":      time.Now().Unix(),
		"exp":      time.Now().Add(time.Hour).Unix(),
	})
	req := httptest.NewRequest(http.MethodGet, "/ping", nil)
	req.Header.Set("Authorization", "Bearer "+tok)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	assert.Equal(t, http.StatusUnauthorized, w.Code)
}
