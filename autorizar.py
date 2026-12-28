"""Rodar uma vez no computador com Python 3 e cliente OAuth de computador."""
import json, secrets, webbrowser
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlencode,urlsplit,parse_qs
from services import api
cfg=json.loads(Path('cliente.json').read_text())['installed']
state=secrets.token_urlsafe(32)
result={}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        q=parse_qs(urlsplit(self.path).query)
        if q.get('state')!=[state] or 'code' not in q: return self.send_error(400)
        result['code']=q['code'][0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'Volte ao terminal e feche esta aba.')
with HTTPServer(('127.0.0.1',0),Handler) as server:
    redirect='http://127.0.0.1:'+str(server.server_port)+'/'
    webbrowser.open('https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(
        client_id=cfg['client_id'],redirect_uri=redirect,response_type='code',
        scope='https://www.googleapis.com/auth/drive',state=state,access_type='offline',prompt='consent')))
    server.timeout=300
    while not result:
        server.handle_request()
        if not result: raise SystemExit('Autorização incompleta. Tente novamente.')
r=api('https://oauth2.googleapis.com/token',dict(client_id=cfg['client_id'],client_secret=cfg['client_secret'],
        redirect_uri=redirect,code=result['code'],grant_type='authorization_code'),form=True)
print('Copie APENAS para as variáveis privadas no Railway. Não envie prints.')
print('GOOGLE_ID='+cfg['client_id']+'\nGOOGLE_SECRET='+cfg['client_secret']+'\nGOOGLE_REFRESH='+r['refresh_token'])
