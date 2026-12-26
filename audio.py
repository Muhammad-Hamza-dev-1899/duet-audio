"""A temporary stereo output for the two selected PipeWire Bluetooth sinks."""

import json
import math
import os
import re
import subprocess
import sys
import time
from array import array
from dataclasses import dataclass

SHARED = "duet.shared"
CONFIGURED = "default.configured.audio.sink"


class AudioError(RuntimeError):
    pass


def run(*args, data=None):
    try:
        return subprocess.run(args, input=data, capture_output=True, check=True, timeout=5,
                              env={**os.environ, "LC_ALL": "C"}).stdout
    except (OSError, subprocess.SubprocessError) as error:
        if getattr(error, "stderr", None):
            print(error.stderr.decode(errors="replace"), file=sys.stderr)
        raise AudioError(f"{args[0]} failed. Check that PipeWire and WirePlumber are running.") from error


@dataclass(frozen=True)
class Graph:
    nodes: dict
    links: set
    default: str | None
    configured: dict | None

    @classmethod
    def read(cls):
        return cls.parse(json.loads(run("pw-dump", "-N")))

    @classmethod
    def parse(cls, objects):
        nodes, links, defaults = {}, set(), {}
        for item in objects:
            kind = item["type"].split(":")[-1]
            info = item.get("info") or {}
            if kind == "Node":
                nodes[item["id"]] = info.get("props", {})
            elif kind == "Link" and info.get("state") != "error":
                links.add((info["output-node-id"], info["input-node-id"]))
            elif kind == "Metadata" and item["props"].get("metadata.name") == "default":
                for entry in item.get("metadata", []):
                    if entry["subject"] == 0 and isinstance(entry["value"], dict):
                        defaults[entry["key"]] = entry["value"]
        return cls(nodes, links, defaults.get("default.audio.sink", {}).get("name"),
                   defaults.get(CONFIGURED))

    def sink_id(self, name):
        return next((i for i, p in self.nodes.items()
                     if p.get("media.class") == "Audio/Sink" and p.get("node.name") == name), None)

    def bluetooth(self):
        # WirePlumber can expose both a public loopback and a hidden transport.
        # Only route to the public sink, once per headset.
        outputs = {}
        for node in self.nodes.values():
            name = node.get("node.name", "")
            if node.get("media.class") != "Audio/Sink" or node.get("api.bluez5.internal"):
                continue
            if not name.startswith("bluez_output."):
                continue
            match = re.search(r"(?:[a-fA-F0-9]{2}[_:]){5}[a-fA-F0-9]{2}", name)
            address = node.get("api.bluez5.address") or (match and match[0])
            if address:
                address = address.replace("_", ":").upper()
                if address not in outputs or node.get("bluez5.sink-loopback"):
                    outputs[address] = name
        return outputs

    def destinations(self):
        shared = self.sink_id(SHARED)
        if shared is None:
            return set()
        group = self.nodes[shared].get("node.link-group")
        return {self.nodes[target].get("node.name") for source, target in self.links
                if group and self.nodes.get(source, {}).get("node.link-group") == group
                and source != shared and target in self.nodes}


def module_options(names):
    if len(names) != 2 or len(set(names)) != 2 or not all(
        re.fullmatch(r"bluez_output\.[A-Za-z0-9_.:-]+", name) for name in names
    ):
        raise AudioError("Choose two different Bluetooth audio outputs.")
    matches = " ".join(f'{{ media.class = "Audio/Sink" node.name = "{n}" }}' for n in names)
    return f"""{{ combine.mode = sink
        node.name = "{SHARED}"
        node.description = "Duet • Shared headphones"
        combine.latency-compensate = true
        combine.props = {{ audio.position = [ FL FR ] priority.session = 1 }}
        stream.props = {{
            node.dont-fallback = true
            node.dont-move = true
            node.dont-reconnect = true
            node.follow-default-target = false
        }}
        stream.rules = [ {{
            matches = [ {matches} ]
            actions = {{ create-stream = {{ }} }}
        }} ]
    }}"""


