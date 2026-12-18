package middleware

import (
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/golang-jwt/jwt/v5"
)

const covAuthSecret = "unit-test-signing-key-at-least-32-bytes!"
const covAuthIssuer = "shuqing-bigdata"

func covAuthRouter(t *testing.T) *gin.Engine {
	t.Helper()
	t.Setenv("JWT_SIGNING_KEY", covAuthSecret)
	t.Setenv("JWT_ISSUER", covAuthIssuer)
	gin.SetMode(gin.TestMode)
	r := gin.New()
	r.GET("/x", AuthMiddleware(), func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"tenantId": c.GetString("tenantId"), "userId": c.GetString("userId")})
	})
	return r
}

func covToken(t *testing.T, claims jwt.MapClaims) string {
	t.Helper()
	tok := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	s, err := tok.SignedString([]byte(covAuthSecret))
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func covClaims() jwt.MapClaims {
	now := time.Now()
	return jwt.MapClaims{
		"sub": "u-1", "tenantId": "tenant-a", "iss": covAuthIssuer,
		"iat": now.Unix(), "exp": now.Add(time.Hour).Unix(),
	}
}

func TestCovAuthValidToken(t *testing.T) {
	r := covAuthRouter(t)
	req := httptest.NewRequest(http.MethodGet, "/x", nil)
	req.Header.Set("Authorization", "Bearer "+covToken(t, covClaims()))
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	if w.Code != http.StatusOK {
		t.Fatalf("code=%d body=%s", w.Code, w.Body.String())
	}
	if !contains(w.Body.String(), "tenant-a") || !contains(w.Body.String(), "u-1") {
		t.Fatalf("claims not propagated: %s", w.Body.String())
	}
}

func TestCovAuthMissingOrNonBearer(t *testing.T) {
	r := covAuthRouter(t)
	for _, hdr := range []string{"", "Basic abc"} {
		req := httptest.NewRequest(http.MethodGet, "/x", nil)
		if hdr != "" {
			req.Header.Set("Authorization", hdr)
		}
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
		if w.Code != http.StatusUnauthorized {
			t.Errorf("hdr=%q code=%d", hdr, w.Code)
		}
	}
}

func TestCovAuthInvalidTokens(t *testing.T) {
	r := covAuthRouter(t)

	expired := covClaims()
	expired["exp"] = time.Now().Add(-time.Hour).Unix()
	wrongIssuer := covClaims()
	wrongIssuer["iss"] = "other-issuer"
	noExp := covClaims()
	delete(noExp, "exp")

	algNone := jwt.NewWithClaims(jwt.SigningMethodNone, covClaims())
	algNoneStr, _ := algNone.SignedString(jwt.UnsafeAllowNoneSignatureType)

	wrongSig := jwt.NewWithClaims(jwt.SigningMethodHS256, covClaims())
	wrongSigStr, _ := wrongSig.SignedString([]byte("another-signing-key-at-least-32-bytes!!"))

	cases := map[string]string{
		"garbage":       "not-a-token",
		"expired":       covToken(t, expired),
		"wrong-issuer":  covToken(t, wrongIssuer),
		"no-exp":        covToken(t, noExp),
		"alg-none":      algNoneStr,
		"wrong-signing": wrongSigStr,
	}
	for name, tok := range cases {
		req := httptest.NewRequest(http.MethodGet, "/x", nil)
		req.Header.Set("Authorization", "Bearer "+tok)
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
		if w.Code != http.StatusUnauthorized {
			t.Errorf("%s: code=%d body=%s", name, w.Code, w.Body.String())
		}
	}
}

func TestCovAuthEmptyTenantStillPasses(t *testing.T) {
	r := covAuthRouter(t)
	claims := covClaims()
	claims["tenantId"] = ""
	req := httptest.NewRequest(http.MethodGet, "/x", nil)
	req.Header.Set("Authorization", "Bearer "+covToken(t, claims))
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	if w.Code != http.StatusOK {
		t.Fatalf("code=%d", w.Code)
	}
}

func contains(s, sub string) bool {
	return len(s) >= len(sub) && (len(sub) == 0 || indexOf(s, sub) >= 0)
}

func indexOf(s, sub string) int {
	for i := 0; i+len(sub) <= len(s); i++ {
		if s[i:i+len(sub)] == sub {
			return i
		}
	}
	return -1
}
