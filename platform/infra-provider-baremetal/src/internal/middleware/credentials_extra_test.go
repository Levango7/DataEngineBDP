package middleware

import (
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestLoadCredentialConfigWith_Hash(t *testing.T) {
	c, err := LoadCredentialConfigWith("admin",
		"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "")
	require.NoError(t, err)
	assert.Equal(t, "admin", c.Username)
	assert.Equal(t,
		"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
		c.PasswordSHA256)
	assert.False(t, c.DevPasswordSet())
}

func TestLoadCredentialConfigWith_DevPassword(t *testing.T) {
	c, err := LoadCredentialConfigWith("admin", "", "plain")
	require.NoError(t, err)
	assert.True(t, c.DevPasswordSet())
	assert.True(t, c.Verify("admin", "plain"))
}

func TestLoadCredentialConfigWith_DefaultUsername(t *testing.T) {
	c, err := LoadCredentialConfigWith("", "", "plain")
	require.NoError(t, err)
	assert.Equal(t, "admin", c.Username)
}

func TestLoadCredentialConfigWith_Errors(t *testing.T) {
	_, err := LoadCredentialConfigWith("admin", "", "")
	require.Error(t, err)

	_, err = LoadCredentialConfigWith("admin", "abc", "plain")
	require.Error(t, err)

	_, err = LoadCredentialConfigWith("admin", "short", "")
	require.Error(t, err)
}

func TestLoadCredentialConfigWith_BadHex(t *testing.T) {
	_, err := LoadCredentialConfigWith("admin",
		"zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz", "")
	require.Error(t, err)
}
