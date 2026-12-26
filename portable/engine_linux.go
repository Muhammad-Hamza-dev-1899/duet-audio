package main

import (
	"encoding/json"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"time"
)

type linuxEngine struct {
	proc  *exec.Cmd
	input io.WriteCloser
	send  *json.Encoder
	recv  *json.Decoder
	err   error
}

func newEngine() backend {
	bin, _ := os.Executable()
	proc := exec.Command("/usr/bin/python3", filepath.Join(filepath.Dir(bin), "bridge.py"))
	e := &linuxEngine{proc: proc}
	in, err := proc.StdinPipe()
	if err != nil {
		e.err = err
		return e
	}
	out, err := proc.StdoutPipe()
	if err != nil {
		e.err = err
		return e
	}
	proc.Stderr = os.Stderr
	e.input = in
	e.send = json.NewEncoder(in)
	e.recv = json.NewDecoder(out)
	e.err = proc.Start()
	return e
}
func (e *linuxEngine) handle(c command) (s state, err error) {
	if e.err != nil {
		return s, e.err
	}
	if c.Action == "settings" || c.Action == "sound" {
		panel := "bluetooth"
		if c.Action == "sound" {
			panel = "sound"
		}
		if err = launch("gnome-control-center", panel); err != nil {
			return
		}
		c.Action = "status"
	}
	if err = e.send.Encode(c); err != nil {
		return
	}
	err = e.recv.Decode(&s)
	return
}
func (e *linuxEngine) close() {
	if e.err != nil {
		return
	}
	e.input.Close()
	timer := time.AfterFunc(65*time.Second, func() { e.proc.Process.Kill() })
	defer timer.Stop()
	e.proc.Wait()
}
