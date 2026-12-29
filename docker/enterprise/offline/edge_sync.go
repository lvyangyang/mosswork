// edge-sync runs in the Edge health check. Only authenticated addresses
// become nginx directives. A failed fetch leaves the last good file intact.
package main

import (
	"bytes"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/netip"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

func mac(key []byte, text string) string {
	h := hmac.New(sha256.New, key)
	h.Write([]byte(text))
	return hex.EncodeToString(h.Sum(nil))
}

func discover(control string, key []byte) (string, error) {
	raw := make([]byte, 16)
	if _, err := rand.Read(raw); err != nil {
		return "", err
	}
	nonce := hex.EncodeToString(raw)
	request, err := json.Marshal(map[string]string{"nonce": nonce, "proof": mac(key, "request:"+nonce)})
	if err != nil {
		return "", err
	}
	client := http.Client{
		Timeout:       2 * time.Second,
		Transport:     &http.Transport{},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	res, err := client.Post("http://"+control+"/_cluster/edge/webs", "application/json", bytes.NewReader(request))
	if err != nil {
		return "", err
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return "", fmt.Errorf("Control returned %d", res.StatusCode)
	}
	var reply struct {
		Peers     *string
		Signature string
	}
	err = json.NewDecoder(io.LimitReader(res.Body, 65536)).Decode(&reply)
	if err != nil || reply.Peers == nil || !hmac.Equal([]byte(reply.Signature), []byte(mac(key, "response:"+nonce+":"+*reply.Peers))) {
		return "", errors.New("invalid discovery response")
	}
	return *reply.Peers, nil
}

func directives(peers, reserved string) ([]byte, error) {
	if peers == "" {
		// A verified empty list differs from an initial, unverified file.
		return []byte("# no ready Web nodes\n"), nil
	}
	var lines bytes.Buffer
	seen := map[string]bool{}
	for _, addr := range strings.Split(reserved, ",") {
		seen[addr] = true
	}
	for _, addr := range strings.Split(peers, ",") {
		parsed, err := netip.ParseAddrPort(addr)
		if err != nil || !parsed.Addr().Is4() || !parsed.Addr().IsPrivate() || parsed.Port() == 0 || parsed.String() != addr || seen[addr] {
			return nil, errors.New("invalid Web address")
		}
		seen[addr] = true
		fmt.Fprintf(&lines, "server %s max_fails=1 fail_timeout=10s;\n", addr)
	}
	return lines.Bytes(), nil
}

func replace(path string, data []byte) error {
	f, err := os.CreateTemp(filepath.Dir(path), ".peers-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, writeErr := f.Write(data)
	err = f.Close()
	if writeErr != nil {
		return writeErr
	}
	if err != nil {
		return err
	}
	return os.Rename(f.Name(), path)
}

func update(path string, next []byte, reload func() error) error {
	old, err := os.ReadFile(path)
	if err != nil || bytes.Equal(old, next) {
		return err
	}
	if err := replace(path, next); err != nil {
		return err
	}
	if err := reload(); err != nil {
		if rollback := replace(path, old); rollback != nil {
			return rollback
		}
		return err
	}
	return nil
}

func reload() error {
	if err := exec.Command("nginx", "-t").Run(); err != nil {
		return err
	}
	return exec.Command("nginx", "-s", "reload").Run()
}

func synchronize(path string, key []byte, reloadNginx func() error) error {
	peers, err := discover(os.Getenv("EDGE_CONTROL"), key)
	if err != nil {
		if cached, statErr := os.Stat(path); statErr != nil || cached.Size() == 0 {
			return err
		}
		fmt.Fprintln(os.Stderr, "Keeping cached Web addresses:", err)
		return nil
	}
	data, err := directives(peers, os.Getenv("EDGE_RESERVED"))
	if err != nil {
		return err
	}
	return update(path, data, reloadNginx)
}

func run() error {
	key, err := os.ReadFile(os.Getenv("EDGE_KEY_FILE"))
	if err != nil {
		return err
	}
	return synchronize("/run/moss-edge/peers.conf", key, reload)
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
