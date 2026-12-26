"""End-to-end playback in a private PipeWire graph with no physical devices.

Run with /usr/bin/dbus-run-session -- /usr/bin/python3 tests/playback.py
"""
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
import wave
from array import array
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio import Graph, Share, SHARED, run

FIRST = "bluez_output.AA_BB_CC_DD_EE_11.1"
SECOND = "bluez_output.AA_BB_CC_DD_EE_22"


def wait_for(predicate):
    for _ in range(50):
        if predicate(Graph.read()):
            return
        time.sleep(.08)
    raise AssertionError(f"Timed out waiting for {predicate.__name__}")


def add_output(name):
    run("pw-cli", "create-node", "adapter", "{ factory.name=support.null-audio-sink "
        f"node.name={name} object.linger=true media.class=Audio/Sink audio.position=[ FL FR ] }}")


def verify_audio(path):
    with wave.open(str(path)) as recording:
        assert recording.getnchannels() == 2 and recording.getsampwidth() == 2
        rate = recording.getframerate()
        samples = array("h", recording.readframes(recording.getnframes()))
    for channel, hz in enumerate([440, 660]):
        data = samples[channel::2]
        assert len(data) >= rate, "Short recording"
        # Measure the dominant frequency of the stable middle second.
        start = (len(data) - rate) // 2
        data = data[start:start + rate]
        crossings = sum(a <= 0 < b for a, b in zip(data, data[1:]))
        rms = math.sqrt(sum(n*n for n in data) / rate)
        print(f"{path.name} channel {channel + 1} • {crossings} Hz, rms {rms:.0f}")
        assert rms > 100 and abs(crossings - hz) < 6, "Unexpected audio"


def exercise(directory, stack):
    # No hardware monitors, real D-Bus services or desktop audio sockets.
    os.environ.update(HOME=directory, XDG_RUNTIME_DIR=directory, XDG_STATE_HOME=directory,
                      XDG_CONFIG_HOME=directory, XDG_CACHE_HOME=directory, GIO_USE_VFS="local",
                      PIPEWIRE_RUNTIME_DIR=directory, PIPEWIRE_REMOTE="pipewire-0",
                      PULSE_SERVER="unix:" + directory + "/pulse/native",
                      DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + directory + "/no-system-bus",
                      PIPEWIRE_DEBUG="0", PATH="/usr/bin:/bin")
    root = Path(directory)

    def launch(*args):
        child = stack.enter_context(subprocess.Popen(args, stdout=subprocess.DEVNULL))
        stack.callback(child.terminate)
        return child

    video = str(root / "stereo.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=c=blue:s=160x90:r=15", "-f", "lavfi", "-i",
                    "aevalsrc=0.1*sin(2*PI*440*t)|0.1*sin(2*PI*660*t):s=48000",
                    "-t", "15", "-c:v", "mpeg4", "-c:a", "aac", video], check=True)
    launch("pipewire")
    time.sleep(.3)
    launch("wireplumber", "-p", "policy")
    launch("pipewire-pulse")
    time.sleep(.45)
    for name in ("speakers", FIRST, SECOND):
        add_output(name)
    wait_for(lambda g: g.sink_id("speakers") is not None and len(g.bluetooth()) == 2)
    run("wpctl", "set-default", str(Graph.read().sink_id("speakers")))
    wait_for(lambda g: g.default == "speakers")
    player = launch("mpv", "--no-config", "--ao=pulse", "--vo=null", video)
    wait_for(lambda g: any(b == g.sink_id("speakers") for a, b in g.links))
    share = Share()
    stack.callback(share.stop)
    share.start(Graph.read().bluetooth())
    wait_for(lambda g: any(b == g.sink_id(SHARED) for a, b in g.links))
    print("Already-playing video switched to Duet.")
    assert len(share.linked()) == 2
    paths = [root / "one.wav", root / "two.wav"]
    recorders = [launch("pw-record", "--target", name, "-P", "{ stream.capture.sink=true }",
                        "--rate", "48000", "--channels", "2", "--format", "s16", str(path))
                 for name, path in zip((FIRST, SECOND), paths)]
    time.sleep(2.2)
    for recorder in recorders:
        recorder.send_signal(signal.SIGINT)
        recorder.wait(timeout=3)
    for path in paths:
        verify_audio(path)
    share.chime()
    one, two = sorted(share.outputs)
    start = share.levels()
    levels = share.adjust(two, "5%-")
    assert levels[one] == start[one] and levels[two] == (95, False)
    assert share.adjust(two, "5%+") == start
    run("wpctl", "set-mute", str(Graph.read().sink_id(share.outputs[one])), "1")
    assert share.levels()[one][1]
    assert share.adjust(one, "unmute") == start
    print("Independent volume and unmute passed.")
    player.terminate()
    player.wait(timeout=3)
    wait_for(lambda g: not any(b == g.sink_id(SHARED) for _, b in g.links))
    launch("mpv", "--no-config", "--ao=pipewire", "--vo=null", video)
    wait_for(lambda g: any(b == g.sink_id(SHARED) for _, b in g.links))
    print("A new native PipeWire video also used Duet.")
    run("pw-cli", "destroy", str(Graph.read().sink_id(SECOND)))
    wait_for(lambda g: g.destinations() == {FIRST} and g.default == SHARED)
    assert len(share.linked()) == 1
    add_output(SECOND)
    wait_for(lambda g: g.destinations() == {FIRST, SECOND})
    print("Disconnect and reconnect passed.")
    share.stop()
    wait_for(lambda g: g.default == "speakers" and g.sink_id(SHARED) is None)
    assert Graph.read().configured == {"name": "speakers"}
    share.start(Graph.read().bluetooth())
    run("wpctl", "set-default", str(Graph.read().sink_id(FIRST)))
    wait_for(lambda g: g.default == FIRST)
    share.stop()
    assert Graph.read().default == FIRST
    run("pw-metadata", "-d", "0", "default.configured.audio.sink")
    share.start(Graph.read().bluetooth())
    share.stop()
    wait_for(lambda g: g.configured is None and g.sink_id(SHARED) is None)
    print("Restoration, manual output change and automatic default passed.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="duet-check-") as directory, ExitStack() as stack:
        exercise(directory, stack)
