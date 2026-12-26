package main

import (
	"errors"
	"fmt"
	"math"
	"runtime"
	"syscall"
	"time"
	"unsafe"

	ole "github.com/go-ole/go-ole"
	"github.com/moutend/go-wca/pkg/wca"
)

// The first output already plays the default Windows mix. Loop back that mix
// into a different shared-mode endpoint, never into its own capture source.
type winEngine struct {
	pair   []string
	cancel chan struct{}
	done   chan error
}

func newEngine() backend { return &winEngine{} }
func (e *winEngine) close() {
	if e.cancel != nil {
		close(e.cancel)
		<-e.done
		e.cancel = nil
	}
	e.pair = nil
}

func withCOM(f func(*wca.IMMDeviceEnumerator) error) error {
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	if err := ole.CoInitializeEx(0, ole.COINIT_MULTITHREADED); err != nil {
		if v, ok := err.(*ole.OleError); !ok || v.Code() != 1 {
			return err
		}
	}
	defer ole.CoUninitialize()
	var en *wca.IMMDeviceEnumerator
	if err := wca.CoCreateInstance(wca.CLSID_MMDeviceEnumerator, 0, wca.CLSCTX_INPROC_SERVER, wca.IID_IMMDeviceEnumerator, &en); err != nil {
		return err
	}
	defer en.Release()
	return f(en)
}

func activate(device *wca.IMMDevice, iid *ole.GUID, target unsafe.Pointer) error {
	// IMMDevice::Activate takes a DWORD value for CLSCTX, not a pointer.
	hr, _, _ := syscall.SyscallN(device.VTable().Activate, uintptr(unsafe.Pointer(device)), uintptr(unsafe.Pointer(iid)), wca.CLSCTX_ALL, 0, uintptr(target))
	if int32(hr) < 0 {
		return ole.NewError(hr)
	}
	return nil
}

func walkDevices(en *wca.IMMDeviceEnumerator, visit func(string, *wca.IMMDevice) error) error {
	var list *wca.IMMDeviceCollection
	if err := en.EnumAudioEndpoints(wca.ERender, wca.DEVICE_STATE_ACTIVE, &list); err != nil {
		return err
	}
	defer list.Release()
	var n uint32
	if err := list.GetCount(&n); err != nil {
		return err
	}
	for i := uint32(0); i < n; i++ {
		var dev *wca.IMMDevice
		if err := list.Item(i, &dev); err != nil {
			continue
		}
		var id string
		err := dev.GetId(&id)
		if err == nil {
			err = visit(id, dev)
		}
		dev.Release()
		if err != nil {
			return err
		}
	}
	return nil
}

func primaryID(en *wca.IMMDeviceEnumerator) string {
	var dev *wca.IMMDevice
	if en.GetDefaultAudioEndpoint(wca.ERender, wca.EMultimedia, &dev) != nil {
		return ""
	}
	defer dev.Release()
	var id string
	dev.GetId(&id)
	return id
}

func describe(dev *wca.IMMDevice) string {
	var store *wca.IPropertyStore
	if dev.OpenPropertyStore(0, &store) == nil {
		defer store.Release()
		var v struct {
			value wca.PROPVARIANT
			pad   [16]byte
		}
		if store.GetValue(&wca.PKEY_Device_FriendlyName, &v.value) == nil && v.value.Val != 0 && v.value.VT == 31 {
			return v.value.String()
		}
	}
	return "Audio output"
}

func endpointVolume(d *output, dev *wca.IMMDevice, c command) error {
	var v *wca.IAudioEndpointVolume
	err := activate(dev, wca.IID_IAudioEndpointVolume, unsafe.Pointer(&v))
	if err != nil {
		return err
	}
	defer v.Release()
	if c.ID == d.ID {
		switch c.Action {
		case "volume":
			if runtime.GOARCH == "arm64" {
				// Windows ARM64 syscall arguments are integer registers.
				// Use the endpoint's hardware steps instead of a float argument.
				var pos, count uint32
				if err = v.GetVolumeStepInfo(&pos, &count); err != nil {
					return err
				}
				if count < 2 || count > 4096 {
					return errors.New("Use the headset volume buttons.")
				}
				target := uint32(math.Round(float64(count-1) * float64(c.Level) / 100))
				for pos != target && err == nil {
					if pos < target {
						err = v.VolumeStepUp(nil)
						pos++
					} else {
						err = v.VolumeStepDown(nil)
						pos--
					}
				}
			} else {
				err = v.SetMasterVolumeLevelScalar(float32(c.Level)/100, nil)
			}
		case "unmute":
			err = v.SetMute(false, nil)
		}
		if err != nil {
			return err
		}
	}
	var vol float32
	if err = v.GetMasterVolumeLevelScalar(&vol); err == nil {
		d.Level = int(math.Round(float64(vol) * 100))
	}
	var muted int32
	hr, _, _ := syscall.SyscallN(v.VTable().GetMute, uintptr(unsafe.Pointer(v)), uintptr(unsafe.Pointer(&muted)))
	d.Muted = hr == 0 && muted != 0
	return err
}

