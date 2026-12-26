// Duet serves its controls to a local browser. Only the OS audio engine handles
// device routing. No sound samples leave the computer.
package main

import (
	"context"
	"crypto/rand"
	"embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"runtime"
	"sync"
	"time"
)

//go:embed web
var assets embed.FS

type output struct {
	ID        string `json:"id"`
	Name      string `json:"name"`
	Level     int    `json:"level"` // -1 when the device has fixed volume
	Muted     bool   `json:"muted"`
	Connected bool   `json:"connected"`
	Primary   bool   `json:"primary"`
}

type state struct {
	Devices  []output `json:"devices"`
	Active   []string `json:"active"`
	Platform string   `json:"platform"`
	Message  string   `json:"message"`
}
type command struct {
	Action string   `json:"action"`
	Pair   []string `json:"pair"`
	ID     string   `json:"id"`
	Level  int      `json:"level"`
}
type backend interface {
	handle(command) (state, error)
	close()
}

func launch(tool string, arg ...string) error {
	child := exec.Command(tool, arg...)
	if err := child.Start(); err != nil {
		return err
	}
	go child.Wait()
	return nil
}

func openPage(page string) error {
	switch runtime.GOOS {
	case "windows":
		return launch("rundll32.exe", "url.dll,FileProtocolHandler", page)
	case "darwin":
		return launch("/usr/bin/open", page)
	default:
		return launch("xdg-open", page)
	}
}
func validate(c command) error {
	switch c.Action {
	case "status", "stop", "settings", "sound", "test", "reconnect":
		return nil
	case "start":
		if len(c.Pair) == 2 && c.Pair[0] != "" && c.Pair[1] != "" && c.Pair[0] != c.Pair[1] {
			return nil
		}
	case "volume", "unmute":
		if c.ID != "" && c.Level >= 0 && c.Level <= 100 {
			return nil
		}
	}
	return errors.New("Choose two different outputs and check the volume.")
}

func main() {
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	host := listener.Addr().String()
	var key [24]byte
	if _, err = rand.Read(key[:]); err != nil {
		panic(err)
	}
	path := "/" + hex.EncodeToString(key[:]) + "/"
	origin := "http://" + host
	ui, err := fs.Sub(assets, "web")
	if err != nil {
		panic(err)
	}
	ctx, quit := signal.NotifyContext(context.Background(), os.Interrupt)
	defer quit()
	engine := newEngine()
	var lock sync.Mutex
	defer func() { lock.Lock(); defer lock.Unlock(); engine.close() }()
	mux := http.NewServeMux()
	mux.Handle(path, http.StripPrefix(path, http.FileServer(http.FS(ui))))
	mux.HandleFunc(path+"control", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "POST" || r.Header.Get("Origin") != origin || r.Header.Get("Content-Type") != "application/json" {
			http.Error(w, "Only local Duet controls are allowed.", http.StatusForbidden)
			return
		}
		var c command
		body, readErr := io.ReadAll(http.MaxBytesReader(w, r.Body, 8192))
		if readErr != nil || json.Unmarshal(body, &c) != nil || validate(c) != nil {
			http.Error(w, "Invalid action", 400)
			return
		}
		lock.Lock()
		defer lock.Unlock()
		report, err := engine.handle(c)
		report.Platform = runtime.GOOS
		if err != nil {
			report.Message = err.Error()
		}
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(report)
	})
	// An open event stream survives timer throttling in minimized browser tabs.
	// A brief grace period allows the user to refresh without losing audio.
	var clients sync.Mutex
	views := 0
	idle := time.AfterFunc(90*time.Second, quit)
	mux.HandleFunc(path+"live", func(w http.ResponseWriter, r *http.Request) {
		clients.Lock()
		views++
		idle.Stop()
		clients.Unlock()
		defer func() {
			clients.Lock()
			views--
			if views == 0 {
				idle.Reset(10 * time.Second)
			}
			clients.Unlock()
		}()
		w.Header().Set("Content-Type", "text/event-stream")
		tick := time.NewTicker(8 * time.Second)
		defer tick.Stop()
		for {
			if _, err := fmt.Fprint(w, ": duet\n\n"); err != nil {
				return
			}
			w.(http.Flusher).Flush()
			select {
			case <-ctx.Done():
				return
			case <-r.Context().Done():
				return
			case <-tick.C:
			}
		}
	})
	server := http.Server{ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host {
			http.Error(w, "Unknown host", 403)
			return
		}
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
		mux.ServeHTTP(w, r)
	})}
	go func() { _ = server.Serve(listener); quit() }()
	page := origin + path + "?desktop"
	if os.Getenv("DUET_NO_BROWSER") != "" {
		fmt.Println(page)
	}
	if os.Getenv("DUET_NO_BROWSER") == "" {
		if err := openPage(page); err != nil {
			fmt.Fprintln(os.Stderr, err)
		}
	}
	<-ctx.Done()
	server.Close()
}
