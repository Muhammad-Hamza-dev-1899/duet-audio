"""Local line protocol for the Linux desktop's PipeWire backend."""
import json
import sys

from gi.repository import Gio
from audio import Share, Graph, run, AudioError
from headphones import discover, connect_outputs

session = Share()


def handle(cmd):
    action = cmd['action']
    if action == 'stop':
        session.stop()
    elif action == 'test':
        session.chime()
    elif action in ('start', 'reconnect'):
        lookup = {d.address: d for d in discover()[1]}
        pair = cmd['pair'] if action == 'start' else list(session.outputs)
        if any(address not in lookup for address in pair):
            raise AudioError('Pair both sets in Bluetooth settings and try again.')
        targets = connect_outputs([lookup[k] for k in pair], Gio.Cancellable(), lambda _: None)
        if action == 'start':
            session.start(targets)
        elif session.outputs != targets:
            raise AudioError('The Bluetooth profile changed. Stop sharing and start again.')
    elif action in ('volume', 'unmute'):
        addr = cmd['id']
        if not session.process or addr not in session.linked():
            raise AudioError('Start sharing before changing this volume.')
        graph = Graph.read()
        sink = graph.sink_id(session.outputs[addr])
        if sink is None:
            raise AudioError('The selected headset disconnected.')
        if action == 'volume':
            run('wpctl', 'set-volume', '--limit', '1', str(sink), str(cmd['level'])+'%')
        else:
            run('wpctl', 'set-mute', str(sink), '0')


def status():
    powered, devices = discover()
    links = session.levels() if session.process else {}
    return {'active': list(session.outputs) if session.process else [],
            'message': '' if powered else 'Turn on Bluetooth in Settings.',
            'devices': [dict(id=h.address, name=h.name,
                             connected=h.address in links if session.process else h.connected,
                             level=links.get(h.address, (-1, False))[0],
                             muted=links.get(h.address, (-1, False))[1]) for h in devices]}


try:
    for line in sys.stdin:
        try:
            handle(json.loads(line))
            report = status()
        except Exception as e:
            try:
                report = status()
            except Exception:
                report = {}
            report['message'] = str(e)
        print(json.dumps(report), flush=True)
finally:
    session.stop()