func (e *winEngine) handle(c command) (report state, err error) {
	if c.Action == "stop" {
		e.close()
	}
	if e.cancel != nil {
		select {
		case failure := <-e.done:
			e.cancel = nil
			e.pair = nil
			if failure != nil {
				report.Message = "Windows stopped playback. Reconnect both outputs and try again. " + failure.Error()
			}
		default:
		}
	}
	switch c.Action {
	case "settings":
		err = openPage("ms-settings:bluetooth")
	case "sound":
		err = openPage("ms-settings:sound")
	case "volume", "unmute":
		if len(e.pair) != 2 || c.ID != e.pair[0] && c.ID != e.pair[1] {
			return report, errors.New("Start sharing first.")
		}
	}
	if err != nil {
		return
	}
	var main string
	have := map[string]bool{}
	err = withCOM(func(en *wca.IMMDeviceEnumerator) error {
		main = primaryID(en)
		return walkDevices(en, func(id string, dev *wca.IMMDevice) error {
			have[id] = true
			d := output{ID: id, Name: describe(dev), Primary: id == main, Connected: true, Level: -1}
			volErr := endpointVolume(&d, dev, c)
			report.Devices = append(report.Devices, d)
			if volErr != nil && id == c.ID {
				return volErr
			}
			return nil
		})
	})
	if err != nil {
		return
	}
	if len(e.pair) == 2 && (main != e.pair[0] || !have[e.pair[1]]) {
		e.close()
		report.Message = "Sharing stopped because the Windows output changed. Choose your headphones again."
	}
	if c.Action == "start" && e.cancel == nil {
		if c.Pair[0] != main || !have[c.Pair[1]] {
			return report, errors.New("In Windows Sound, make the first headset the default output and connect the second.")
		}
		ready := make(chan struct{})
		cancel, done := make(chan struct{}), make(chan error, 1)
		go func() {
			done <- withCOM(func(en *wca.IMMDeviceEnumerator) error { return mirror(en, c.Pair, ready, cancel) })
		}()
		select {
		case <-ready:
			e.pair = c.Pair
			e.cancel = cancel
			e.done = done
		case failure := <-done:
			return report, fmt.Errorf("Windows couldn’t start sharing. Check both outputs and disable exclusive mode. %w", failure)
		}
	}
	report.Active = e.pair
	return
}

func mirror(en *wca.IMMDeviceEnumerator, pair []string, ready, cancel chan struct{}) error {
	var input, output *wca.IAudioClient
	err := walkDevices(en, func(id string, dev *wca.IMMDevice) error {
		if id == pair[0] {
			return activate(dev, wca.IID_IAudioClient, unsafe.Pointer(&input))
		}
		if id == pair[1] {
			return activate(dev, wca.IID_IAudioClient, unsafe.Pointer(&output))
		}
		return nil
	})
	if input != nil {
		defer input.Release()
	}
	if output != nil {
		defer output.Release()
	}
	if err != nil {
		return err
	}
	if input == nil || output == nil || primaryID(en) != pair[0] {
		return errors.New("Output unavailable.")
	}
	var format *wca.WAVEFORMATEX
	if err = input.GetMixFormat(&format); err != nil {
		return err
	}
	defer ole.CoTaskMemFree(uintptr(unsafe.Pointer(format)))
	if err = input.Initialize(0, wca.AUDCLNT_STREAMFLAGS_LOOPBACK, 1000000, 0, format, nil); err != nil {
		return err
	}
	// Ask the system converter to handle mismatched sample rates and channels.
	const autoPCM = 0x80000000 | 0x08000000
	if err = output.Initialize(0, autoPCM, 1000000, 0, format, nil); err != nil {
		return err
	}
	var capture *wca.IAudioCaptureClient
	if err = input.GetService(wca.IID_IAudioCaptureClient, &capture); err != nil {
		return err
	}
	defer capture.Release()
	var render *wca.IAudioRenderClient
	if err = output.GetService(wca.IID_IAudioRenderClient, &render); err != nil {
		return err
	}
	defer render.Release()
	var capacity uint32
	if err = output.GetBufferSize(&capacity); err != nil {
		return err
	}
	if err = output.Start(); err != nil {
		return err
	}
	defer output.Stop()
	if err = input.Start(); err != nil {
		return err
	}
	defer input.Stop()
	stride := int(format.NBlockAlign)
	if stride < 1 || capacity == 0 {
		return errors.New("Invalid audio format.")
	}
	tick := time.NewTicker(5 * time.Millisecond)
	defer tick.Stop()
	close(ready)
	for {
		select {
		case <-cancel:
			return nil
		case <-tick.C:
		}
		for {
			var packet, padding uint32
			if err = capture.GetNextPacketSize(&packet); err != nil {
				return err
			}
			if packet == 0 {
				break
			}
			if err = output.GetCurrentPadding(&padding); err != nil {
				return err
			}
			if padding >= capacity {
				break
			}
			var src, dst *byte
			var n, flags uint32
			if err = capture.GetBuffer(&src, &n, &flags, nil, nil); err != nil {
				return err
			}
			// Limit accumulated drift between the two Bluetooth clocks.
			frames := min(n, capacity-padding)
			if frames > 0 {
				if err = render.GetBuffer(frames, &dst); err == nil {
					silent := flags & 2
					if silent == 0 && src != nil {
						copy(unsafe.Slice(dst, int(frames)*stride), unsafe.Slice(src, int(n)*stride)[int(n-frames)*stride:])
					} else {
						silent = 2
					}
					err = render.ReleaseBuffer(frames, silent)
				}
			}
			released := capture.ReleaseBuffer(n)
			if err != nil {
				return err
			}
			if released != nil {
				return released
			}
		}
	}
}
