package main

import (
	"crypto/rsa"
	"context"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"math/big"
	"net/http"
	"strings"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

type Auth0Verifier struct {
	domain   string
	audience string
	client   *http.Client
}

type Auth0Claims struct {
	Name          string      `json:"name"`
	Email         string      `json:"email"`
	EmailVerified bool        `json:"email_verified"`
	Picture       string      `json:"picture"`
	Sub           string      `json:"sub"`
	Aud           interface{} `json:"aud"` // Can be string or []string
	Iss           string      `json:"iss"`
	Exp           int64       `json:"exp"`
	Iat           int64       `json:"iat"`
}

// Implement jwt.Claims interface methods
func (c *Auth0Claims) GetExpirationTime() (*jwt.NumericDate, error) {
	return jwt.NewNumericDate(time.Unix(c.Exp, 0)), nil
}

func (c *Auth0Claims) GetNotBefore() (*jwt.NumericDate, error) {
	return nil, nil
}

func (c *Auth0Claims) GetIssuedAt() (*jwt.NumericDate, error) {
	return jwt.NewNumericDate(time.Unix(c.Iat, 0)), nil
}

func (c *Auth0Claims) GetIssuer() (string, error) {
	return c.Iss, nil
}

func (c *Auth0Claims) GetSubject() (string, error) {
	return c.Sub, nil
}

func (c *Auth0Claims) GetAudience() (jwt.ClaimStrings, error) {
	switch aud := c.Aud.(type) {
	case string:
		return jwt.ClaimStrings{aud}, nil
	case []interface{}:
		// Convert []interface{} to []string
		audStrings := make([]string, len(aud))
		for i, v := range aud {
			if str, ok := v.(string); ok {
				audStrings[i] = str
			} else {
				return nil, fmt.Errorf("invalid audience type at index %d", i)
			}
		}
		return jwt.ClaimStrings(audStrings), nil
	case []string:
		return jwt.ClaimStrings(aud), nil
	default:
		return nil, fmt.Errorf("unexpected audience type: %T", c.Aud)
	}
}

func NewAuth0Verifier(ctx context.Context, domain, audience string) (*Auth0Verifier, error) {
	if domain == "" {
		return nil, fmt.Errorf("domain cannot be empty")
	}
	if audience == "" {
		return nil, fmt.Errorf("audience cannot be empty")
	}

	// Ensure domain starts with https://
	if !strings.HasPrefix(domain, "https://") {
		domain = "https://" + domain
	}

	return &Auth0Verifier{
		domain:   domain,
		audience: audience,
		client:   &http.Client{Timeout: 10 * time.Second},
	}, nil
}

// Verifies that the JWT token was signed by Auth0 and is valid.
// Returns the claims embedded with the token
func (v *Auth0Verifier) VerifyAuth0JWT(token string) (*Auth0Claims, error) {
	// Parse the token without verification first to get the header
	unverifiedToken, _, err := new(jwt.Parser).ParseUnverified(token, &Auth0Claims{})
	if err != nil {
		return nil, fmt.Errorf("failed to parse token: %w", err)
	}
	
	// Get the key ID from the header
	kid, ok := unverifiedToken.Header["kid"].(string)
	if !ok {
		return nil, fmt.Errorf("kid header not found in token")
	}

	// Fetch the public key from Auth0's JWKS endpoint
	publicKey, err := v.fetchPublicKey(context.Background(), kid)
	if err != nil {
		return nil, fmt.Errorf("failed to fetch public key: %w", err)
	}

	// Parse and verify the token
	parsedToken, err := jwt.ParseWithClaims(token, &Auth0Claims{}, func(token *jwt.Token) (interface{}, error) {
		// Verify the signing method
		if _, ok := token.Method.(*jwt.SigningMethodRSA); !ok {
			return nil, fmt.Errorf("unexpected signing method: %v", token.Header["alg"])
		}
		return publicKey, nil
	}, jwt.WithValidMethods([]string{"RS256"}))

	if err != nil {
		return nil, fmt.Errorf("failed to verify token: %w", err)
	}

	if !parsedToken.Valid {
		return nil, fmt.Errorf("invalid token")
	}

	claims, ok := parsedToken.Claims.(*Auth0Claims)
	if !ok {
		return nil, fmt.Errorf("failed to extract claims")
	}

	// Verify the issuer
	expectedIssuer := v.domain + "/"
	if claims.Iss != expectedIssuer {
		return nil, fmt.Errorf("invalid issuer: expected %s, got %s", expectedIssuer, claims.Iss)
	}

	// Verify the audience
	audValid := false
	switch aud := claims.Aud.(type) {
	case string:
		audValid = aud == v.audience
	case []interface{}:
		for _, a := range aud {
			if str, ok := a.(string); ok && str == v.audience {
				audValid = true
				break
			}
		}
	case []string:
		for _, a := range aud {
			if a == v.audience {
				audValid = true
				break
			}
		}
	}
	
	if !audValid {
		return nil, fmt.Errorf("invalid audience: expected %s, got %v", v.audience, claims.Aud)
	}

	// Check if token is expired
	if claims.Exp < time.Now().Unix() {
		return nil, fmt.Errorf("token has expired")
	}

	return claims, nil
}

func (v *Auth0Verifier) fetchPublicKey(ctx context.Context, kid string) (interface{}, error) {
	// Fetch the JWKS from Auth0
	resp, err := v.client.Get(v.domain + "/.well-known/jwks.json")
	if err != nil {
		return nil, fmt.Errorf("failed to fetch JWKS: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("failed to fetch JWKS: status %d", resp.StatusCode)
	}

	var jwks struct {
		Keys []struct {
			Kid string `json:"kid"`
			Kty string `json:"kty"`
			Use string `json:"use"`
			Alg string `json:"alg"`
			N   string `json:"n"`
			E   string `json:"e"`
		} `json:"keys"`
	}

	if err := json.NewDecoder(resp.Body).Decode(&jwks); err != nil {
		return nil, fmt.Errorf("failed to decode JWKS: %w", err)
	}

	// Find the key with matching kid
	for _, key := range jwks.Keys {
		if key.Kid != kid {
			continue
		}

		if key.Kty != "RSA" {
			return nil, fmt.Errorf("unsupported kty: %s", key.Kty)
		}
		if key.Use != "sig" {
			return nil, fmt.Errorf("unsupported use: %s", key.Use)
		}

		// Decode base64url without padding for modulus and exponent
		nBytes, err := base64.RawURLEncoding.DecodeString(key.N)
		if err != nil {
			return nil, fmt.Errorf("failed to decode modulus n: %w", err)
		}
		eBytes, err := base64.RawURLEncoding.DecodeString(key.E)
		if err != nil {
			return nil, fmt.Errorf("failed to decode exponent e: %w", err)
		}

		n := new(big.Int).SetBytes(nBytes)
		e := 0
		for _, b := range eBytes {
			e = e<<8 | int(b)
		}
		if e <= 0 {
			return nil, fmt.Errorf("invalid exponent value")
		}

		pubKey := &rsa.PublicKey{N: n, E: e}
		return pubKey, nil
	}

	return nil, fmt.Errorf("key with kid %s not found in JWKS", kid)
}