class Share:
    """Own the module process for exactly the lifetime of a sharing session."""

    def __init__(self):
        self.process = None
        self.previous = None
        self.outputs = {}

    def start(self, outputs):
        options = module_options(list(outputs.values()))
        graph = Graph.read()
        if self.process or graph.sink_id(SHARED) is not None:
            raise AudioError("Duet is already sharing. Stop the previous session first.")
        self.previous = graph.configured
        if (self.previous or {}).get("name") == SHARED:
            self.previous = None
        self.outputs = outputs.copy()
        # pw-cli hosts this module locally. Also tear it down if the GUI crashes.
        self.process = subprocess.Popen(
            ["setpriv", "--pdeathsig", "TERM", "pw-cli", "-m", "load-module",
             "libpipewire-module-combine-stream", options],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self._wait(lambda g: g.destinations() == set(outputs.values()),
                       "PipeWire could not link both headphones. Check both outputs in Sound settings.")
            run("pw-metadata", "0", CONFIGURED, json.dumps({"name": SHARED}), "Spa:String:JSON")
            self._wait(lambda g: g.default == SHARED and g.destinations() == set(outputs.values()),
                       "Ubuntu could not switch to the shared output.")
        except Exception:
            self.stop()
            raise

    def _wait(self, ready, message):
        deadline = time.monotonic() + 5
        while self.process.poll() is None and time.monotonic() < deadline:
            if ready(Graph.read()):
                return
            time.sleep(.12)
        raise AudioError(message)

    def linked(self, graph=None):
        graph = graph or Graph.read()
        if self.process.poll() is not None or graph.sink_id(SHARED) is None:
            self.stop()
            raise AudioError("The shared output closed. Start sharing again.")
        if graph.default != SHARED:
            self.stop()
            raise AudioError("Sharing stopped because the system output changed.")
        destinations = graph.destinations()
        return {address for address, name in self.outputs.items() if name in destinations}

    def levels(self):
        # WirePlumber knows the actual device volume even when its public
        # loopback shows 100% in pw-dump.
        graph = Graph.read()
        levels = {}
        for address in self.linked(graph):
            sink = graph.sink_id(self.outputs[address])
            reading = run("wpctl", "get-volume", str(sink)).decode()
            percent = round(100 * float(reading.split()[1]))
            levels[address] = (percent, "[MUTED]" in reading)
        return levels

    def adjust(self, address, change):
        graph = Graph.read()
        if address not in self.linked(graph):
            raise AudioError("Reconnect this pair to adjust its volume.")
        sink = str(graph.sink_id(self.outputs[address]))
        if change == "unmute":
            run("wpctl", "set-mute", sink, "0")
        elif change in ("5%+", "5%-"):
            run("wpctl", "set-volume", "--limit", "1", sink, change)
        else:
            raise ValueError("Unknown volume action")
        return self.levels()

    def stop(self):
        if self.process is None:
            return
        try:
            # Keep any output the user chose independently while we were running.
            if (Graph.read().configured or {}).get("name") == SHARED:
                if self.previous:
                    run("pw-metadata", "0", CONFIGURED, json.dumps(self.previous), "Spa:String:JSON")
                else:
                    run("pw-metadata", "-d", "0", CONFIGURED)
        finally:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None
            self.outputs.clear()

    def chime(self):
        if len(self.linked()) != 2:
            raise AudioError("Reconnect both headphones before testing.")
        # Two quiet, tapered notes on both channels. Never change device volume.
        samples = array("h")
        for hz in (523.25, 659.25):
            for index in range(16800):
                t = index / 48000
                envelope = min(1, 100 * t) * (1 - t / .35) ** 2
                sample = int(3000 * envelope * math.sin(2 * math.pi * hz * t))
                samples.extend((sample, sample))
        run("pw-play", "--target", SHARED, "-P", "{ node.dont-fallback=true node.dont-reconnect=true node.dont-move=true }",
            "--raw", "--channels", "2", "--rate", "48000", "--format", "s16", "-",
            data=samples.tobytes())
