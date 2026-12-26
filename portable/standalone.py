"""Bundle the portable media player for opening in a browser without a server."""
from pathlib import Path
import base64
web=Path(__file__).parent / 'web'
html=(web/'index.html').read_text()
for filename in ['duet.svg','listen.svg','icon-192.png']:
    kind='svg+xml' if filename.endswith('svg') else 'png'
    data=base64.b64encode((web/filename).read_bytes()).decode()
    html=html.replace('"'+filename+'"','"data:image/'+kind+';base64,'+data+'"')
html=html.replace('<link rel="manifest" href="app.webmanifest">','')
html=html.replace('<link rel="stylesheet" href="style.css">','<style>'+(web/'style.css').read_text()+'</style>')
html=html.replace('<script src="app.js"></script>','<script>'+(web/'app.js').read_text()+'</script>')
(web.parent.parent/'releases'/'Duet.html').write_text(html)
