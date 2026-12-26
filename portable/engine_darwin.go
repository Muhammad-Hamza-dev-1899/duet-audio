package main

import (
	"encoding/binary"
	"errors"
	"fmt"
	"html"
	"math"
	"os"
	"time"
	"unsafe"

	"github.com/ebitengine/purego"
)

// The Core Audio HAL identifies properties by a four-character selector,
// scope and channel. All supported Mac architectures use the 64-bit ABI.
type property struct{ Selector, Scope, Element uint32 }

func four(s string) uint32            { return binary.BigEndian.Uint32([]byte(s)) }
func prop(key, scope string) property { return property{four(key), four(scope), 0} }

type macEngine struct {
	size                func(uint32, *property, uint32, uintptr, *uint32) int32
	read                func(uint32, *property, uint32, uintptr, *uint32, unsafe.Pointer) int32
	write               func(uint32, *property, uint32, uintptr, uint32, unsafe.Pointer) int32
	writable            func(uint32, *property, *uint8) int32
	create              func(uintptr, *uint32) int32
	destroy             func(uint32) int32
	cString             func(uintptr, *byte, int64, uint32) bool
	release             func(uintptr)
	cfData              func(uintptr, *byte, int64) uintptr
	plist               func(uintptr, uintptr, uint64, uintptr, uintptr) uintptr
	aggregate, previous uint32
	pair                []string
	err                 error
}

func newEngine() backend {
	m := &macEngine{}
	for name, symbols := range map[string]map[string]any{
		"CoreAudio": {
			"AudioObjectGetPropertyDataSize": &m.size, "AudioObjectGetPropertyData": &m.read,
			"AudioObjectSetPropertyData": &m.write, "AudioObjectIsPropertySettable": &m.writable,
			"AudioHardwareCreateAggregateDevice": &m.create, "AudioHardwareDestroyAggregateDevice": &m.destroy,
		},
		"CoreFoundation": {
			"CFStringGetCString": &m.cString, "CFRelease": &m.release,
			"CFDataCreate": &m.cfData, "CFPropertyListCreateWithData": &m.plist,
		},
	} {
		handle, err := purego.Dlopen("/System/Library/Frameworks/"+name+".framework/"+name, purego.RTLD_NOW|purego.RTLD_LOCAL)
		if err != nil {
			m.err = err
			return m
		}
		for key, dst := range symbols {
			purego.RegisterLibFunc(dst, handle, key)
		}
	}
	return m
}
func (m *macEngine) number(id uint32, p property) (uint32, bool) {
	var v uint32
	n := uint32(4)
	ok := m.read(id, &p, 0, 0, &n, unsafe.Pointer(&v)) == 0 && n == 4
	return v, ok
}
func (m *macEngine) set(id uint32, p property, value uint32) error {
	if rc := m.write(id, &p, 0, 0, 4, unsafe.Pointer(&value)); rc != 0 {
		return fmt.Errorf("macOS declined the audio change (%d). Check Sound settings.", rc)
	}
	return nil
}
func (m *macEngine) text(id uint32, key string) string {
	p := prop(key, "glob")
	var s uintptr
	n := uint32(8)
	if m.read(id, &p, 0, 0, &n, unsafe.Pointer(&s)) != 0 || s == 0 {
		return ""
	}
	defer m.release(s)
	var chars [4096]byte
	if m.cString(s, &chars[0], int64(len(chars)), 0x08000100) {
		for i, b := range chars {
			if b == 0 {
				return string(chars[:i])
			}
		}
	}
	return ""
}
func (m *macEngine) list(id uint32, p property) []uint32 {
	var size uint32
	if m.size(id, &p, 0, 0, &size) != 0 || size == 0 || size%4 != 0 || size > 1048576 {
		return nil
	}
	values := make([]uint32, size/4)
	if m.read(id, &p, 0, 0, &size, unsafe.Pointer(&values[0])) != 0 || size/4 > uint32(len(values)) {
		return nil
	}
	return values[:size/4]
}

// An AudioBufferList begins with a count and alignment padding. Each
// AudioBuffer contains a channel count, byte size and a 64-bit data pointer.
func (m *macEngine) channels(id uint32) uint32 {
	raw := m.list(id, prop("slay", "outp"))
	if len(raw) < 2 {
		return 0
	}
	var count uint32
	for i := 0; i < int(raw[0]) && 2+4*i < len(raw); i++ {
		count += raw[2+4*i]
	}
	return count
}
func (m *macEngine) level(id uint32) (property, int) {
	for _, key := range []string{"vmvc", "volm"} {
		p := prop(key, "outp")
		var writable uint8
		if v, ok := m.number(id, p); ok && m.writable(id, &p, &writable) == 0 && writable != 0 {
			return p, int(math.Round(100 * float64(math.Float32frombits(v))))
		}
	}
	return property{}, -1
}

var defaultOutput = prop("dOut", "glob")

