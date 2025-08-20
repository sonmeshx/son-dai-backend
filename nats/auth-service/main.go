package main

import (
	"context"
	"fmt"
	"log"
	"runtime"

	"github.com/nats-io/jwt/v2"
	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/micro"
	"github.com/nats-io/nkeys"
)

// Warning! You will want this in a secret store
// of some kind instead of the source code like this
const NKeySeed string = "SAAIRUPUPZ4CZZX4EYX2MF6A3KN7FGI3AQPEVF3HI2JXVNV6DJGSTZGDFE"

// Use your own Auth0 domain and audience here
const Auth0Domain = "meshx.eu.auth0.com"
const Auth0Audience = "https://dai-api.dev.meshx.dev"

func main() {
	nc, err := nats.Connect(nats.DefaultURL, nats.UserInfo("auth", "auth"))
	if err != nil {
		log.Fatal(err)
	}

	kp, err := nkeys.FromSeed([]byte(NKeySeed))
	if err != nil {
		log.Fatal(err)
	}
	

	v, err := NewAuth0Verifier(context.Background(), Auth0Domain, Auth0Audience)
	if err != nil {
		log.Fatal(err)
	}


	auth := NewAuthService(kp, func(req *jwt.AuthorizationRequestClaims) (*jwt.UserClaims, error) {
		log.Println("Received Request")

		aClaims, err := v.VerifyAuth0JWT(req.ConnectOptions.Token)
		if err != nil {
			log.Println("Error verifying Auth0 JWT:", err)
			return nil, err
		}

		log.Printf("Auth0 JWT verified for user: %s", aClaims.Sub)

		// Use the Auth0 subject ID as the user ID
		userId := aClaims.Sub
		if userId == "" {
			return nil, fmt.Errorf("no subject ID found in JWT token")
		}


		// Assign Permissions
		claims := jwt.NewUserClaims(req.UserNkey)
		claims.Audience = "CHAT"
		claims.Name = userId
		claims.Permissions = jwt.Permissions{
			Pub: jwt.Permission{
				Allow: jwt.StringList{
					"$JS.API.INFO", // General JS Info

					// Chat permisions
					fmt.Sprintf("chat.*.%s", userId),            // Publishing chat messages for this user id
					"$JS.API.STREAM.INFO.chat_messages",         // Getting info on chat_messages stream
					"$JS.API.CONSUMER.CREATE.chat_messages.>",   // Creating consumers on chat_messages stream
					"$JS.API.CONSUMER.MSG.NEXT.chat_messages.>", // Creating consumers on chat_messages stream

					// Workspace permissions
					"$JS.API.DIRECT.GET.KV_chat_workspace.>",        // Gets from workspace KV
					"$JS.API.STREAM.INFO.KV_chat_workspace",         // Info about workspace KV
					"$JS.API.CONSUMER.CREATE.KV_chat_workspace.*.>", // Creating consumers/watchers on workspace KV
				},
			},
		}

		return claims, nil
	})

	_, err = micro.AddService(nc, micro.Config{
		Name:        "auth",
		Version:     "0.0.1",
		Description: "Handle authorization of Auth0 jwts for chat applications",
		Endpoint: &micro.EndpointConfig{
			Subject: "$SYS.REQ.USER.AUTH",
			Handler: auth,
		},
	})
	if err != nil {
		log.Fatal(err)
	}

	log.Println("Listening on $SYS.REQ.USER.AUTH...")
	runtime.Goexit()
}