func (m *macEngine) stop() error {
	if m.aggregate == 0 {
		return nil
	}
	if current, _ := m.number(1, defaultOutput); current == m.aggregate && m.previous != 0 {
		if err := m.set(1, defaultOutput, m.previous); err != nil && m.channels(m.previous) > 0 {
			return err
		}
	}
	if rc := m.destroy(m.aggregate); rc != 0 {
		return fmt.Errorf("Remove Duet from Audio MIDI Setup (%d).", rc)
	}
	m.aggregate = 0
	m.pair = nil
	return nil
}
func (m *macEngine) close() { _ = m.stop() }
func (m *macEngine) start(pair []string, ids map[string]uint32) error {
	a, b := ids[pair[0]], ids[pair[1]]
	if a == 0 || b == 0 || a == b {
		return errors.New("Connect both outputs in Bluetooth settings.")
	}
	m.previous, _ = m.number(1, defaultOutput)
	if m.previous == 0 {
		return errors.New("Select a Mac sound output first.")
	}
	// Check the resulting channel layout before switching the default. A
	// concatenated four-channel aggregate would send stereo to only one set.
	for _, stacked := range []int{1, 0} {
		spec := fmt.Sprintf(`<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>
          <key>name</key><string>Duet • Shared headphones</string>
          <key>uid</key><string>local.duet.%d.%d</string>
          <key>private</key><integer>0</integer><key>stacked</key><integer>%d</integer>
          <key>master</key><string>%s</string><key>subdevices</key><array>
          <dict><key>uid</key><string>%s</string><key>drift</key><integer>0</integer></dict>
          <dict><key>uid</key><string>%s</string><key>drift</key><integer>1</integer></dict>
          </array></dict></plist>`, os.Getpid(), time.Now().UnixNano(), stacked, html.EscapeString(pair[0]), html.EscapeString(pair[0]), html.EscapeString(pair[1]))
		xml := []byte(spec)
		data := m.cfData(0, &xml[0], int64(len(xml)))
		if data == 0 {
			return errors.New("Couldn’t prepare the audio configuration.")
		}
		description := m.plist(0, data, 0, 0, 0)
		m.release(data)
		if description == 0 {
			return errors.New("Invalid audio device names.")
		}
		var out uint32
		rc := m.create(description, &out)
		m.release(description)
		if rc != 0 || out == 0 {
			return fmt.Errorf("Couldn’t create a Mac multi-output device (%d). Check Audio MIDI Setup.", rc)
		}
		m.aggregate = out
		for tries := 0; tries < 35; tries++ {
			time.Sleep(100 * time.Millisecond)
			members := m.list(out, prop("agrp", "glob"))
			n := m.channels(out)
			if len(members) < 2 || n == 0 {
				continue
			}
			if n > max(m.channels(a), m.channels(b)) {
				break
			}
			if err := m.set(1, defaultOutput, out); err != nil {
				m.stop()
				return err
			}
			for j := 0; j < 20; j++ {
				time.Sleep(50 * time.Millisecond)
				if actual, _ := m.number(1, defaultOutput); actual == out {
					m.pair = pair
					return nil
				}
			}
			break
		}
		if err := m.stop(); err != nil {
			return err
		}
	}
	return errors.New("The Mac could not establish a mirrored stereo output. Check both devices in Audio MIDI Setup.")
}

func (m *macEngine) handle(c command) (s state, err error) {
	if m.err != nil {
		return s, m.err
	}
	if c.Action == "settings" {
		err = openPage("x-apple.systempreferences:com.apple.BluetoothSettings")
	}
	if c.Action == "sound" {
		err = openPage("x-apple.systempreferences:com.apple.Sound-Settings.extension")
	}
	if c.Action == "stop" {
		err = m.stop()
	}
	if err != nil {
		return
	}
	current, _ := m.number(1, defaultOutput)
	ids := map[string]uint32{}
	for _, id := range m.list(1, prop("dev#", "glob")) {
		if id == m.aggregate || m.channels(id) == 0 {
			continue
		}
		uid := m.text(id, "uid ")
		if uid == "" {
			continue
		}
		ids[uid] = id
		p, level := m.level(id)
		mute := prop("mute", "outp")
		if len(m.pair) == 2 && (uid == m.pair[0] || uid == m.pair[1]) && c.ID == uid {
			if c.Action == "volume" && level >= 0 {
				err = m.set(id, p, math.Float32bits(float32(c.Level)/100))
				if err == nil {
					level = c.Level
				}
			}
			if c.Action == "unmute" {
				err = m.set(id, mute, 0)
			}
		}
		muted, _ := m.number(id, mute)
		s.Devices = append(s.Devices, output{ID: uid, Name: m.text(id, "lnam"), Connected: true, Primary: id == current, Level: level, Muted: muted != 0})
	}
	if len(m.pair) == 2 && (current != m.aggregate || ids[m.pair[0]] == 0 || ids[m.pair[1]] == 0 || len(m.list(m.aggregate, prop("agrp", "glob"))) < 2) {
		err = m.stop()
		s.Message = "A device or the system output changed. Reconnect both headphones to share again."
	}
	if c.Action == "start" && m.aggregate == 0 {
		err = m.start(c.Pair, ids)
	}
	s.Active = m.pair
	return
}
